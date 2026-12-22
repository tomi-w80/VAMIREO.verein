"""WISO MeinVerein Desktop – Mitgliederstammdaten als CSV lesen und schreiben (V-I-01 bis V-I-03, V-I-06).

Reines Format-Modul ohne Datenbankzugriff: Es liest die Datei verlustfrei in Zeichenketten ein, meldet
Abweichungen zeilenbezogen und schreibt dieselbe Struktur wieder. Fachliche Übernahme (Dubletten,
Mitgliederanlage, Importprotokoll) folgt in 0.2.x und baut hierauf auf.

Grundsätze:

* **Keine stillen Konvertierungen.** Alle Werte bleiben Zeichenketten (PLZ „01234“, Nummern,
  Telefonnummern). Datumsfelder werden nur *geprüft*; der Originalwert bleibt erhalten.
* **Keine stillen Verluste.** Ein nicht dekodierbares Byte bricht das Lesen mit Position ab; ein beim
  Schreiben nicht darstellbares Zeichen ebenso. Es wird nicht geraten, welche Kodierung gemeint war.
* **Zwei Ausgabearten.** ``safe`` schützt vor Formel-Injektion in Tabellenkalkulationen (Werte, die
  mit ``= + - @``, Tabulator oder Wagenrücklauf beginnen, erhalten ein vorangestelltes Apostroph) und ist
  damit *nicht* verlustfrei. ``raw`` ist der verlustfreie WISO-Rundlauf und darf nur über einen
  gesondert berechtigten, zugriffsgeschützten Weg angeboten werden (V-I-06).

Beobachtete WISO-Schreibweise (Strukturmerkmale eines Originalexports, Dezember 2026): Windows-1252,
jeder Wert in Anführungszeichen (auch leere), Datum TT.MM.JJJJ und **Anführungszeichen innerhalb eines
Werts nicht verdoppelt** (``"KGV "Beispiel""``). Das ist kein gültiges CSV nach RFC 4180. Das Modul liest
deshalb beide Schreibweisen (``Quoting``): zuerst streng nach RFC 4180; scheitert das, zeilenweise in der
WISO-Schreibweise, in der nur die Folge ``";"`` Werte trennt. Der verlustfreie Export schreibt in der
Schreibweise der Quelle. Die fachliche Bedeutung der Spalten regeln ``services.members`` und
``services.member_import`` (OE-05).
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

PROFILE_NAME = "WISO MeinVerein Desktop – Mitgliederstammdaten"

# Kopfzeile exakt wie im Pflichtenheft (V-I-01), 55 Spalten in dieser Reihenfolge
WISO_COLUMNS: tuple[str, ...] = (
    "DBINDEX",
    "ART",
    "NUMMER",
    "ANREDE",
    "TITEL",
    "NACHNAMEFIRMA",
    "VORNAME",
    "ZUSATZ",
    "STRASSE",
    "LAND",
    "PLZ",
    "ORT",
    "TELEFON1",
    "TELEFON2",
    "FAX",
    "MOBILTELEFON",
    "EMAIL",
    "WEBSEITE",
    "DEBITORENNUMMER",
    *(f"INDIVIDUELL{i}" for i in range(1, 21)),
    "GEBURTSTAG",
    "FAMILIENSTATUS",
    "EINTRITTSDATUM",
    "AUSTRITTSDATUM",
    "AKTIVVON",
    "AKTIVBIS",
    "ANSPRECHPARTNER ANREDE",
    "ANSPRECHPARTNER TITEL",
    "ANSPRECHPARTNER NACHNAME",
    "ANSPRECHPARTNER VORNAME",
    "ANSPRECHPARTNER POSITION",
    "ANSPRECHPARTNER TELEFON1",
    "ANSPRECHPARTNER TELEFON2",
    "ANSPRECHPARTNER FAX",
    "ANSPRECHPARTNER MOBILTELEFON",
    "ANSPRECHPARTNER EMAIL",
)
assert len(WISO_COLUMNS) == 55

DATE_COLUMNS: tuple[str, ...] = ("GEBURTSTAG", "EINTRITTSDATUM", "AUSTRITTSDATUM", "AKTIVVON", "AKTIVBIS")
EMAIL_COLUMNS: tuple[str, ...] = ("EMAIL", "ANSPRECHPARTNER EMAIL")

DELIMITER = ";"
QUOTE = '"'
BOM = "\ufeff"
# Grenzen gegen übergroße Dateien und Felder (Ressourcenschutz); die Anwendung prüft zusätzlich die Upload-Größe
MAX_FIELD_CHARS = 20_000
MAX_ROWS = 200_000


class Encoding(StrEnum):
    """Wählbare Kodierungen (V-I-03). UTF-8 liest eine vorhandene BOM; Windows-1252 und ISO-8859-1 nur explizit."""

    UTF8 = "utf-8"
    CP1252 = "cp1252"
    LATIN1 = "iso-8859-1"


class DateProfile(StrEnum):
    DE = "de"  # TT.MM.JJJJ
    ISO = "iso"  # JJJJ-MM-TT


class ExportMode(StrEnum):
    SAFE = "safe"  # mit Schutz vor Formel-Injektion, nicht verlustfrei
    RAW = "raw"  # verlustfreier WISO-Rundlauf, nur über gesondert berechtigten Weg


class Quoting(StrEnum):
    """Schreibweise der Anführungszeichen."""

    RFC = "rfc"  # RFC 4180: Anführungszeichen im Wert werden verdoppelt
    WISO = "wiso"  # wie WISO: jeder Wert in Anführungszeichen, innere Anführungszeichen unverändert


class WisoFormatError(ValueError):
    """Die Datei kann nicht gelesen werden (Kodierung, Struktur). Die Meldung ist für Menschen bestimmt."""


@dataclass(frozen=True)
class Issue:
    """Zeilenbezogener Hinweis. ``line`` ist die physische Zeilennummer, an der der Datensatz beginnt."""

    line: int | None
    column: str | None
    message: str
    severity: str = "error"  # "error" verhindert die Übernahme der Zeile, "warning" nicht


@dataclass(frozen=True)
class WisoRow:
    line: int
    values: dict[str, str]

    @property
    def external_id(self) -> str:
        """DBINDEX: unveränderliche Quellkennung für die Dublettenprüfung (V-I-04); kein Primärschlüssel."""
        return self.values.get("DBINDEX", "")


@dataclass
class ParseResult:
    encoding: Encoding
    had_bom: bool
    line_ending: str  # "\r\n", "\n" oder "gemischt"
    header: list[str]
    quoting: Quoting = Quoting.RFC
    rows: list[WisoRow] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def missing_columns(self) -> list[str]:
        return [c for c in WISO_COLUMNS if c not in self.header]

    @property
    def unknown_columns(self) -> list[str]:
        return [c for c in self.header if c not in WISO_COLUMNS]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    def rows_with_errors(self) -> set[int]:
        return {i.line for i in self.errors if i.line is not None}


# --------------------------------------------------------------------------------------------- Lesen


def decode(data: bytes, encoding: Encoding = Encoding.UTF8) -> tuple[str, bool]:
    """Bytes streng dekodieren. Gibt den Text (ohne BOM) und ob eine BOM vorhanden war zurück."""
    had_bom = data.startswith(b"\xef\xbb\xbf")
    if had_bom and encoding != Encoding.UTF8:
        raise WisoFormatError("Die Datei beginnt mit einer UTF-8-Kennung (BOM). Bitte als UTF-8 einlesen.")
    try:
        text = data.decode("utf-8-sig" if encoding == Encoding.UTF8 else encoding.value, errors="strict")
    except UnicodeDecodeError as exc:
        line = data[: exc.start].count(b"\n") + 1
        hint = " Vermutlich Windows-1252 – bitte diese Kodierung wählen." if encoding == Encoding.UTF8 else ""
        raise WisoFormatError(
            f"Zeile {line}: Byte 0x{data[exc.start]:02X} ist in {encoding.value} nicht zulässig.{hint}"
        ) from None
    return text, had_bom


def _line_ending(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    if crlf and lf:
        return "gemischt"
    return "\r\n" if crlf or not lf else "\n"


def parse_date(value: str, profile: DateProfile) -> date | None:
    """Datum nach Profil prüfen; leere Werte sind ``None``. Ungültige Werte lösen ``ValueError`` aus."""
    v = value.strip()
    if not v:
        return None
    if profile == DateProfile.DE:
        m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", v)
        if not m:
            raise ValueError("Datum im Format TT.MM.JJJJ erwartet")
        d, mo, y = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", v)
        if not m:
            raise ValueError("Datum im Format JJJJ-MM-TT erwartet")
        y, mo, d = (int(x) for x in m.groups())
    try:
        return date(y, mo, d)
    except ValueError:
        raise ValueError("Kein gültiges Kalenderdatum") from None


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def validate_row(row: WisoRow, date_profile: DateProfile) -> list[Issue]:
    """Fachliche Formatprüfung ohne Veränderung der Werte."""
    issues: list[Issue] = []
    for col in DATE_COLUMNS:
        if col in row.values:
            try:
                parse_date(row.values[col], date_profile)
            except ValueError as exc:
                issues.append(Issue(row.line, col, f"{exc}: „{row.values[col]}“"))
    for col in EMAIL_COLUMNS:
        v = row.values.get(col, "").strip()
        if v and not _EMAIL.fullmatch(v):
            issues.append(Issue(row.line, col, f"Keine gültige E-Mail-Adresse: „{v}“", "warning"))
    if not row.values.get("NACHNAMEFIRMA", "").strip():
        issues.append(Issue(row.line, "NACHNAMEFIRMA", "Nachname bzw. Firma fehlt"))
    if "DBINDEX" in row.values and not row.external_id.strip():
        issues.append(
            Issue(row.line, "DBINDEX", "DBINDEX fehlt – Wiederholimport nur über die Nummer möglich", "warning")
        )
    for col, v in row.values.items():
        if v != v.strip():
            issues.append(Issue(row.line, col, "Leerzeichen am Anfang oder Ende (bleiben erhalten)", "warning"))
    return issues


def parse(
    data: bytes,
    *,
    encoding: Encoding = Encoding.UTF8,
    date_profile: DateProfile = DateProfile.DE,
) -> ParseResult:
    """Datei lesen und prüfen. Wirft ``WisoFormatError`` nur, wenn die Datei als Ganzes unlesbar ist."""
    text, had_bom = decode(data, encoding)
    try:
        records = list(_rfc_records(text))
        quoting = Quoting.RFC
    except WisoFormatError as rfc_error:
        try:
            records = list(_wiso_records(text))
        except WisoFormatError:
            raise rfc_error from None
        quoting = Quoting.WISO
    result = ParseResult(encoding=encoding, had_bom=had_bom, line_ending=_line_ending(text), header=[], quoting=quoting)
    if quoting == Quoting.WISO:
        result.issues.append(
            Issue(
                None,
                None,
                "Anführungszeichen innerhalb von Werten sind nicht verdoppelt (WISO-Schreibweise); "
                "die Datei wurde in dieser Schreibweise gelesen.",
                "warning",
            )
        )
    if len(records) - 1 > MAX_ROWS:
        raise WisoFormatError(f"Mehr als {MAX_ROWS} Datensätze – bitte die Datei aufteilen.")
    for line, record in records:
        if not result.header:
            result.header = record
            _check_header(result)
            continue
        if record == [] or record == [""]:
            result.issues.append(Issue(line, None, "Leere Zeile übersprungen", "warning"))
            continue
        if len(record) != len(result.header):
            result.issues.append(
                Issue(line, None, f"{len(record)} statt {len(result.header)} Felder – Zeile wird nicht übernommen")
            )
            continue
        too_long = [c for c, v in zip(result.header, record, strict=True) if len(v) > MAX_FIELD_CHARS]
        for col in too_long:
            result.issues.append(Issue(line, col, f"Feld länger als {MAX_FIELD_CHARS} Zeichen"))
        if too_long:
            continue
        row = WisoRow(line=line, values=dict(zip(result.header, record, strict=True)))
        result.rows.append(row)
        result.issues.extend(validate_row(row, date_profile))
    if not result.header:
        raise WisoFormatError("Die Datei ist leer.")
    return result


def _rfc_records(text: str) -> Iterable[tuple[int, list[str]]]:
    """Datensätze nach RFC 4180 mit der Zeilennummer, an der sie beginnen."""
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=DELIMITER, quotechar=QUOTE, strict=True)
    start = 1
    try:
        for record in reader:
            line, start = start, reader.line_num + 1
            yield line, record
    except csv.Error as exc:
        raise WisoFormatError(f"Zeile {start}: Die CSV-Struktur ist fehlerhaft ({exc}).") from None


_WISO_SEP = QUOTE + DELIMITER + QUOTE


def _physical_lines(text: str) -> list[str]:
    """Zeilen mit Zeilenende; getrennt wird nur an LF (nicht an NEL oder U+2028 wie bei ``splitlines``)."""
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _strip_eol(s: str) -> str:
    if s.endswith("\n"):
        s = s[:-1]
    return s[:-1] if s.endswith("\r") else s


def _wiso_records(text: str) -> Iterable[tuple[int, list[str]]]:
    """Datensätze in der WISO-Schreibweise: jeder Wert in Anführungszeichen, innere nicht verdoppelt.

    Werte trennt allein die Folge ``";"``. Endet eine Zeile nicht mit einem Anführungszeichen und fehlen
    noch Trennfolgen, setzt sich der Wert in der nächsten Zeile fort (Zeilenumbruch im Wert bleibt erhalten).
    Ein Wert, der selbst ``";"`` enthält, ist in dieser Schreibweise nicht eindeutig; die Zeile fällt dann
    durch die falsche Feldanzahl auf.
    """
    lines = _physical_lines(text)
    expected: int | None = None
    i = 0
    while i < len(lines):
        start = i + 1
        record = lines[i]
        i += 1
        if _strip_eol(record) == "":
            yield start, []
            continue
        while (
            expected is not None
            and record.count(_WISO_SEP) < expected
            and not _strip_eol(record).endswith(QUOTE)
            and i < len(lines)
        ):
            record += lines[i]
            i += 1
        body = _strip_eol(record)
        if len(body) < 2 or not body.startswith(QUOTE) or not body.endswith(QUOTE):
            raise WisoFormatError(f"Zeile {start}: Werte stehen nicht durchgehend in Anführungszeichen.")
        values = body[1:-1].split(_WISO_SEP)
        if expected is None:
            expected = len(values) - 1
        yield start, values


def _check_header(result: ParseResult) -> None:
    seen: set[str] = set()
    for col in result.header:
        if col in seen:
            raise WisoFormatError(f"Spalte „{col}“ kommt mehrfach vor.")
        seen.add(col)
    for col in result.missing_columns:
        result.issues.append(Issue(1, col, "Spalte fehlt in der Datei", "warning"))
    for col in result.unknown_columns:
        result.issues.append(Issue(1, col, "Unbekannte Spalte – wird nicht übernommen", "warning"))
    if (
        result.header
        and result.header != list(WISO_COLUMNS)
        and not result.missing_columns
        and not result.unknown_columns
    ):
        result.issues.append(Issue(1, None, "Spaltenreihenfolge weicht vom WISO-Format ab", "warning"))


# ------------------------------------------------------------------------------------------ Schreiben

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def guard_formula(value: str) -> str:
    """Schutz vor Formel-Injektion (OWASP „CSV Injection“): Apostroph voranstellen."""
    return "'" + value if value.startswith(_FORMULA_START) else value


@dataclass(frozen=True)
class ExportResult:
    data: bytes
    guarded_cells: int  # Anzahl der durch den Formelschutz veränderten Zellen (nur ``safe``)


def export(
    rows: Iterable[Mapping[str, str]],
    *,
    mode: ExportMode = ExportMode.SAFE,
    encoding: Encoding = Encoding.UTF8,
    bom: bool = True,
    line_ending: str = "\r\n",
    columns: Sequence[str] = WISO_COLUMNS,
    quoting: Quoting = Quoting.RFC,
    final_newline: bool = True,
) -> ExportResult:
    """WISO-kompatible Datei schreiben: Semikolon, jeder Wert in Anführungszeichen.

    ``quoting`` RFC verdoppelt Anführungszeichen im Wert (für Tabellenprogramme), WISO lässt sie wie in
    WISO unverändert. ``line_ending`` und ``final_newline`` (Zeilenende nach der letzten Zeile) erlauben den
    Rückexport im Aufbau der Quelldatei. Fehlende Werte werden als leere Zeichenkette geschrieben. Nicht
    darstellbare Zeichen und in der WISO-Schreibweise nicht eindeutige Werte führen zu ``WisoFormatError``
    statt zu Verlusten.
    """
    if line_ending not in ("\r\n", "\n"):
        raise ValueError("Zeilenende muss CRLF oder LF sein")
    if bom and encoding != Encoding.UTF8:
        raise ValueError("Eine BOM ist nur bei UTF-8 möglich")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=DELIMITER, quotechar=QUOTE, quoting=csv.QUOTE_ALL, lineterminator=line_ending)

    def write(values: list[str]) -> None:
        if quoting == Quoting.RFC:
            writer.writerow(values)
        else:
            buf.write(QUOTE + _WISO_SEP.join(values) + QUOTE + line_ending)

    write(list(columns))
    guarded = 0
    for line, row in enumerate(rows, start=2):
        out: list[str] = []
        for col in columns:
            v = row.get(col, "") or ""
            if mode == ExportMode.SAFE:
                g = guard_formula(v)
                guarded += g != v
                v = g
            if quoting == Quoting.WISO and (_WISO_SEP in v or v.startswith(DELIMITER + QUOTE)):
                raise WisoFormatError(
                    f'Zeile {line}, Spalte {col}: Der Wert enthält die Zeichenfolge ";" und lässt sich in der '
                    "WISO-Schreibweise nicht eindeutig schreiben."
                )
            out.append(v)
        write(out)
    text = buf.getvalue()
    if not final_newline:
        text = text[: -len(line_ending)]
    try:
        data = text.encode(encoding.value, errors="strict")
    except UnicodeEncodeError as exc:
        line = text[: exc.start].count(line_ending) + 1
        raise WisoFormatError(
            f"Zeile {line}: Das Zeichen „{text[exc.start]}“ ist in {encoding.value} nicht darstellbar. "
            "Bitte UTF-8 wählen."
        ) from None
    return ExportResult(data=(b"\xef\xbb\xbf" if bom else b"") + data, guarded_cells=guarded)
