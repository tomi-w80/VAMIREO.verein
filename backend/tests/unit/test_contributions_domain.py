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
    assert placeholders.check("Konto {vereins_iban}") == []
    assert placeholders.check("Mandat {mandatsreferenz}, Gläubiger-ID {glaeubiger_id}, Einzug {einzugsdatum}") == []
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


def test_due_periods_before_billing_start():
    """B-15: Zeiträume, die vor dem Abrechnungsbeginn beginnen, stehen getrennt und zählen nicht zur Grenze."""
    from app.domain.contributions import due_periods

    d = due_periods(date(2020, 1, 1), "monthly", 1, None, date(2027, 2, 1), not_before=date(2027, 1, 1))
    assert len(d.before_start) == 84 and d.before_start[-1] == date(2026, 12, 1)
    assert d.starts == (date(2027, 1, 1), date(2027, 2, 1)) and not d.backlog_exceeded
    # Stichtag mitten im Zeitraum: der begonnene Zeitraum gehört zum Altbestand
    d = due_periods(date(2026, 1, 1), "yearly", 1, None, date(2027, 2, 1), not_before=date(2026, 7, 1))
    assert d.before_start == (date(2026, 1, 1),) and d.starts == (date(2027, 1, 1),)
    # Ende der Zuordnung vor dem Stichtag: alles Altbestand
    d = due_periods(date(2025, 1, 1), "yearly", 1, date(2026, 6, 30), date(2027, 2, 1), not_before=date(2027, 1, 1))
    assert d.before_start == (date(2025, 1, 1), date(2026, 1, 1)) and d.starts == ()
    # ohne Stichtag unverändert
    assert due_periods(date(2026, 1, 1), "yearly", 1, None, date(2027, 2, 1)).before_start == ()


# ------------------------------------------------------------------ Geschäftsjahr und anteilige Berechnung (B-4)


def _fy(proration: str = "month_started", start_month: int = 1, **kw: object) -> dom.Schedule:
    return dom.Schedule(fiscal_year_start_month=start_month, proration=proration, **kw)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("d", "months", "fy", "expected"),
    [
        (date(2027, 3, 15), 12, 1, date(2027, 1, 1)),
        (date(2027, 3, 15), 12, 7, date(2026, 7, 1)),  # Geschäftsjahr 01.07.–30.06.
        (date(2027, 7, 1), 12, 7, date(2027, 7, 1)),
        (date(2027, 5, 31), 3, 1, date(2027, 4, 1)),
        (date(2027, 5, 31), 3, 2, date(2027, 5, 1)),  # Quartale ab Februar
        (date(2027, 1, 10), 6, 10, date(2026, 10, 1)),
        (date(2027, 8, 20), 1, 4, date(2027, 8, 1)),
    ],
)
def test_grid_start(d: date, months: int, fy: int, expected: date) -> None:
    assert dom.grid_start(d, months, fy) == expected


def test_fiscal_year_periods_follow_the_grid() -> None:
    s = _fy(start_month=7)
    assert dom.period_end(date(2027, 3, 15), "yearly", 15, s) == date(2027, 6, 30)
    assert dom.next_date(date(2027, 3, 15), "yearly", 15, s) == date(2027, 7, 1)
    assert dom.next_date(date(2027, 7, 1), "yearly", 15, s) == date(2028, 7, 1)
    assert dom.next_date(date(2027, 3, 15), "quarterly", 15, s) == date(2027, 4, 1)
    # einmalig bleibt einmalig, individuell bleibt beim Ankertag
    assert dom.next_date(date(2027, 3, 15), "once", 15, s) is None
    assert dom.next_date(date(2027, 3, 15), "yearly", 15) == date(2028, 3, 15)


@pytest.mark.parametrize(
    ("proration", "start", "expected"),
    [
        ("month_started", date(2027, 8, 15), (5, 12, "month")),  # August bis Dezember
        ("month_started", date(2027, 12, 31), (1, 12, "month")),
        ("month_following", date(2027, 8, 15), (4, 12, "month")),  # September bis Dezember
        ("month_following", date(2027, 8, 1), (5, 12, "month")),  # Beginn am 1. zählt den Monat
        ("quarter_started", date(2027, 8, 15), (6, 12, "month")),  # 3. und 4. Quartal
        ("quarter_started", date(2027, 2, 1), None),  # 1. Quartal angefangen: voller Betrag
        ("half_started", date(2027, 8, 15), (6, 12, "month")),
        ("half_started", date(2027, 6, 30), None),
        ("day", date(2027, 12, 1), (31, 365, "day")),
        ("day", date(2028, 12, 1), (31, 366, "day")),  # Schaltjahr
        ("none", date(2027, 8, 15), None),
    ],
)
def test_share_rules(proration: str, start: date, expected: tuple[int, int, str] | None) -> None:
    part = dom.share(start, "yearly", _fy(proration))
    assert (None if part is None else (part.numerator, part.denominator, part.unit)) == expected


def test_share_full_at_grid_start_and_for_individual() -> None:
    assert dom.share(date(2027, 1, 1), "yearly", _fy("day")) is None
    assert dom.share(date(2027, 8, 15), "yearly", dom.INDIVIDUAL) is None
    assert dom.share(date(2027, 8, 15), "once", _fy("day")) is None


def test_share_with_other_fiscal_year_and_shorter_interval() -> None:
    # Geschäftsjahr ab 01.07., Eintritt 10.03.: März bis Juni = 4 von 12 Monaten
    assert dom.share(date(2027, 3, 10), "yearly", _fy(start_month=7)) == dom.Share(4, 12, "month")
    # vierteljährlich ab Januar, Eintritt 20.05.: Mai und Juni = 2 von 3 Monaten
    assert dom.share(date(2027, 5, 20), "quarterly", _fy()) == dom.Share(2, 3, "month")
    # je angefangenes Halbjahr bei vierteljährlicher Abrechnung: Einheit höchstens ein Quartal → voll
    assert dom.share(date(2027, 5, 20), "quarterly", _fy("half_started")) is None


def test_free_in_last_months_of_fiscal_year() -> None:
    s = _fy(free_last_months=3)
    assert dom.share(date(2027, 10, 1), "yearly", s) == dom.Share(0, 12, "month", free_rule=True)
    assert dom.share(date(2027, 9, 30), "yearly", s) == dom.Share(4, 12, "month")
    # gilt für anteilige Zeiträume, nicht für den Rasteranfang
    assert dom.share(date(2027, 10, 1), "quarterly", s) is None
    # Geschäftsjahr ab 01.07.: letzte drei Monate sind April bis Juni
    assert dom.share(date(2027, 4, 2), "yearly", _fy(start_month=7, free_last_months=3)).free_rule  # type: ignore[union-attr]


def test_period_amounts_rounding_and_additional() -> None:
    part = dom.Share(5, 12, "month")
    with_add = dom.period_amounts(Decimal("40.00"), Decimal("10.00"), part, _fy())
    assert (with_add.base, with_add.additional, with_add.total) == (Decimal("16.67"), Decimal("4.17"), Decimal("20.84"))
    without = dom.period_amounts(Decimal("40.00"), Decimal("10.00"), part, _fy(prorate_additional=False))
    assert (without.base, without.additional, without.total) == (Decimal("16.67"), Decimal("10.00"), Decimal("26.67"))
    free = dom.period_amounts(
        Decimal("40.00"), Decimal("10.00"), dom.Share(0, 12, "month", free_rule=True), _fy(prorate_additional=False)
    )
    assert free.total == Decimal("0.00")
    full = dom.period_amounts(Decimal("40.00"), Decimal("10.00"), None, _fy())
    assert full.total == Decimal("50.00") and full.share is None
    assert dom.Share(1, 2, "month").apply(Decimal("0.05")) == Decimal("0.03")  # kaufmännisch gerundet


def test_due_periods_in_fiscal_year_mode() -> None:
    due = dom.due_periods(date(2027, 8, 15), "yearly", 15, None, date(2029, 1, 5), schedule=_fy())
    assert due.starts == (date(2027, 8, 15), date(2028, 1, 1), date(2029, 1, 1))
    assert dom.following(date(2027, 8, 15), "yearly", 15, None, _fy()) == date(2028, 1, 1)


def test_last_period_end_bills_started_period_fully() -> None:
    # Ende am 30.06.: der am 01.01. begonnene Jahreszeitraum wird ganz abgerechnet (keine Erstattung, B-5)
    assert dom.last_period_end(date(2027, 1, 1), "yearly", 1, date(2027, 6, 30)) == date(2027, 12, 31)
    assert dom.last_period_end(date(2027, 1, 1), "quarterly", 1, date(2027, 6, 30)) == date(2027, 6, 30)
    assert dom.last_period_end(date(2027, 8, 15), "yearly", 15, date(2028, 3, 1), _fy()) == date(2028, 12, 31)
    assert dom.last_period_end(date(2027, 7, 1), "yearly", 1, date(2027, 6, 30)) is None
    assert dom.last_period_end(None, "yearly", 1, date(2027, 6, 30)) is None
    assert dom.last_period_end(date(2027, 1, 1), "yearly", 1, None) == date.max
    assert dom.last_period_end(date(2027, 1, 1), "once", 1, None) == date(2027, 1, 1)
