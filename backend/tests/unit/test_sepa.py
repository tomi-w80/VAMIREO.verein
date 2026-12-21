"""Prüfziffern für Gläubiger-ID und IBAN (ISO 7064 MOD 97-10).

Nur Beispielnummern aus öffentlichen Dokumentationen (Bundesbank-Beispiel-Gläubiger-ID, Beispiel-IBAN),
keine realen Kontodaten (V-X-04).
"""

import pytest

from app.domain import sepa


@pytest.mark.parametrize("value", ["DE98ZZZ09999999999", "de98 zzz0 9999 9999 99", "DE98ABC09999999999"])
def test_valid_creditor_ids(value: str) -> None:
    # Die Geschäftsbereichskennung (Stellen 5–7) zählt nicht zur Prüfziffer.
    assert sepa.is_valid_creditor_id(value)


@pytest.mark.parametrize(
    "value", ["DE00ZZZ09999999999", "DE98ZZZ0999999999", "DE98ZZZ0999999999X", "", "ZZZ", "DE98-ZZZ0-9999"]
)
def test_invalid_creditor_ids(value: str) -> None:
    assert not sepa.is_valid_creditor_id(value)


@pytest.mark.parametrize("value", ["DE89370400440532013000", "de89 3704 0044 0532 0130 00", "GB82WEST12345698765432"])
def test_valid_ibans(value: str) -> None:
    assert sepa.is_valid_iban(value)


@pytest.mark.parametrize("value", ["DE89370400440532013001", "DE8937040044053201300", "DE89 3704 0044", "12345"])
def test_invalid_ibans(value: str) -> None:
    assert not sepa.is_valid_iban(value)


def test_format_iban() -> None:
    assert sepa.format_iban("de89370400440532013000") == "DE89 3704 0044 0532 0130 00"
