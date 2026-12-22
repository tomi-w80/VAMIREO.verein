"""WISO-Mitgliederstammdaten: Lesen, Prüfen, Schreiben, Rundlauf (V-I-01–V-I-03, V-I-06, AT-01 Formatteil).

Ausschließlich fiktive Daten (V-X-04). Die Fixture-Datei wird von keinem Test verändert.
"""

from pathlib import Path

import pytest

from app.domain.wiso_csv import (
    WISO_COLUMNS,
    DateProfile,
    Encoding,
    ExportMode,
    Quoting,
    WisoFormatError,
    export,
    guard_formula,
    parse,
    parse_date,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "wiso" / "mitglieder_fiktiv.csv"
# Erfundene Werte in der beobachteten WISO-Schreibweise: Windows-1252, CRLF, alles in Anführungszeichen,
# innere Anführungszeichen nicht verdoppelt, NUMMER mit Tausenderpunkt, ART 0/1
WISO_STYLE = FIXTURE.with_name("mitglieder_wiso_schreibweise.csv")
HEADER = ";".join(f'"{c}"' for c in WISO_COLUMNS)


def _row(**values: str) -> dict[str, str]:
    r = dict.fromkeys(WISO_COLUMNS, "")
    r.update({k.replace("__", " ").upper(): v for k, v in values.items()})
    return r


def _csv(*rows: dict[str, str], line_ending: str = "\r\n") -> str:
    lines = [HEADER]
    for r in rows:
        lines.append(";".join('"' + r[c].replace('"', '""') + '"' for c in WISO_COLUMNS))
    return line_ending.join(lines) + line_ending


def test_kopfzeile_hat_genau_die_55_spalten_des_pflichtenhefts() -> None:
    assert len(WISO_COLUMNS) == 55
    assert len(set(WISO_COLUMNS)) == 55
    assert WISO_COLUMNS[0] == "DBINDEX" and WISO_COLUMNS[-1] == "ANSPRECHPARTNER EMAIL"
    assert [c for c in WISO_COLUMNS if c.startswith("INDIVIDUELL")] == [f"INDIVIDUELL{i}" for i in range(1, 21)]


def test_fixture_wird_vollstaendig_und_unveraendert_gelesen() -> None:
    result = parse(FIXTURE.read_bytes())
    assert result.encoding == Encoding.UTF8 and result.had_bom and result.line_ending == "\r\n"
    assert result.header == list(WISO_COLUMNS)
    assert result.missing_columns == [] and result.unknown_columns == []
    assert result.errors == []
    assert len(result.rows) == 4
    erika, max_, firma, wien = result.rows
    # Werte bleiben Zeichenketten: führende Nullen, Telefonnummern, Nummern
    assert erika.values["PLZ"] == "01234" and erika.values["NUMMER"] == "0001"
    assert erika.values["TELEFON1"] == "+49 30 1234567"
    assert erika.values["INDIVIDUELL2"] == 'Spitzname "Eri"'
    assert erika.external_id == "1001"
    # Mehrzeiliger Inhalt mit Semikolon; die Zeilennummer zählt physische Zeilen
    assert max_.values["INDIVIDUELL3"] == "Zeile eins\r\nZeile zwei; mit Semikolon"
    assert max_.line == 3 and firma.line == 5
    assert firma.values["PLZ"] == "00999" and firma.values["INDIVIDUELL20"] == "=SUMME(1;2)"
    assert firma.values["ANSPRECHPARTNER VORNAME"] == "Ayşe"
    assert wien.values["VORNAME"] == "Jörg-Søren"
    assert wien.values["INDIVIDUELL4"] == "  führende und folgende Leerzeichen  "
    assert any(i.line == wien.line and i.severity == "warning" for i in result.issues)


def test_wiso_schreibweise_mit_unverdoppelten_anfuehrungszeichen_wird_gelesen() -> None:
    original = WISO_STYLE.read_bytes()
    with pytest.raises(WisoFormatError, match="nicht zulässig"):
        parse(original)  # UTF-8 wird nicht geraten
    result = parse(original, encoding=Encoding.CP1252)
    assert result.quoting == Quoting.WISO and result.line_ending == "\r\n" and not result.had_bom
    assert result.header == list(WISO_COLUMNS) and result.errors == []
    assert len(result.rows) == 10
    by_index = {r.external_id: r for r in result.rows}
    assert by_index["7"].values["NACHNAMEFIRMA"] == 'KGV "Gartenfreude"'
    assert by_index["8"].values["ZUSATZ"] == 'Wohnpark "Seeblick"'
    assert by_index["3"].values["NACHNAMEFIRMA"] == "Müßig-Ärgerlich" and by_index["3"].values["NUMMER"] == "10.002"
    assert by_index["15"].values["TELEFON1"] == "+49 3999 \u2013 1234"  # Halbgeviertstrich nur in Windows-1252
    assert by_index["20"].values["INDIVIDUELL3"] == "Erste Zeile\r\nzweite Zeile"
    assert by_index["20"].values["NACHNAMEFIRMA"] == "Ångström "
    assert [r.external_id for r in result.rows][:3] == ["3", "1", "12"]  # Reihenfolge der Datei bleibt
    assert any("WISO-Schreibweise" in i.message for i in result.issues)


def test_wiso_schreibweise_rundlauf_ist_byte_genau() -> None:
    original = WISO_STYLE.read_bytes()
    rows = [r.values for r in parse(original, encoding=Encoding.CP1252).rows]
    out = export(rows, mode=ExportMode.RAW, encoding=Encoding.CP1252, bom=False, quoting=Quoting.WISO)
    assert out.data == original


def test_wiso_schreibweise_meldet_fehlerhafte_zeilen() -> None:
    header = ";".join(f'"{c}"' for c in WISO_COLUMNS)
    ok = '"' + '";"'.join(["1", "1", "10.000", "", "", 'A "B"'] + [""] * 49) + '"'
    short = '"' + '";"'.join(["2", "1", 'C "D"']) + '"'
    result = parse(("\r\n".join([header, ok, short, ok.replace('"1";"1"', '"3";"1"', 1)]) + "\r\n").encode())
    assert result.quoting == Quoting.WISO
    assert [r.external_id for r in result.rows] == ["1", "3"]
    assert any(i.line == 3 and "Felder" in i.message for i in result.errors)
    with pytest.raises(WisoFormatError, match="nicht eindeutig"):
        export([_row(nachnamefirma='a";"b')], mode=ExportMode.RAW, quoting=Quoting.WISO)


def test_rundlauf_raw_ist_byte_genau() -> None:
    original = FIXTURE.read_bytes()
    rows = [r.values for r in parse(original).rows]
    assert export(rows, mode=ExportMode.RAW).data == original


@pytest.mark.parametrize("encoding", [Encoding.CP1252, Encoding.LATIN1])
def test_windows_1252_und_iso_8859_1_als_alternative(encoding: Encoding) -> None:
    text = _csv(_row(dbindex="7", nachnamefirma="Müller-Lüdenscheidt", vorname="Jürgen", plz="01067", ort="Dresden"))
    result = parse(text.encode(encoding.value), encoding=encoding)
    assert result.errors == []
    assert result.rows[0].values["NACHNAMEFIRMA"] == "Müller-Lüdenscheidt"
    assert not result.had_bom
    out = export([r.values for r in result.rows], mode=ExportMode.RAW, encoding=encoding, bom=False)
    assert out.data == text.encode(encoding.value)


def test_falsche_kodierung_wird_mit_zeile_gemeldet_statt_geraten() -> None:
    data = _csv(_row(dbindex="1", nachnamefirma="Groß")).encode("cp1252")
    with pytest.raises(WisoFormatError, match=r"Zeile 2: .*Windows-1252"):
        parse(data)


def test_bom_mit_falscher_kodierung_wird_abgelehnt() -> None:
    data = b"\xef\xbb\xbf" + _csv(_row(dbindex="1", nachnamefirma="A")).encode()
    with pytest.raises(WisoFormatError, match="UTF-8"):
        parse(data, encoding=Encoding.CP1252)


def test_lf_und_crlf_werden_erkannt() -> None:
    lf = parse(_csv(_row(dbindex="1", nachnamefirma="A"), line_ending="\n").encode())
    assert lf.line_ending == "\n" and lf.errors == []
    mixed = parse(
        (
            HEADER + "\r\n" + _csv(_row(dbindex="1", nachnamefirma="A")).split("\r\n", 1)[1].replace("\r\n", "\n")
        ).encode()
    )
    assert mixed.line_ending == "gemischt"


def test_leere_werte_bleiben_leer() -> None:
    result = parse(_csv(_row(dbindex="1", nachnamefirma="Nur Name")).encode())
    values = result.rows[0].values
    assert values["VORNAME"] == "" and values["GEBURTSTAG"] == "" and values["DBINDEX"] == "1"


def test_zeile_mit_falscher_feldanzahl_wird_zeilenbezogen_gemeldet() -> None:
    good = _csv(_row(dbindex="1", nachnamefirma="A"))
    data = (good + '"2";"Mitglied"\r\n' + _csv(_row(dbindex="3", nachnamefirma="C")).split("\r\n", 1)[1]).encode()
    result = parse(data)
    assert [r.external_id for r in result.rows] == ["1", "3"]
    assert [(i.line, i.message) for i in result.errors] == [(3, "2 statt 55 Felder – Zeile wird nicht übernommen")]


def test_offenes_anfuehrungszeichen_bricht_mit_zeilenangabe_ab() -> None:
    data = (HEADER + '\r\n"1";"ohne Ende\r\n').encode()
    with pytest.raises(WisoFormatError, match="Zeile 2"):
        parse(data)


def test_fehlende_unbekannte_und_doppelte_spalten() -> None:
    result = parse(b'"DBINDEX";"NACHNAMEFIRMA";"LIEBLINGSFARBE"\r\n"1";"A";"blau"\r\n')
    assert "VORNAME" in result.missing_columns and len(result.missing_columns) == 53
    assert result.unknown_columns == ["LIEBLINGSFARBE"]
    assert all(i.severity == "warning" for i in result.issues if i.line == 1)
    with pytest.raises(WisoFormatError, match="mehrfach"):
        parse(b'"DBINDEX";"DBINDEX"\r\n"1";"2"\r\n')


def test_datumsprofile_und_pruefung_ohne_veraenderung() -> None:
    assert parse_date("01.02.1970", DateProfile.DE).isoformat() == "1970-02-01"
    assert parse_date("1970-02-01", DateProfile.ISO).isoformat() == "1970-02-01"
    assert parse_date("", DateProfile.DE) is None
    for bad in ("1.2.1970", "31.02.2020", "1970-02-01"):
        with pytest.raises(ValueError):
            parse_date(bad, DateProfile.DE)
    result = parse(_csv(_row(dbindex="1", nachnamefirma="A", geburtstag="31.02.2020", aktivbis="2020-01-01")).encode())
    errs = {(i.column, i.severity) for i in result.issues}
    assert ("GEBURTSTAG", "error") in errs and ("AKTIVBIS", "error") in errs
    assert result.rows[0].values["GEBURTSTAG"] == "31.02.2020"
    iso = parse(
        _csv(_row(dbindex="1", nachnamefirma="A", aktivbis="2020-01-01")).encode(), date_profile=DateProfile.ISO
    )
    assert iso.errors == []


def test_pflichtangabe_und_hinweise() -> None:
    result = parse(_csv(_row(dbindex="", nachnamefirma="", email="kein-at-zeichen")).encode())
    found = {(i.column, i.severity) for i in result.issues}
    assert ("NACHNAMEFIRMA", "error") in found
    assert ("DBINDEX", "warning") in found and ("EMAIL", "warning") in found


def test_formelschutz_im_sicheren_export() -> None:
    assert guard_formula("=SUMME(1;2)") == "'=SUMME(1;2)"
    assert guard_formula("+49 30 1") == "'+49 30 1"
    assert guard_formula("@cmd") == "'@cmd"
    assert guard_formula("\tx") == "'\tx"
    assert guard_formula("Normal") == "Normal"
    rows = [r.values for r in parse(FIXTURE.read_bytes()).rows]
    safe = export(rows)
    text = safe.data.decode("utf-8-sig")
    assert '"\'=SUMME(1;2)"' in text and '"\'+49 30 1234567"' in text and '"\'-0"' in text
    assert safe.guarded_cells == 3
    # Der sichere Export ist bewusst nicht verlustfrei; dafür gibt es den Modus RAW
    assert safe.data != FIXTURE.read_bytes()


def test_nicht_darstellbares_zeichen_wird_nicht_ersetzt() -> None:
    with pytest.raises(WisoFormatError, match="Zeile 2.*„ş“"):
        export([_row(nachnamefirma="Ayşe")], encoding=Encoding.CP1252, bom=False)


def test_export_ergaenzt_fehlende_werte_leer_und_behaelt_reihenfolge() -> None:
    out = export([{"NACHNAMEFIRMA": "Nur Name"}], mode=ExportMode.RAW, bom=False, line_ending="\n").data.decode()
    header, line, end = out.split("\n")
    assert header == HEADER and end == ""
    cells = line.split(";")
    assert len(cells) == 55 and cells[5] == '"Nur Name"' and cells[0] == '""'


@pytest.mark.parametrize("encoding", [Encoding.UTF8, Encoding.CP1252])
@pytest.mark.parametrize("line_ending", ["\r\n", "\n"])
def test_zufaelliger_rundlauf_raw_ist_verlustfrei(encoding: Encoding, line_ending: str) -> None:
    import random

    rng = random.Random(4711)  # fester Startwert: reproduzierbar
    alphabet = "abcXYZ0123 äöüÄÖÜß€\"';,=+-@\t\r\n"
    rows = [
        {c: "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12))) for c in WISO_COLUMNS} for _ in range(40)
    ]
    for r in rows:
        r["NACHNAMEFIRMA"] = r["NACHNAMEFIRMA"] or "X"
    data = export(
        rows, mode=ExportMode.RAW, encoding=encoding, bom=encoding == Encoding.UTF8, line_ending=line_ending
    ).data
    result = parse(data, encoding=encoding)
    assert [r.values for r in result.rows] == rows
    assert not [i for i in result.issues if "Felder" in i.message]


def test_export_without_final_newline() -> None:
    row = dict.fromkeys(WISO_COLUMNS, "") | {WISO_COLUMNS[1]: "Muster"}
    with_nl = export([row], encoding=Encoding.CP1252, bom=False, line_ending="\n").data
    without = export([row], encoding=Encoding.CP1252, bom=False, line_ending="\n", final_newline=False).data
    assert with_nl.endswith(b'"\n') and without == with_nl[:-1] and b"\r" not in with_nl
