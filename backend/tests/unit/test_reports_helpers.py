"""Hilfsfunktionen der Auswertungen (Phase 0.5.3): Lücken in Kontoauszügen, CSV-Zellen, Zahlenformat."""

from datetime import date
from decimal import Decimal

from app.services import reports as rp


def d(day: int, month: int = 1) -> date:
    return date(2027, month, day)


def test_gaps_between_statement_periods() -> None:
    assert rp._gaps([], d(1), d(31)) == [(d(1), d(31))]
    assert rp._gaps([(d(1), d(31))], d(1), d(31)) == []
    # überlappende und unsortierte Zeiträume, Lücke dazwischen und am Ende
    ranges = [(d(10), d(20)), (d(1), d(5)), (d(4), d(8))]
    assert rp._gaps(ranges, d(1), d(31)) == [(d(9), d(9)), (d(21), d(31))]
    # Auszug beginnt vor dem Zeitraum und reicht darüber hinaus
    assert rp._gaps([(date(2026, 12, 1), d(28, 2))], d(1), d(31)) == []
    # angrenzende Zeiträume ohne Lücke
    assert rp._gaps([(d(1), d(15)), (d(16), d(31))], d(1), d(31)) == []


def test_csv_cells_keep_numbers_and_guard_text() -> None:
    assert rp._cell("-20,00") == "-20,00"
    assert rp._cell("1234") == "1234"
    assert rp._cell("=SUMME(A1)") == "'=SUMME(A1)"
    assert rp._cell("-Spende") == "'-Spende"
    assert rp._cell(None) == ""
    data = rp.to_csv(["A", "B"], [["-5,00", "+49 fiktiv"]], [["Titel"]]).decode("utf-8")
    assert data.startswith("\ufeff")
    assert data.splitlines() == ['\ufeff"Titel"', '"A";"B"', '"-5,00";"\'+49 fiktiv"']


def test_money_format() -> None:
    assert rp.fmt_money(Decimal("-1234.5")) == "-1234,50"
    assert rp.fmt_money(None) == ""
    assert rp.fmt_date(d(5, 3)) == "05.03.2027"
