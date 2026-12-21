"""Zeitfunktionen: intern UTC, fachlich Europe/Berlin."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")


def utcnow() -> datetime:
    return datetime.now(UTC)


def to_berlin(value: datetime) -> datetime:
    return value.astimezone(BERLIN)


def berlin_today():
    return utcnow().astimezone(BERLIN).date()


def is_business_day(day: date, holidays: frozenset[date] | set[date] = frozenset()) -> bool:
    return day.weekday() < 5 and day not in holidays


def add_business_days(start: datetime, days: int, holidays: frozenset[date] | set[date] = frozenset()) -> datetime:
    """Addiert Arbeitstage (Mo–Fr ohne Feiertage) in Europe/Berlin; liefert das Tagesende als UTC-Zeitpunkt."""
    day = start.astimezone(BERLIN).date()
    remaining = days
    while remaining > 0:
        day += timedelta(days=1)
        if is_business_day(day, holidays):
            remaining -= 1
    return datetime.combine(day, time(23, 59, 59), tzinfo=BERLIN).astimezone(UTC)


def business_days_between(start: datetime, end: datetime, holidays: frozenset[date] | set[date] = frozenset()) -> int:
    """Vollständig verstrichene Arbeitstage nach dem Tag von `start` bis einschließlich des Tags von `end`."""
    day = start.astimezone(BERLIN).date()
    last = end.astimezone(BERLIN).date()
    count = 0
    while day < last:
        day += timedelta(days=1)
        if is_business_day(day, holidays):
            count += 1
    return count


def start_of_day_berlin(day: date) -> datetime:
    return datetime.combine(day, time(0, 0), tzinfo=BERLIN).astimezone(UTC)


def end_of_day_berlin(day: date) -> datetime:
    return datetime.combine(day, time(23, 59, 59, 999999), tzinfo=BERLIN).astimezone(UTC)


def format_berlin(value: datetime, with_time: bool = True) -> str:
    local = value.astimezone(BERLIN)
    return local.strftime("%d.%m.%Y %H:%M") if with_time else local.strftime("%d.%m.%Y")
