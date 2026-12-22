"""CSV-Format „Mitgliederliste“ (Vorgabe des Vereins vom 22.12.2026): Lesen und Prüfen, ohne Datenbank.

Kopfzeile (Semikolon, Reihenfolge beliebig, Groß-/Kleinschreibung egal)::

    Mitgliedsnummer;Anrede;Name;Vorname;Straße;PLZ;Ort;Ortsteil;Telefon;E-Mail;Geb.Datum;Kategorie;
    Beginn der Mitgliedschaft;Ende der Mitgliedschaft;IBAN;Spende

Pflicht ist nur die Spalte „Name“. Werte werden als Text gelesen: führende Nullen der PLZ bleiben erhalten,
nichts wird stillschweigend umgewandelt. Datumswerte im Format TT.MM.JJJJ, Beträge wie „12,50“ oder „12.50“.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from app.domain import iban as ibandom
from app.domain.wiso_csv import Encoding, Issue, WisoFormatError, decode

PROFILE = "member_list"
PROFILE_NAME = "Mitgliederliste (CSV)"
SOURCE = "mitgliederliste"

COLUMNS: tuple[str, ...] = (
    "Mitgliedsnummer",
    "Anrede",
    "Name",
    "Vorname",
    "Straße",
    "PLZ",
    "Ort",
    "Ortsteil",
    "Telefon",
    "E-Mail",
    "Geb.Datum",
    "Kategorie",
    "Beginn der Mitgliedschaft",
    "Ende der Mitgliedschaft",
    "IBAN",
    "Spende",
)
#: Spalte → Feld des Kontakts (Textfelder)
TEXT_FIELDS: tuple[tuple[str, str], ...] = (
    ("Anrede", "salutation"),
    ("Name", "last_name"),
    ("Vorname", "first_name"),
    ("Straße", "street"),
    ("PLZ", "postal_code"),
    ("Ort", "city"),
    ("Ortsteil", "district"),
    ("Telefon", "phone1"),
    ("E-Mail", "email"),
)
DATE_FIELDS: tuple[tuple[str, str], ...] = (
    ("Geb.Datum", "birth_date"),
    ("Beginn der Mitgliedschaft", "entry_date"),
    ("Ende der Mitgliedschaft", "exit_date"),
)
#: Mehrere Funktionen in einer Zelle werden durch Komma getrennt
CATEGORY_SEPARATOR = ","
#: Anrede, bei der der Eintrag als Organisation angelegt wird
ORGANIZATION_SALUTATIONS = frozenset({"firma", "verein", "organisation"})

_BY_KEY = {c.casefold(): c for c in COLUMNS}
_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_AMOUNT = re.compile(r"\d{1,9}([.,]\d{1,2})?")


@dataclass
class ListRow:
    line: int
    values: dict[str, str]

    @property
    def number(self) -> str:
        return self.values.get("Mitgliedsnummer", "").strip()


@dataclass
class ParseResult:
    encoding: Encoding
    had_bom: bool
    line_ending: str
    header: list[str]
    rows: list[ListRow] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


def parse_date(value: str) -> date | None:
    """TT.MM.JJJJ (auch T.M.JJJJ); leer → None. Ungültig → ValueError."""
    v = value.strip()
    if not v:
        return None
    m = _DATE.fullmatch(v)
    if not m:
        raise ValueError("Datum bitte als TT.MM.JJJJ angeben")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))


def parse_amount(value: str) -> Decimal | None:
    """Betrag wie „12,50“, „12.50“, „12“ oder „12,50 €“; leer → None. Ungültig → ValueError."""
    v = value.strip().removesuffix("€").removesuffix("EUR").strip()
    if not v:
        return None
    if not _AMOUNT.fullmatch(v):
        raise ValueError("Betrag bitte als Zahl mit höchstens zwei Nachkommastellen angeben, z. B. 12,50")
    try:
        return Decimal(v.replace(",", "."))
    except InvalidOperation:  # pragma: no cover – durch den Ausdruck ausgeschlossen
        raise ValueError("Ungültiger Betrag") from None


def categories(value: str) -> list[str]:
    seen: dict[str, str] = {}
    for part in value.split(CATEGORY_SEPARATOR):
        name = part.strip()
        if name and name.casefold() not in seen:
            seen[name.casefold()] = name
    return list(seen.values())


def parse(data: bytes, encoding: Encoding = Encoding.UTF8) -> ParseResult:
    """Datei lesen. Formatfehler der ganzen Datei → ``WisoFormatError``; Zeilenfehler als ``Issue``."""
    text, had_bom = decode(data, encoding)
    crlf, lf = text.count("\r\n"), text.count("\n")
    line_ending = "\r\n" if crlf and crlf == lf else "\n" if lf and not crlf else "gemischt" if lf else "\r\n"
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=";", quotechar='"')
    try:
        header = next(reader)
    except StopIteration:
        raise WisoFormatError("Die Datei enthält keine Kopfzeile.") from None
    names = [h.strip().lstrip("\ufeff") for h in header]
    result = ParseResult(encoding=encoding, had_bom=had_bom, line_ending=line_ending, header=names)
    canonical: list[str | None] = []
    for h in names:
        key = _BY_KEY.get(h.casefold())
        if key is None:
            result.issues.append(Issue(1, h or None, f"Unbekannte Spalte „{h}“ wird nicht übernommen", "warning"))
        elif key in canonical:
            raise WisoFormatError(f"Die Spalte „{key}“ kommt mehrfach vor.")
        canonical.append(key)
    if "Name" not in canonical:
        raise WisoFormatError(
            "Die Kopfzeile passt nicht zum Format „Mitgliederliste“: Die Spalte „Name“ fehlt. Erwartet wird "
            "eine Kopfzeile mit Semikolon, z. B. " + ";".join(COLUMNS) + "."
        )
    if missing := [c for c in COLUMNS if c not in canonical]:
        result.issues.append(
            Issue(1, None, "Spalten fehlen und werden nicht übernommen: " + ", ".join(missing), "warning")
        )
    while True:
        line = reader.line_num + 1
        try:
            raw = next(reader)
        except StopIteration:
            break
        except csv.Error as exc:
            raise WisoFormatError(f"Zeile {line}: Die Datei ist nicht lesbar ({exc}).") from None
        if not any(v.strip() for v in raw):
            continue  # leere Zeile
        if len(raw) != len(names):
            result.issues.append(
                Issue(line, None, f"Die Zeile hat {len(raw)} statt {len(names)} Felder und wird nicht übernommen")
            )
            continue
        values = {key: v for key, v in zip(canonical, raw, strict=True) if key is not None}
        result.rows.append(ListRow(line=line, values=values))
        _check_row(result, line, values)
    return result


def _check_row(result: ParseResult, line: int, values: dict[str, str]) -> None:
    def issue(column: str, message: str, severity: str = "error") -> None:
        result.issues.append(Issue(line, column, message, severity))

    if not values.get("Name", "").strip():
        issue("Name", "Pflichtfeld: Name fehlt")
    for col, _attr in DATE_FIELDS:
        try:
            parse_date(values.get(col, ""))
        except ValueError as exc:
            issue(col, str(exc))
    try:
        if (amount := parse_amount(values.get("Spende", ""))) is not None and amount < 0:
            issue("Spende", "Der Betrag darf nicht negativ sein")
    except ValueError as exc:
        issue("Spende", str(exc))
    raw_iban = values.get("IBAN", "").strip()
    if raw_iban and (msg := ibandom.check(ibandom.normalize(raw_iban))):
        issue("IBAN", f"{msg} – die Bankverbindung wird nicht übernommen, die übrigen Angaben schon", "warning")


def mask_values(values: dict[str, str]) -> dict[str, str]:
    """Zeilenwerte für Vorschau, Bericht und Quellkennung: IBAN nur maskiert (nie im Klartext speichern)."""
    out = dict(values)
    raw = out.get("IBAN", "").strip()
    if raw:
        norm = ibandom.normalize(raw)
        out["IBAN"] = ibandom.mask(norm) if len(norm) >= 8 else "…"
    return out
