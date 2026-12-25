"""Vorbelegung, Festschreiben und Korrektur von Buchungen (Phase 0.5.1, P-4 bis P-6, V-K-04).

- **Vorgaben (P-4):** Je Pooleintrag, zzgl. Betrag eines Pooleintrags und Erlös lässt sich eine Klassifikation
  hinterlegen. Ist ein Zahlungseingang Rechnungen zugeordnet, entstehen daraus Teilpositionen mit Herkunft
  „aus Rechnung“: der zugeordnete Betrag anteilig nach Beitrag und zzgl. Betrag bzw. nach den Rechnungspositionen
  (brutto). Ohne Vorgabe bleibt der Anteil offen; ein Rest (Überzahlung, K-6) ebenso. Die Vorbelegung ändert eine
  Buchung nur, solange keine Person sie gespeichert hat und sie nicht festgeschrieben ist.
- **Festschreiben (P-5, P-6):** Nur vollständig zugeordnete Buchungen; dabei entsteht die Belegnummer
  ``<Geschäftsjahr>-<Kontokürzel>-<laufende Nummer>`` je Konto und Geschäftsjahr ohne Lücken. Mit eingeschaltetem
  Vier-Augen-Prinzip schreibt nicht fest, wer die Teilpositionen zuletzt gespeichert hat.
- **Korrektur (V-K-04):** Eine festgeschriebene Buchung bleibt unverändert und wird als ersetzt markiert; die neue
  Buchung übernimmt die Teilpositionen als Entwurf und wird nach der Änderung erneut festgeschrieben.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import utcnow
from app.models import (
    AccountTransaction,
    Booking,
    BookingSplit,
    ClassCategory,
    ClassDefault,
    ClassPurpose,
    ClassType,
    ContributionType,
    FinanceAccount,
    Invoice,
    PaymentAllocation,
    ReceiptCounter,
    RevenueItem,
    Setting,
)
from app.services import accounting, audit, periods
from app.services.audit import Actor

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


# ------------------------------------------------------------------------------------------- Einstellungen

_SETTINGS_KEY = "accounting"
FOUR_EYES_MESSAGE = (
    "Vier-Augen-Prinzip: Sie haben die Teilpositionen dieser Buchung zuletzt gespeichert. Festschreiben muss eine "
    "andere Person."
)


class AccountingSettings(BaseModel):
    #: Festschreiben nur durch eine andere Person als die, die zuletzt zugeordnet hat (P-6: einschaltbar, zunächst aus)
    four_eyes: bool = False


class AccountingSettingsIn(AccountingSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_settings(db: Session) -> AccountingSettings:
    row = db.get(Setting, _SETTINGS_KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return AccountingSettings.model_validate({k: v for k, v in data.items() if k in AccountingSettings.model_fields})


def settings_version(db: Session) -> int:
    row = db.get(Setting, _SETTINGS_KEY)
    return row.version if row else 0


def save_settings(db: Session, body: AccountingSettingsIn, actor: Actor) -> None:
    row = db.get(Setting, _SETTINGS_KEY)
    if (row.version if row else 0) != body.version:
        raise conflict()
    old = get_settings(db)
    new = AccountingSettings(four_eyes=body.four_eyes)
    if row is None:
        db.add(Setting(key=_SETTINGS_KEY, value=new.model_dump(mode="json"), updated_by=actor.user_id))
    else:
        row.value, row.updated_by = new.model_dump(mode="json"), actor.user_id
    db.flush()
    if old != new:
        audit.record(db, "accounting.settings_changed", actor, details={"four_eyes": new.four_eyes})


# ------------------------------------------------------------------------------------------------ Vorgaben

ObjectType = Literal["pool", "pool_extra", "revenue"]


class DefaultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: uuid.UUID
    type_id: uuid.UUID
    purpose_id: uuid.UUID


@dataclass
class DefaultRow:
    object_type: str
    object_id: uuid.UUID
    name: str
    active: bool
    default: ClassDefault | None


def defaults(db: Session) -> list[DefaultRow]:
    """Pooleinträge (Beitrag und zzgl. Betrag) und Erlöse mit ihrer Vorgabe."""
    have = {(d.object_type, d.object_id): d for d in db.scalars(select(ClassDefault))}
    rows: list[DefaultRow] = []
    for t in db.scalars(select(ContributionType).order_by(ContributionType.name)):
        for kind in ("pool", "pool_extra"):
            rows.append(DefaultRow(kind, t.id, t.name, t.active, have.get((kind, t.id))))
    for r in db.scalars(select(RevenueItem).order_by(RevenueItem.name)):
        rows.append(DefaultRow("revenue", r.id, r.name, r.active, have.get(("revenue", r.id))))
    return rows


def _object_exists(db: Session, object_type: str, object_id: uuid.UUID) -> bool:
    model = RevenueItem if object_type == "revenue" else ContributionType
    return db.get(model, object_id) is not None


def set_default(
    db: Session, object_type: ObjectType, object_id: uuid.UUID, body: DefaultIn | None, actor: Actor
) -> ClassDefault | None:
    if not _object_exists(db, object_type, object_id):
        raise bad_request("Den Pooleintrag bzw. Erlös gibt es nicht.")
    row = db.scalar(
        select(ClassDefault)
        .where(ClassDefault.object_type == object_type, ClassDefault.object_id == object_id)
        .with_for_update()
    )
    if body is None:
        if row is not None:
            db.delete(row)
            db.flush()
            audit.record(
                db,
                "accounting.default.removed",
                actor,
                object_type=f"default_{object_type}",
                object_id=object_id,
            )
        return None
    cat, typ, pur = (
        db.get(ClassCategory, body.category_id),
        db.get(ClassType, body.type_id),
        db.get(ClassPurpose, body.purpose_id),
    )
    if cat is None or typ is None or pur is None or typ.category_id != cat.id or pur.type_id != typ.id:
        raise bad_request("Kategorie, Art und Verwendung passen nicht zusammen.", {"purpose_id": "Ungültig"})
    if not (cat.active and typ.active and pur.active):
        raise bad_request("Bitte nur aktive Werte wählen.", {"purpose_id": "Deaktiviert"})
    if cat.direction == "expense" or typ.direction == "expense":
        raise bad_request("Für Zahlungseingänge nur Werte für Einnahmen wählen.", {"type_id": "Nur Ausgaben"})
    if row is None:
        row = ClassDefault(object_type=object_type, object_id=object_id)
        db.add(row)
    row.category_id, row.type_id, row.purpose_id, row.updated_by = cat.id, typ.id, pur.id, actor.user_id
    db.flush()
    audit.record(
        db,
        "accounting.default.set",
        actor,
        object_type=f"default_{object_type}",
        object_id=object_id,
        details={"type": typ.code, "purpose": pur.code},
    )
    return row


# ----------------------------------------------------------------------------------------------- Vorbelegung


def distribute(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """``total`` anteilig nach ``weights`` auf Cent verteilen (größter Rest), Summe exakt ``total``."""
    whole = sum(weights, ZERO)
    if whole <= 0 or total == 0:
        return [ZERO for _ in weights]
    # Ohne Vorzeichen verteilen: int() rundet negative Anteile zur Null hin, der Rest stimmte sonst nicht
    sign = -1 if total < 0 else 1
    cents = abs(int((total / CENT).to_integral_value()))
    raw = [Decimal(cents) * w / whole for w in weights]
    base = [int(r) for r in raw]
    rest = cents - sum(base)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - base[i], reverse=True)
    for i in order[:rest]:
        base[i] += 1
    return [Decimal(sign * b) * CENT for b in base]


def _gross(net: Decimal, rate: Decimal) -> Decimal:
    return net + (net * rate / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)


def _parts(db: Session, alloc: PaymentAllocation, inv: Invoice) -> list[tuple[ClassDefault, Decimal]]:
    """Anteile einer Zuordnung mit Vorgabe-Klassifikation; Anteile ohne Vorgabe fallen weg (bleiben offen)."""
    have = {(d.object_type, d.object_id): d for d in db.scalars(select(ClassDefault))}
    keyed: list[tuple[ClassDefault | None, Decimal]] = []
    if inv.document_type == "contribution_invoice" and inv.contribution_type_id is not None:
        pool = have.get(("pool", inv.contribution_type_id))
        extra = have.get(("pool_extra", inv.contribution_type_id)) or pool
        amounts = distribute(alloc.amount, [inv.base_amount, inv.additional_amount])
        keyed = [(pool, amounts[0]), (extra, amounts[1])]
    elif inv.document_type == "invoice":
        lines = [ln for ln in inv.lines if ln.net_amount > 0]
        amounts = distribute(alloc.amount, [_gross(ln.net_amount, ln.tax_rate) for ln in lines])
        keyed = [
            (have.get(("revenue", ln.revenue_item_id)) if ln.revenue_item_id else None, a)
            for ln, a in zip(lines, amounts, strict=True)
        ]
    return [(d, a) for d, a in keyed if d is not None and a > 0]


def _prefillable(booking: Booking | None) -> bool:
    """Nur Buchungen, die noch keine Person gespeichert hat und die nicht festgeschrieben sind."""
    return booking is None or (booking.finalized_at is None and booking.updated_by is None)


def prefill(db: Session, tx_id: uuid.UUID, actor: Actor) -> bool:
    """Teilpositionen eines Zahlungseingangs aus seinen Rechnungszuordnungen neu bilden. True = geändert."""
    tx = db.scalar(select(AccountTransaction).where(AccountTransaction.id == tx_id).with_for_update())
    if tx is None or tx.amount <= 0 or accounting.neutral_reason(db, tx) is not None:
        return False
    if periods.lock_on(db, tx.booking_date) is not None:
        return False
    booking = accounting.active_booking(db, tx.id, lock=True)
    if not _prefillable(booking):
        return False
    merged: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID], Decimal] = {}
    order: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]] = []
    rows = db.execute(
        select(PaymentAllocation, Invoice)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.transaction_id == tx.id, PaymentAllocation.released_at.is_(None))
        .order_by(PaymentAllocation.created_at)
    ).all()
    for alloc, inv in rows:
        for d, amount in _parts(db, alloc, inv):
            split = accounting.SplitIn(
                amount=amount, category_id=d.category_id, type_id=d.type_id, purpose_id=d.purpose_id
            )
            if accounting._check_split(db, tx, split, 0, set()):
                continue  # Vorgabe passt nicht (deaktiviert, ungültig am Buchungstag): Anteil bleibt offen
            key = (d.category_id, d.type_id, d.purpose_id, inv.id)
            if key not in merged:
                order.append(key)
            merged[key] = merged.get(key, ZERO) + amount
    old = list(db.scalars(select(BookingSplit).where(BookingSplit.booking_id == booking.id))) if booking else []
    wanted = [(k, merged[k]) for k in order]
    current = [((o.category_id, o.type_id, o.purpose_id, o.invoice_id), o.amount) for o in old]
    if current == wanted:
        return False
    if booking is None:
        if not wanted:
            return False
        booking = Booking(transaction_id=tx.id, created_by=None)
        db.add(booking)
        db.flush()
    for o in old:
        db.delete(o)
    db.flush()
    total = ZERO
    for pos, ((cat, typ, pur, inv_id), amount) in enumerate(wanted, start=1):
        purpose = db.get(ClassPurpose, pur)
        ctype = db.get(ClassType, typ)
        assert purpose is not None and ctype is not None
        db.add(
            BookingSplit(
                booking_id=booking.id,
                position=pos,
                amount=amount,
                category_id=cat,
                type_id=typ,
                purpose_id=pur,
                project_id=purpose.project_id,
                sphere=ctype.default_sphere,
                origin="invoice",
                invoice_id=inv_id,
            )
        )
        total += amount
    booking.status = accounting.status_for(tx.amount, total, len(wanted))
    db.flush()
    audit.record(
        db,
        "accounting.booking.prefilled",
        actor,
        object_type="booking",
        object_id=booking.id,
        details={"transaction_id": str(tx.id), "splits": len(wanted), "allocated": f"{total:.2f}"},
    )
    return True


def prefill_all(db: Session, actor: Actor) -> int:
    """Vorbelegung für alle zugeordneten Zahlungseingänge nachholen bzw. aktualisieren (z. B. nach neuen Vorgaben)."""
    ids = list(
        db.scalars(select(PaymentAllocation.transaction_id).where(PaymentAllocation.released_at.is_(None)).distinct())
    )
    return sum(1 for tx_id in ids if prefill(db, tx_id, actor))


# ---------------------------------------------------------------------------------------------- Festschreiben


def _next_receipt(db: Session, acc: FinanceAccount, year: int) -> str:
    db.execute(
        insert(ReceiptCounter)
        .values(account_id=acc.id, year=year, last_number=0)
        .on_conflict_do_nothing(index_elements=["account_id", "year"])
    )
    counter = db.scalar(
        select(ReceiptCounter).where(ReceiptCounter.account_id == acc.id, ReceiptCounter.year == year).with_for_update()
    )
    assert counter is not None
    counter.last_number += 1
    db.flush()
    return f"{year}-{acc.short_code}-{counter.last_number:04d}"


def finalize_blocker(db: Session, tx: AccountTransaction, booking: Booking | None, actor: Actor) -> str | None:
    """Warum die Buchung nicht festgeschrieben werden kann (None = möglich)."""
    if accounting.neutral_reason(db, tx) is not None:
        return "Neutrale Umsätze werden nicht festgeschrieben."
    if booking is None or booking.status != "complete":
        return "Nur vollständig zugeordnete Buchungen lassen sich festschreiben."
    if booking.finalized_at is not None:
        return f"Bereits festgeschrieben (Beleg {booking.receipt_number})."
    lock = periods.lock_on(db, tx.booking_date)
    if lock is not None:
        return f"Der Zeitraum {lock.date_from:%d.%m.%Y} bis {lock.date_to:%d.%m.%Y} ist abgeschlossen."
    if get_settings(db).four_eyes and booking.updated_by is not None and booking.updated_by == actor.user_id:
        return FOUR_EYES_MESSAGE
    return None


@dataclass
class FinalizeResult:
    finalized: list[Booking]
    skipped: list[tuple[uuid.UUID, str]]


def finalize(db: Session, tx_ids: list[uuid.UUID], actor: Actor) -> FinalizeResult:
    """Festschreiben in Reihenfolge des Buchungsdatums; nicht mögliche Buchungen werden mit Grund übersprungen."""
    txs = list(
        db.scalars(
            select(AccountTransaction)
            .where(AccountTransaction.id.in_(set(tx_ids)))
            .order_by(AccountTransaction.booking_date, AccountTransaction.created_at, AccountTransaction.id)
            .with_for_update()
        )
    )
    found = {tx.id for tx in txs}
    result = FinalizeResult([], [(i, "Den Umsatz gibt es nicht.") for i in dict.fromkeys(tx_ids) if i not in found])
    start_month = periods.fiscal_year_start_month(db)
    for tx in txs:
        booking = accounting.active_booking(db, tx.id, lock=True)
        reason = finalize_blocker(db, tx, booking, actor)
        if reason is not None:
            result.skipped.append((tx.id, reason))
            continue
        assert booking is not None
        acc = db.get(FinanceAccount, tx.account_id)
        assert acc is not None
        booking.receipt_number = _next_receipt(db, acc, periods.fiscal_year_of(tx.booking_date, start_month))
        booking.finalized_at, booking.finalized_by = utcnow(), actor.user_id
        db.flush()
        audit.record(
            db,
            "accounting.booking.finalized",
            actor,
            object_type="booking",
            object_id=booking.id,
            details={"transaction_id": str(tx.id), "receipt_number": booking.receipt_number},
        )
        result.finalized.append(booking)
    return result


class CorrectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
    version: int


def correct(db: Session, tx_id: uuid.UUID, body: CorrectIn, actor: Actor) -> Booking:
    """Festgeschriebene Buchung durch eine neue (Entwurf mit denselben Teilpositionen) ersetzen (V-K-04)."""
    tx = db.scalar(select(AccountTransaction).where(AccountTransaction.id == tx_id).with_for_update())
    if tx is None:
        raise bad_request("Den Umsatz gibt es nicht.")
    old = accounting.active_booking(db, tx.id, lock=True)
    if old is None or old.finalized_at is None:
        raise bad_request("Korrigieren lassen sich nur festgeschriebene Buchungen.")
    if old.version != body.version:
        raise conflict()
    reason = body.reason.strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    periods.ensure_open(db, tx.booking_date)
    splits = accounting.splits_of(db, old.id)
    old.superseded_at, old.superseded_by, old.correction_reason = utcnow(), actor.user_id, reason
    db.flush()
    new = Booking(
        transaction_id=tx.id,
        status=old.status,
        booking_text=old.booking_text,
        replaces_id=old.id,
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    db.add(new)
    db.flush()
    for s in splits:
        db.add(
            BookingSplit(
                booking_id=new.id,
                position=s.position,
                amount=s.amount,
                category_id=s.category_id,
                type_id=s.type_id,
                purpose_id=s.purpose_id,
                project_id=s.project_id,
                sphere=s.sphere,
                comment=s.comment,
                origin=s.origin,
                invoice_id=s.invoice_id,
            )
        )
    db.flush()
    audit.record(
        db,
        "accounting.booking.corrected",
        actor,
        object_type="booking",
        object_id=new.id,
        details={"transaction_id": str(tx.id), "replaces": old.receipt_number, "reason": reason},
    )
    return new


def history(db: Session, tx_id: uuid.UUID) -> list[Booking]:
    """Ersetzte Buchungen eines Umsatzes, neueste zuerst."""
    return list(
        db.scalars(
            select(Booking)
            .where(Booking.transaction_id == tx_id, Booking.superseded_at.is_not(None))
            .order_by(Booking.superseded_at.desc())
        )
    )
