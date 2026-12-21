"""Beiträge und Spenden: Intervalle, Abrechnungszeitraum und Betrag am Stichtag (V-B-01, V-B-02).

Reine Funktionen ohne Datenbankzugriff. Festlegung des Vereins (21.12.2026, Entscheidungsvorlage 0.3, B-1/B-2):

* Beiträge und Spenden stehen in einem frei erweiterbaren Pool (z. B. „Normaltarif“, „ermäßigt“, „Spende“) mit
  einem Betrag je Eintrag, der sich ab einem Datum ändern kann (Betragsversionen, AT-02).
* Je Person wird ein Eintrag aus dem Pool zugeordnet, mit einem **zuzüglichen Betrag** und einem **Intervall**.
* Jede Zuordnung hat ein Datum **„Nächste Rechnung“**. Der Abrechnungszeitraum beginnt an diesem Datum und
  dauert ein Intervall; danach rückt das Datum um ein Intervall weiter. Es gibt keine Kalenderbindung und
  deshalb keine zeitanteilige Berechnung.

Beträge sind ``Decimal`` mit zwei Nachkommastellen (V-K-01).
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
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


def add_months(d: date, months: int, anchor_day: int | None = None) -> date:
    """``d`` plus ``months`` Monate. Der Tag ist ``anchor_day`` (sonst der Tag von ``d``), höchstens der letzte
    Tag des Zielmonats: 31.01. + 1 Monat = 28./29.02., mit Ankertag 31 danach wieder 31.03."""
    day = anchor_day or d.day
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_date(current: date, interval: str, anchor_day: int | None = None) -> date | None:
    """Datum der folgenden Rechnung; ``None`` bei einmaligen Beträgen."""
    months = INTERVAL_MONTHS.get(interval)
    if months is None:
        return None
    return add_months(current, months, anchor_day)


def period_end(start: date, interval: str, anchor_day: int | None = None) -> date:
    """Letzter Tag des Abrechnungszeitraums, der am ``start`` beginnt (einmalig: der Tag selbst)."""
    following = next_date(start, interval, anchor_day)
    return start if following is None else following - timedelta(days=1)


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


def due_periods(
    next_invoice: date | None,
    interval: str,
    anchor_day: int | None,
    valid_to: date | None,
    today: date,
    limit: int = MAX_BACKLOG,
) -> DuePeriods:
    """Beginn aller bis ``today`` fälligen Zeiträume ab ``next_invoice``, höchstens bis zum Ende der Zuordnung."""
    starts: list[date] = []
    current = next_invoice
    while current is not None and current <= today and (valid_to is None or current <= valid_to):
        if len(starts) == limit:
            return DuePeriods((), backlog_exceeded=True)
        starts.append(current)
        current = next_date(current, interval, anchor_day)
    return DuePeriods(tuple(starts))


def following(start: date, interval: str, anchor_day: int | None, valid_to: date | None) -> date | None:
    """„Nächste Rechnung“ nach dem Zeitraum ab ``start``; ``None``, wenn danach nichts mehr abzurechnen ist."""
    nxt = next_date(start, interval, anchor_day)
    if nxt is None or (valid_to is not None and nxt > valid_to):
        return None
    return nxt
