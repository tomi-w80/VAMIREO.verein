"""Leser für Kontoauszüge (Phase 0.4.1, V-F-05): CAMT, MT940, CSV.

Nur erfundene Dateien (tests/fixtures/bank, V-X-04); geprüft wird auch die sichere XML-Verarbeitung (TA-X02).
"""

import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain import bank_statements as bs

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "bank"
OWN = "DE02120300000000202051"


def _read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_detect_format() -> None:
    assert bs.detect_format(_read("camt053_beispiel.xml")) == "camt"
    assert bs.detect_format(_read("mt940_beispiel.sta")) == "mt940"
    assert bs.detect_format(_read("csv_beispiel.csv")) == "csv"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.xml", _read("camt053_beispiel.xml"))
    assert bs.detect_format(buf.getvalue()) == "zip"


def test_camt053_entries_balances_split_and_pending() -> None:
    r = bs.parse(_read("camt053_beispiel.xml"), own_iban=OWN)
    assert r.format == "camt.053"
    (stmt,) = r.statements
    assert stmt.account_iban == OWN
    assert stmt.opening_balance == Decimal("1000.00") and stmt.closing_balance == Decimal("1067.50")
    assert stmt.balance_ok is True and stmt.entry_count == 4
    first, split_a, split_b, fee, pending = r.entries
    assert first.amount == Decimal("50.00") and first.booking_date == date(2027, 3, 2)
    assert first.counterparty_name == "Erika Mustermann"
    assert first.counterparty_iban == "DE89370400440532013000" and first.counterparty_bic == "COBADEFFXXX"
    assert first.purpose == "BR-2027-00001 Mitgliedsbeitrag 10.081"
    assert first.bank_reference == "2027030200001" and first.end_to_end_id == "R-2027-00001"
    assert first.booking_text == "GUTSCHR. UEBERWEISUNG"
    # Sammelbuchung mit Einzelbeträgen wird aufgeteilt; Bankreferenz je Teil eindeutig
    assert (split_a.amount, split_b.amount) == (Decimal("20.00"), Decimal("10.00"))
    assert (split_a.bank_reference, split_b.bank_reference) == ("2027030300002/1", "2027030300002/2")
    assert split_b.counterparty_name == "Lena Probe"
    # Ausgang: Gegenseite ist der Zahlungsempfänger
    assert fee.amount == Decimal("-12.50") and fee.counterparty_name == "Beispiel GmbH"
    assert pending.pending is True and not pending.errors


def test_camt_without_own_iban_uses_direction_and_detects_broken_balance() -> None:
    data = _read("camt053_beispiel.xml").replace(b'<Amt Ccy="EUR">1067.50</Amt>', b'<Amt Ccy="EUR">1070.00</Amt>')
    r = bs.parse(data)
    assert r.statements[0].balance_ok is False
    assert r.entries[0].counterparty_name == "Erika Mustermann"


@pytest.mark.parametrize(
    "payload",
    [
        b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><Document>&b;</Document>',
        b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/passwd">]><Document>&x;</Document>',
        b'<?xml version="1.0"?><!DOCTYPE Document SYSTEM "http://example.invalid/x.dtd"><Document/>',
    ],
)
def test_xml_with_dtd_or_entities_is_rejected(payload: bytes) -> None:
    with pytest.raises(bs.StatementFormatError, match="Sicherheitsgründen"):
        bs.parse(payload)


def test_xml_errors() -> None:
    with pytest.raises(bs.StatementFormatError, match="nicht wohlgeformt"):
        bs.parse(b"<Document><BkToCstmrStmt>")
    with pytest.raises(bs.StatementFormatError, match="kein Kontoauszug"):
        bs.parse(b"<Document><Other/></Document>")
    with pytest.raises(bs.StatementFormatError, match="leer"):
        bs.parse(b"")


def test_camt_zip_with_two_statements_and_limits() -> None:
    camt = _read("camt053_beispiel.xml")
    second = camt.replace(b"2027030", b"2027031").replace(b"2027-03-0001", b"2027-03-0002")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("b.xml", second)
        zf.writestr("a.xml", camt)
        zf.writestr("hinweis.txt", b"wird ignoriert")
    r = bs.parse(buf.getvalue(), own_iban=OWN)
    assert len(r.statements) == 2 and len(r.entries) == 10
    assert [e.position for e in r.entries] == list(range(1, 11))
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("x.txt", b"x")
    with pytest.raises(bs.StatementFormatError, match="keine CAMT-Datei"):
        bs.parse(empty.getvalue())
    with pytest.raises(bs.StatementFormatError, match="beschädigt"):
        bs.parse(b"PK\x03\x04kaputt")
    # verschlüsseltes Archiv (Bit 0 der Flags im lokalen und im zentralen Eintrag gesetzt) wird nicht geöffnet
    enc = io.BytesIO()
    with zipfile.ZipFile(enc, "w") as zf:
        zf.writestr("a.xml", camt)
    raw = bytearray(enc.getvalue())
    for sig, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        raw[raw.index(sig) + offset] |= 0x1
    with pytest.raises(bs.StatementFormatError, match="erschlüssel"):
        bs.parse(bytes(raw))


def test_mt940_fields_86_and_balances() -> None:
    r = bs.parse(_read("mt940_beispiel.sta"))
    assert r.format == "mt940"
    (stmt,) = r.statements
    assert stmt.account_ref == "12030000/202051" and stmt.account_iban is None
    assert stmt.balance_ok is True and stmt.closing_balance == Decimal("1037.50")
    credit, fee = r.entries
    assert credit.amount == Decimal("50.00") and credit.booking_date == date(2027, 3, 2)
    # Zeilenumbruch mitten im Wort („Mitglied“ / „sbeitrag“) wird wieder zusammengesetzt; SEPA-Kennzeichen zerlegt
    assert credit.purpose == "BR-2027-00001 Mitgliedsbeitrag 10.081"
    assert credit.end_to_end_id == "R-2027-00001"
    assert credit.counterparty_name == "Erika Mustermann"
    assert credit.counterparty_iban == "DE89370400440532013000"
    assert credit.booking_text == "GUTSCHR. UEBERWEISUNG"
    assert fee.amount == Decimal("-12.50") and fee.purpose == "Kontofuehrung Maerz"


def test_mt940_year_boundary_reversal_and_errors() -> None:
    data = (
        b":20:X\n:25:DE02120300000000202051\n:60F:C261231EUR0,00\n"
        b":61:2701021231RD5,00NMSCNONREF\n:86:Ruecklastschrift ohne Struktur\n"
        b":61:kaputt\n:62F:C270102EUR5,00\n-\n"
    )
    r = bs.parse(data)
    assert r.statements[0].account_iban == OWN
    good, bad = r.entries
    assert good.booking_date == date(2026, 12, 31) and good.value_date == date(2027, 1, 2)
    assert good.amount == Decimal("5.00") and good.reversal is True
    assert good.purpose == "Ruecklastschrift ohne Struktur"
    assert bad.errors
    with pytest.raises(bs.StatementFormatError, match="MT942"):
        bs.parse(b":20:X\n:25:1/2\n:34F:EUR0,\n")


def test_csv_suggestion_cp1252_and_pending() -> None:
    r = bs.parse(_read("csv_beispiel.csv"))
    assert r.format == "csv" and r.csv_delimiter == ";" and r.csv_header_row == 1
    assert r.csv_columns["counterparty_name"] == "Beguenstigter/Zahlungspflichtiger"
    assert r.csv_columns["own_iban"] == "Auftragskonto"
    assert r.statements[0].account_iban == OWN
    first, fee, pending = r.entries
    assert first.counterparty_name == "Jürgen Beispiel"  # Windows-1252 erkannt
    assert first.booking_date == date(2027, 3, 2) and first.amount == Decimal("50.00")
    assert fee.amount == Decimal("-12.50") and fee.end_to_end_id is None  # NOTPROVIDED
    assert fee.purpose == "Kontoführung März"
    assert pending.pending is True


def test_csv_explicit_mapping_debit_credit_and_errors() -> None:
    data = (
        b"Kontoauszug Beispielverein\n\nDatum;Soll;Haben;Text\n"
        b"01.03.2027;;100,00;Spende\n02.03.2027;1.234,56;;Miete\nkein Datum;5,00;;Fehler\n"
    )
    assert bs.guess_header_row(bs.read_csv_rows(data)[0]) == 1  # „Datum“ allein reicht nicht: Vorgabe Zeile 1
    mapping = {"header_row": 3, "columns": {"booking_date": "Datum", "debit": "Soll", "credit": "Haben",
                                            "purpose": "Text"}}  # fmt: skip
    r = bs.parse(data, csv_mapping=mapping)
    spende, miete, fehler = r.entries
    assert spende.amount == Decimal("100.00") and miete.amount == Decimal("-1234.56")
    assert fehler.errors and "nicht lesbar" in fehler.errors[0]
    with pytest.raises(bs.StatementFormatError, match="Spalten nicht in der Datei"):
        bs.parse(data, csv_mapping={"header_row": 3, "columns": {"booking_date": "Gibt es nicht"}})
    missing = bs.parse(data, csv_mapping={"header_row": 3, "columns": {"purpose": "Text"}})
    assert not missing.entries and missing.warnings


@pytest.mark.parametrize(
    ("raw", "decimal", "expected"),
    [("1.234,56", ",", "1234.56"), ("-12,50", ",", "-12.50"), ("12,50-", ",", "-12.50"), ("1,234.56", ".", "1234.56"),
     ("12,345", ",", None), ("", ",", None), ("abc", ",", None), ("50,00 €", ",", "50.00")],
)  # fmt: skip
def test_csv_amounts(raw: str, decimal: str, expected: str | None) -> None:
    value = bs.parse_csv_amount(raw, decimal)
    assert (str(value) if value is not None else None) == expected


def test_fingerprint_ignores_line_breaks_and_case() -> None:
    a = bs.Entry(
        position=1, booking_date=date(2027, 3, 2), amount=Decimal("50.00"), purpose="BR-2027 Mitglieds beitrag"
    )
    b = bs.Entry(position=2, booking_date=date(2027, 3, 2), amount=Decimal("50.00"), purpose="br-2027 mitgliedsbeitrag")
    c = bs.Entry(position=3, booking_date=date(2027, 3, 2), amount=Decimal("50.01"), purpose="br-2027 mitgliedsbeitrag")
    assert bs.fingerprint(a) == bs.fingerprint(b) != bs.fingerprint(c)
    assert bs.loose_key(a) == "2027-03-02|50.00"
    assert bs.fingerprint(bs.Entry(position=4)) is None
