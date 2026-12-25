"""Periodenabschluss (Phase 0.5.1, P-7, V-K-04).

Ein abgeschlossener Zeitraum sperrt neue Kassenbuchungen, die Übernahme importierter oder abgerufener Umsätze,
Umbuchungen sowie Zuordnung, Festschreiben und Korrektur von Buchungen mit Buchungsdatum darin. Abschließen setzt
voraus, dass jeder nicht neutrale Umsatz des Zeitraums festgeschrieben ist und die Stände je Konto bestätigt werden.
Wiederöffnen braucht ein eigenes Recht und eine Begründung; festgeschriebene Buchungen bleiben festgeschrieben.

Das Geschäftsjahr folgt dem Beginnmonat aus sys → Organisation. Es trägt die Jahreszahl seines Beginns
(Beginn Juli: 01.07.2026–30.06.2027 = Geschäftsjahr 2026).
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today, utcnow
from app.models import AccountTransaction, Booking, FinanceAccount, PeriodLock
from app.services import audit, organization
from app.services.audit import Actor


def fiscal_year_start_month(db: Session) -> int:
    return organization.get_organization(db).fiscal_year_start_month


def fiscal_year_of(day: date, start_month: int) -> int:
    """Jahreszahl des Geschäftsjahres, in das ``day`` fällt (Jahr seines Beginns)."""
    return day.year if day.month >= start_month else day.year - 1


def fiscal_year_range(year: int, start_month: int) -> tuple[date, date]:
    start = date(year, start_month, 1)
    end_year, end_month = (year + 1, start_month) if start_month > 1 else (year + 1, 1)
    end = date.fromordinal(date(end_year, end_month, 1).toordinal() - 1)
    return start, end


def active_locks(db: Session) -> list[PeriodLock]:
    return list(
        db.scalars(select(PeriodLock).where(PeriodLock.reopened_at.is_(None)).order_by(PeriodLock.date_from.desc()))
    )


def lock_on(db: Session, day: date) -> PeriodLock | None:
    return db.scalar(
        select(PeriodLock).where(
            PeriodLock.reopened_at.is_(None), PeriodLock.date_from <= day, PeriodLock.date_to >= day
        )
    )


def ensure_open(db: Session, day: date, field: str = "booking_date") -> None:
    """Fehler, wenn ``day`` in einem abgeschlossenen Zeitraum liegt."""
    lock = lock_on(db, day)
    if lock is not None:
        raise bad_request(
            f"Der Zeitraum {lock.date_from:%d.%m.%Y} bis {lock.date_to:%d.%m.%Y} ist abgeschlossen. "
            "Änderungen sind erst nach dem Wiederöffnen möglich.",
            {field: "Zeitraum abgeschlossen"},
            code="period_locked",
        )


def locked_days(db: Session, days: list[date]) -> list[date]:
    """Die Tage aus ``days``, die in einem abgeschlossenen Zeitraum liegen."""
    if not days:
        return []
    locks = active_locks(db)
    return sorted({d for d in days if any(lk.date_from <= d <= lk.date_to for lk in locks)})


# ------------------------------------------------------------------------------------------------ Prüfung


def _neutral_ids(db: Session, tx_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    from app.services import accounting  # spät: accounting nutzt dieses Modul

    return accounting.neutral_ids(db, tx_ids)


def open_items(db: Session, date_from: date, date_to: date) -> list[tuple[AccountTransaction, Booking | None]]:
    """Nicht neutrale Umsätze des Zeitraums ohne festgeschriebene Buchung."""
    rows = db.execute(
        select(AccountTransaction, Booking)
        .outerjoin(Booking, and_(Booking.transaction_id == AccountTransaction.id, Booking.superseded_at.is_(None)))
        .where(
            AccountTransaction.booking_date.between(date_from, date_to),
            or_(Booking.id.is_(None), Booking.finalized_at.is_(None)),
        )
        .order_by(AccountTransaction.booking_date, AccountTransaction.created_at)
    ).all()
    neutral = _neutral_ids(db, [tx.id for tx, _ in rows])
    return [(tx, b) for tx, b in rows if tx.id not in neutral]


def balances_at(db: Session, day: date) -> list[dict]:
    """Stand je Konto (Anfangssaldo + Buchungen bis einschließlich ``day``) für alle Konten, die dann bestanden."""
    sums = dict(
        db.execute(
            select(AccountTransaction.account_id, func.sum(AccountTransaction.amount))
            .where(AccountTransaction.booking_date <= day)
            .group_by(AccountTransaction.account_id)
        ).all()
    )
    out = []
    for acc in db.scalars(
        select(FinanceAccount).where(FinanceAccount.opening_date <= day).order_by(FinanceAccount.name)
    ):
        balance = acc.opening_balance + (sums.get(acc.id) or Decimal("0"))
        out.append(
            {
                "account_id": str(acc.id),
                "name": acc.name,
                "kind": acc.kind,
                "short_code": acc.short_code,
                "balance": f"{balance:.2f}",
            }
        )
    return out


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date_from: date
    date_to: date

    @model_validator(mode="after")
    def _order(self) -> CheckIn:
        if self.date_from > self.date_to:
            raise ValueError("Das Ende darf nicht vor dem Beginn liegen.")
        return self


class CloseIn(CheckIn):
    note: str | None = Field(default=None, max_length=500)
    #: Bestätigung, dass die Stände je Konto abgestimmt sind (z. B. mit dem Kontoauszug bzw. der Kassenzählung)
    balances_confirmed: bool


def _overlap(db: Session, date_from: date, date_to: date) -> PeriodLock | None:
    return db.scalar(
        select(PeriodLock).where(
            PeriodLock.reopened_at.is_(None), PeriodLock.date_from <= date_to, PeriodLock.date_to >= date_from
        )
    )


def is_fiscal_year(db: Session, date_from: date, date_to: date) -> bool:
    start_month = fiscal_year_start_month(db)
    return fiscal_year_range(fiscal_year_of(date_from, start_month), start_month) == (date_from, date_to)


def close(db: Session, body: CloseIn, actor: Actor) -> PeriodLock:
    # Abschlüsse nacheinander: gleichzeitige Abschlüsse überlappender Zeiträume ausschließen
    db.execute(select(func.pg_advisory_xact_lock(0x5E210D)))
    if body.date_to >= berlin_today():
        raise bad_request("Abschließen lassen sich nur vergangene Zeiträume.", {"date_to": "Spätestens gestern"})
    other = _overlap(db, body.date_from, body.date_to)
    if other is not None:
        raise bad_request(
            f"Der Zeitraum überschneidet sich mit dem abgeschlossenen Zeitraum {other.date_from:%d.%m.%Y} bis "
            f"{other.date_to:%d.%m.%Y}.",
            {"date_from": "Überschneidung"},
        )
    missing = open_items(db, body.date_from, body.date_to)
    if missing:
        raise bad_request(
            f"{len(missing)} Umsätze im Zeitraum sind noch nicht festgeschrieben. Bitte zuerst zuordnen und "
            "festschreiben.",
            code="period_open_items",
        )
    if not body.balances_confirmed:
        raise bad_request(
            "Bitte bestätigen Sie die Stände je Konto.", {"balances_confirmed": "Bestätigung erforderlich"}
        )
    lock = PeriodLock(
        date_from=body.date_from,
        date_to=body.date_to,
        is_fiscal_year=is_fiscal_year(db, body.date_from, body.date_to),
        balances=balances_at(db, body.date_to),
        note=(body.note or "").strip() or None,
        closed_by=actor.user_id,
    )
    db.add(lock)
    db.flush()
    audit.record(
        db,
        "accounting.period.closed",
        actor,
        object_type="period_lock",
        object_id=lock.id,
        details={
            "date_from": lock.date_from.isoformat(),
            "date_to": lock.date_to.isoformat(),
            "fiscal_year": lock.is_fiscal_year,
        },
    )
    return lock


def reopen(db: Session, lock_id: uuid.UUID, version: int, reason: str, actor: Actor) -> PeriodLock:
    lock = db.scalar(select(PeriodLock).where(PeriodLock.id == lock_id).with_for_update())
    if lock is None:
        raise bad_request("Den Abschluss gibt es nicht.")
    if lock.version != version:
        raise conflict()
    if lock.reopened_at is not None:
        raise bad_request("Der Zeitraum ist bereits wieder geöffnet.")
    text = (reason or "").strip()
    if not text:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    lock.reopened_at, lock.reopened_by, lock.reopen_reason = utcnow(), actor.user_id, text[:500]
    db.flush()
    audit.record(
        db,
        "accounting.period.reopened",
        actor,
        object_type="period_lock",
        object_id=lock.id,
        details={"date_from": lock.date_from.isoformat(), "date_to": lock.date_to.isoformat(), "reason": text[:500]},
    )
    return lock
