"""Beitragsberechnung ohne Datenbank: Intervalle, Monatsende, Betrag am Stichtag, Platzhalter (V-B-01–V-B-03)."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain import contributions as dom
from app.domain import placeholders


@pytest.mark.parametrize(
    ("start", "interval", "anchor", "expected"),
    [
        (date(2027, 1, 1), "yearly", None, date(2028, 1, 1)),
        (date(2027, 1, 1), "half_yearly", None, date(2027, 7, 1)),
        (date(2027, 11, 15), "quarterly", None, date(2028, 2, 15)),
        (date(2027, 1, 31), "monthly", 31, date(2027, 2, 28)),
        (date(2027, 2, 28), "monthly", 31, date(2027, 3, 31)),  # Ankertag kehrt nach kurzem Monat zurück
        (date(2028, 1, 31), "monthly", 31, date(2028, 2, 29)),  # Schaltjahr
        (date(2028, 2, 29), "yearly", 29, date(2029, 2, 28)),
    ],
)
def test_next_date(start: date, interval: str, anchor: int | None, expected: date) -> None:
    assert dom.next_date(start, interval, anchor) == expected


def test_once_has_no_follow_up_and_period_is_the_day() -> None:
    assert dom.next_date(date(2027, 5, 1), "once") is None
    assert dom.period_end(date(2027, 5, 1), "once") == date(2027, 5, 1)


def test_period_end_is_day_before_next_invoice() -> None:
    assert dom.period_end(date(2027, 1, 1), "yearly") == date(2027, 12, 31)
    assert dom.period_end(date(2027, 4, 1), "quarterly") == date(2027, 6, 30)
    assert dom.period_end(date(2027, 1, 31), "monthly", 31) == date(2027, 2, 27)


def test_rate_at_uses_version_valid_on_the_day() -> None:
    """Betragsänderung ab einem Datum wirkt nicht rückwirkend (AT-02)."""
    rates = [dom.Rate(date(2020, 1, 1), Decimal("30.00")), dom.Rate(date(2027, 1, 1), Decimal("40.00"))]
    assert dom.rate_at(rates, date(2019, 12, 31)) is None
    assert dom.rate_at(rates, date(2026, 12, 31)) == Decimal("30.00")
    assert dom.rate_at(rates, date(2027, 1, 1)) == Decimal("40.00")


def test_total_adds_personal_amount_without_float() -> None:
    """Grundbetrag zuzüglich persönlichem Betrag (Verein C: 18 € + individuell)."""
    assert dom.total(Decimal("18.00"), Decimal("7.50")) == Decimal("25.50")
    assert dom.total(Decimal("0.10"), Decimal("0.20")) == Decimal("0.30")
    assert dom.total(None, Decimal("5.00")) is None


@pytest.mark.parametrize(
    ("value", "ok"),
    [("0", True), ("40.00", True), ("999999.99", True), ("-0.01", False), ("1000000.00", False), ("1.005", False)],
)
def test_valid_amount(value: str, ok: bool) -> None:
    assert dom.valid_amount(Decimal(value)) is ok


def test_placeholders_check_and_render() -> None:
    assert placeholders.check("Beitrag {tarif} für {zeitraum_von} bis {zeitraum_bis}") == []
    problems = placeholders.check("Hallo {name.__class__} {unbekannt}")
    assert [p.severity for p in problems] == ["error", "error"]
    assert placeholders.check("Offene {Klammer")[0].severity == "error"
    assert placeholders.check("Konto {vereins_iban}")[0].severity == "warning"
    assert (
        placeholders.render("{name}: {betrag}", {"name": "Erika Probe", "betrag": "40,00 €"}) == "Erika Probe: 40,00 €"
    )


def test_render_does_not_evaluate_values() -> None:
    """Werte werden nicht erneut ausgewertet: ein Wert mit Klammern bleibt Text."""
    assert placeholders.render("{name}", {"name": "{betrag}"}) == "{betrag}"


# ------------------------------------------------------------------------------------------ 0.3.1: fällige Zeiträume


def test_due_periods_until_today_and_end():
    from app.domain.contributions import due_periods, following

    assert due_periods(date(2026, 1, 31), "monthly", 31, None, date(2026, 3, 31)).starts == (
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
    )
    assert due_periods(date(2026, 1, 1), "yearly", 1, date(2026, 6, 30), date(2028, 1, 1)).starts == (date(2026, 1, 1),)
    assert due_periods(date(2027, 1, 1), "yearly", 1, None, date(2026, 12, 31)).starts == ()
    assert due_periods(None, "yearly", 1, None, date(2026, 12, 31)).starts == ()
    assert due_periods(date(2026, 5, 1), "once", 1, None, date(2030, 1, 1)).starts == (date(2026, 5, 1),)
    assert following(date(2026, 1, 1), "yearly", 1, date(2026, 12, 31)) is None
    assert following(date(2026, 1, 1), "yearly", 1, None) == date(2027, 1, 1)
    assert following(date(2026, 5, 1), "once", 1, None) is None


def test_due_periods_backlog_limit():
    from app.domain.contributions import MAX_BACKLOG, due_periods

    exactly = due_periods(date(2026, 1, 1), "monthly", 1, None, date(2026, 12, 1))
    assert len(exactly.starts) == MAX_BACKLOG and not exactly.backlog_exceeded
    over = due_periods(date(2026, 1, 1), "monthly", 1, None, date(2027, 1, 1))
    assert over.starts == () and over.backlog_exceeded
