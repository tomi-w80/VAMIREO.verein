"""IBAN-Prüfung und Format „Mitgliederliste“ ohne Datenbank (0.3.7). Nur Beispielwerte (V-X-04)."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain import iban
from app.domain import member_list_csv as mlc
from app.domain.wiso_csv import Encoding, WisoFormatError


def test_iban_check_mask_and_group() -> None:
    value = iban.normalize(" de89 3704 0044 0532 0130 00 ")
    assert value == "DE89370400440532013000" and iban.check(value) is None
    assert iban.mask(value) == "DE89 … 3000"
    assert iban.group(value) == "DE89 3704 0044 0532 0130 00"
    assert "Prüfziffer" in (iban.check("DE88370400440532013000") or "")
    assert "22 Zeichen" in (iban.check("DE8937040044053201300") or "")
    assert iban.check("GB82WEST12345698765432") is None
    assert iban.check("12345") is not None
    assert iban.check_bic("COBADEFFXXX") is None and iban.check_bic("COBADEF") is not None


def test_dates_amounts_and_categories() -> None:
    assert mlc.parse_date("07.02.1986") == date(1986, 2, 7)
    assert mlc.parse_date("1.3.1975") == date(1975, 3, 1)
    assert mlc.parse_date(" ") is None
    for bad in ("1986-02-07", "31.02.1990", "7/2/1986"):
        with pytest.raises(ValueError):
            mlc.parse_date(bad)
    assert mlc.parse_amount("12,50") == Decimal("12.50")
    assert mlc.parse_amount("12.5 €") == Decimal("12.5")
    assert mlc.parse_amount("") is None
    with pytest.raises(ValueError):
        mlc.parse_amount("1.234,56")
    assert mlc.categories("Vorstand, Mitglied,  vorstand ,") == ["Vorstand", "Mitglied"]


def test_parse_keeps_text_and_reports_rows() -> None:
    data = (
        "\ufeffName;PLZ;Mitgliedsnummer;Extra\r\nMuster;01234;A1;x\r\n\r\nOhne;;;\r\nKaputt;1\r\n;09999;A3;\r\n"
    ).encode()
    r = mlc.parse(data, Encoding.UTF8)
    assert r.had_bom and r.line_ending == "\r\n"
    assert [row.values["PLZ"] for row in r.rows] == ["01234", "", "09999"]
    assert "Extra" not in r.rows[0].values
    messages = {(i.line, i.column, i.severity) for i in r.issues}
    assert (1, "Extra", "warning") in messages  # unbekannte Spalte
    assert (5, None, "error") in messages  # falsche Feldanzahl
    assert (6, "Name", "error") in messages  # Pflichtfeld
    with pytest.raises(WisoFormatError):
        mlc.parse(b"Nummer;Nachname\r\n1;x\r\n", Encoding.UTF8)


def test_mask_values_never_keeps_plain_iban() -> None:
    masked = mlc.mask_values({"IBAN": "DE89 3704 0044 0532 0130 00", "Name": "Muster"})
    assert masked == {"IBAN": "DE89 … 3000", "Name": "Muster"}
    assert mlc.mask_values({"IBAN": "DE12"})["IBAN"] == "…"
