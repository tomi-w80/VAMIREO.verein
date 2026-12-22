"""Beiträge und Spenden: Intervalle, Abrechnungszeitraum und Betrag am Stichtag (V-B-01, V-B-02).

Reine Funktionen ohne Datenbankzugriff. Festlegung des Vereins (21.12.2026, Entscheidungsvorlage 0.3, B-1/B-2):

* Beiträge und Spenden stehen in einem frei erweiterbaren Pool (z. B. „Normaltarif“, „ermäßigt“, „Spende“) mit
  einem Betrag je Eintrag, der sich ab einem Datum ändern kann (Betragsversionen, AT-02).
* Je Person wird ein Eintrag aus dem Pool zugeordnet, mit einem **zuzüglichen Betrag** und einem **Intervall**.
* Jede Zuordnung hat ein Datum **„Nächste Rechnung“**. Der Abrechnungszeitraum beginnt an diesem Datum.

Abrechnungsgrundlage je Pooleintrag (Festlegung B-4 vom 21.12.2026, je nach Satzung in den Stammdaten wählbar):

* **individuell**: Der Zeitraum dauert ein Intervall ab „Nächste Rechnung“; danach rückt das Datum um ein
  Intervall weiter. Keine Kalenderbindung, keine zeitanteilige Berechnung.
* **Geschäftsjahr**: Die Zeiträume folgen dem Raster des Geschäftsjahres (Beginnmonat aus den
  Organisationsdaten; Raster je nach Intervall Jahr, Halbjahr, Quartal oder Monat). Beginnt ein Zeitraum
  unterjährig, z. B. beim Eintritt, reicht er bis zum Ende des Rasterzeitraums und wird nach der gewählten
  Regel anteilig berechnet (``Proration``). Danach beginnen die Zeiträume am Rasteranfang.
* Beim Austritt gibt es keine Erstattung (B-5); abgerechnete Zeiträume bleiben unverändert.

Beträge sind ``Decimal`` mit zwei Nachkommastellen (V-K-01).
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999.99")


class Interval(StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    HALF_YEARLY = "half_yearly"
    YEARLY = "yearly"
    ONCE = "once"


INTERVAL_LABELS: dict[str, str] = {
    Interval.MONTHLY: "monatlich",
    Interval.QUARTERLY: "vierteljährlich",
    Interval.HALF_YEARLY: "halbjährlich",
    Interval.YEARLY: "jährlich",
    Interval.ONCE: "einmalig",
}
INTERVAL_MONTHS: dict[str, int] = {
    Interval.MONTHLY: 1,
    Interval.QUARTERLY: 3,
    Interval.HALF_YEARLY: 6,
    Interval.YEARLY: 12,
}


class Basis(StrEnum):
    INDIVIDUAL = "individual"
    FISCAL_YEAR = "fiscal_year"


BASIS_LABELS: dict[str, str] = {
    Basis.INDIVIDUAL: "individuell ab „Nächste Rechnung“",
    Basis.FISCAL_YEAR: "nach Geschäftsjahr",
}


class Proration(StrEnum):
    NONE = "none"
    MONTH_STARTED = "month_started"
    MONTH_FOLLOWING = "month_following"
    QUARTER_STARTED = "quarter_started"
    HALF_STARTED = "half_started"
    DAY = "day"


PRORATION_LABELS: dict[str, str] = {
    Proration.NONE: "keine – voller Betrag des Zeitraums",
    Proration.MONTH_STARTED: "monatsweise – der angefangene Monat zählt voll",
    Proration.MONTH_FOLLOWING: "monatsweise – ab dem Folgemonat (Beginn am 1. zählt den Monat)",
    Proration.QUARTER_STARTED: "je angefangenes Quartal",
    Proration.HALF_STARTED: "je angefangenes Halbjahr",
    Proration.DAY: "taggenau",
}


@dataclass(frozen=True)
class Schedule:
    """Abrechnungsgrundlage eines Pooleintrags. ``fiscal_year_start_month`` ``None`` heißt individuell."""

    fiscal_year_start_month: int | None = None
    proration: str = Proration.NONE
    #: Beginnt ein anteiliger Zeitraum in den letzten N Monaten des Geschäftsjahres, entfällt sein Betrag
    free_last_months: int | None = None
    #: Auch der zzgl. Betrag wird anteilig berechnet
    prorate_additional: bool = True


INDIVIDUAL = Schedule()


def add_months(d: date, months: int, anchor_day: int | None = None) -> date:
    """``d`` plus ``months`` Monate. Der Tag ist ``anchor_day`` (sonst der Tag von ``d``), höchstens der letzte
    Tag des Zielmonats: 31.01. + 1 Monat = 28./29.02., mit Ankertag 31 danach wieder 31.03."""
    day = anchor_day or d.day
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def _grid_months(interval: str, schedule: Schedule) -> int | None:
    """Länge des Rasterzeitraums in Monaten bei Abrechnung nach Geschäftsjahr, sonst ``None`` (auch einmalig)."""
    if schedule.fiscal_year_start_month is None:
        return None
    return INTERVAL_MONTHS.get(interval)


def grid_start(d: date, months: int, fiscal_year_start_month: int) -> date:
    """Beginn des Rasterzeitraums (Länge ``months``, Raster ab Geschäftsjahresbeginn), in dem ``d`` liegt."""
    index = _month_index(d) - (d.month - fiscal_year_start_month) % months
    return date(index // 12, index % 12 + 1, 1)


def next_date(
    current: date, interval: str, anchor_day: int | None = None, schedule: Schedule = INDIVIDUAL
) -> date | None:
    """Datum der folgenden Rechnung; ``None`` bei einmaligen Beträgen. Nach Geschäftsjahr: der nächste
    Rasteranfang (der Ankertag gilt dann nicht)."""
    months = INTERVAL_MONTHS.get(interval)
    if months is None:
        return None
    grid = _grid_months(interval, schedule)
    if grid is not None:
        assert schedule.fiscal_year_start_month is not None
        return add_months(grid_start(current, grid, schedule.fiscal_year_start_month), grid)
    return add_months(current, months, anchor_day)


def period_end(start: date, interval: str, anchor_day: int | None = None, schedule: Schedule = INDIVIDUAL) -> date:
    """Letzter Tag des Abrechnungszeitraums, der am ``start`` beginnt (einmalig: der Tag selbst)."""
    following = next_date(start, interval, anchor_day, schedule)
    return start if following is None else following - timedelta(days=1)


@dataclass(frozen=True)
class Share:
    """Anteil eines unterjährig beginnenden Zeitraums: ``numerator`` von ``denominator`` Monaten bzw. Tagen."""

    numerator: int
    denominator: int
    unit: str  # "month" | "day"
    #: Betrag entfällt nach der Regel „letzte N Monate des Geschäftsjahres“
    free_rule: bool = False

    def apply(self, amount: Decimal) -> Decimal:
        """Anteiliger Betrag, kaufmännisch auf Cent gerundet."""
        return (amount * self.numerator / self.denominator).quantize(CENT, rounding=ROUND_HALF_UP)

    @property
    def label(self) -> str:
        if self.free_rule:
            return "beitragsfrei (Beginn in den letzten Monaten des Geschäftsjahres)"
        unit = "Tagen" if self.unit == "day" else "Monaten"
        return f"anteilig {self.numerator} von {self.denominator} {unit}"


def share(start: date, interval: str, schedule: Schedule) -> Share | None:
    """Anteil des Zeitraums ab ``start``; ``None`` heißt voller Betrag (individuell, einmalig, Beginn am
    Rasteranfang oder Regel „keine“)."""
    grid = _grid_months(interval, schedule)
    if grid is None:
        return None
    fy = schedule.fiscal_year_start_month
    assert fy is not None
    g = grid_start(start, grid, fy)
    if start == g:
        return None
    if schedule.free_last_months and (start.month - fy) % 12 >= 12 - schedule.free_last_months:
        return Share(0, grid, "month", free_rule=True)
    elapsed = _month_index(start) - _month_index(g)  # volle Monate vor dem Beginnmonat
    rule = schedule.proration
    result: Share
    if rule == Proration.DAY:
        end = add_months(g, grid)
        result = Share((end - start).days, (end - g).days, "day")
    elif rule == Proration.MONTH_STARTED:
        result = Share(grid - elapsed, grid, "month")
    elif rule == Proration.MONTH_FOLLOWING:
        result = Share(grid - elapsed - (0 if start.day == 1 else 1), grid, "month")
    elif rule in (Proration.QUARTER_STARTED, Proration.HALF_STARTED):
        unit = min(3 if rule == Proration.QUARTER_STARTED else 6, grid)
        result = Share(grid - elapsed // unit * unit, grid, "month")
    else:
        return None
    return None if result.numerator == result.denominator else result


@dataclass(frozen=True)
class PeriodAmounts:
    base: Decimal
    additional: Decimal
    total: Decimal
    share: Share | None


def period_amounts(base: Decimal, additional: Decimal, part: Share | None, schedule: Schedule) -> PeriodAmounts:
    """Beträge eines Zeitraums: voll oder anteilig (der zzgl. Betrag nur, wenn so eingestellt)."""
    if part is None:
        return PeriodAmounts(base, additional, (base + additional).quantize(CENT), None)
    b = part.apply(base)
    a = part.apply(additional) if schedule.prorate_additional or part.free_rule else additional
    return PeriodAmounts(b, a, (b + a).quantize(CENT), part)


@dataclass(frozen=True)
class Rate:
    valid_from: date
    amount: Decimal


def rate_at(rates: Iterable[Rate], on: date) -> Decimal | None:
    """Betrag des Pooleintrags am Stichtag: die Version mit dem spätesten ``valid_from`` ≤ Stichtag."""
    best: Rate | None = None
    for r in rates:
        if r.valid_from <= on and (best is None or r.valid_from > best.valid_from):
            best = r
    return best.amount if best else None


def total(base: Decimal | None, additional: Decimal) -> Decimal | None:
    """Betrag der Rechnung: Betrag des Pooleintrags zuzüglich des persönlichen Betrags."""
    if base is None:
        return None
    return (base + additional).quantize(CENT)


def valid_amount(value: Decimal) -> bool:
    return value == value.quantize(CENT) and Decimal(0) <= value <= MAX_AMOUNT


#: Höchstzahl der Zeiträume, die ein Lauf für eine Zuordnung nachholt. Liegt „Nächste Rechnung“ weiter zurück
#: (z. B. nach einem Import), entsteht nichts und der Fall wird zur Prüfung gemeldet (B-15 offen).
MAX_BACKLOG = 12


@dataclass(frozen=True)
class DuePeriods:
    starts: tuple[date, ...]
    #: Es wären mehr als ``MAX_BACKLOG`` Zeiträume fällig; ``starts`` ist dann leer.
    backlog_exceeded: bool = False
    #: fällige Zeiträume, die vor dem Abrechnungsbeginn beginnen: nicht abrechnen (B-15, Altbestand aus WISO)
    before_start: tuple[date, ...] = ()


def due_periods(
    next_invoice: date | None,
    interval: str,
    anchor_day: int | None,
    valid_to: date | None,
    today: date,
    limit: int = MAX_BACKLOG,
    schedule: Schedule = INDIVIDUAL,
    not_before: date | None = None,
) -> DuePeriods:
    """Beginn aller bis ``today`` fälligen Zeiträume ab ``next_invoice``, höchstens bis zum Ende der Zuordnung.

    Zeiträume, die vor ``not_before`` (Abrechnungsbeginn, B-15) beginnen, stehen getrennt in ``before_start`` und
    zählen nicht zur Grenze ``limit``: Sie gehören zum Altbestand und werden nicht abgerechnet."""

    def open_(d: date | None) -> bool:
        return d is not None and d <= today and (valid_to is None or d <= valid_to)

    before: list[date] = []
    current = next_invoice
    while open_(current) and not_before is not None and current is not None and current < not_before:
        before.append(current)
        current = next_date(current, interval, anchor_day, schedule)
    starts: list[date] = []
    while open_(current) and current is not None:
        if len(starts) == limit:
            return DuePeriods((), backlog_exceeded=True, before_start=tuple(before))
        starts.append(current)
        current = next_date(current, interval, anchor_day, schedule)
    return DuePeriods(tuple(starts), before_start=tuple(before))


def last_period_end(
    next_invoice: date | None,
    interval: str,
    anchor_day: int | None,
    valid_to: date | None,
    schedule: Schedule = INDIVIDUAL,
) -> date | None:
    """Letzter Tag, bis zu dem eine Zuordnung ab ``next_invoice`` noch abrechnet: Ende des letzten Zeitraums, der
    spätestens am ``valid_to`` beginnt (beim Austritt keine Erstattung, B-5). ``None``: nichts mehr abzurechnen;
    ``date.max``: ohne Ende unbegrenzt."""
    if next_invoice is None or (valid_to is not None and next_invoice > valid_to):
        return None
    if valid_to is None:
        return next_invoice if interval not in INTERVAL_MONTHS else date.max
    last = next_invoice
    current: date | None = next_invoice
    while current is not None and current <= valid_to:
        last = current
        current = next_date(current, interval, anchor_day, schedule)
    return period_end(last, interval, anchor_day, schedule)


def following(
    start: date, interval: str, anchor_day: int | None, valid_to: date | None, schedule: Schedule = INDIVIDUAL
) -> date | None:
    """„Nächste Rechnung“ nach dem Zeitraum ab ``start``; ``None``, wenn danach nichts mehr abzurechnen ist."""
    nxt = next_date(start, interval, anchor_day, schedule)
    if nxt is None or (valid_to is not None and nxt > valid_to):
        return None
    return nxt
