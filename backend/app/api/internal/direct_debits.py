"""SEPA-Lastschrift: Kandidaten, Stapel, Datei pain.008.001.08, Gutschrift und Rücklastschrift (Phase 0.4.2).

Rechte: ``finance.read`` (ansehen), ``finance.debits.prepare`` (vorbereiten, Positionen entfernen, verwerfen,
exportieren, Datei herunterladen, Gutschrift zuordnen, Rücklastschrift erfassen), ``finance.debits.approve``
(freigeben; Vier-Augen-Prinzip einschaltbar, F-5). Es gibt keine Verbindung zur Bank: Die Datei lädt der Verein selbst
im Onlinebanking hoch.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import pain008
from app.models import (
    AccountTransaction,
    DirectDebitBatch,
    FinanceAccount,
    Invoice,
    SepaMandate,
    TransactionOffset,
    User,
)
from app.services import direct_debits as svc
from app.services import finance as finance_svc
from app.services import training
from app.services.billing import get_settings
from app.services.organization import get_organization

router = APIRouter(prefix="/finance/direct-debits", tags=["Finanzen"])
_READ, _PREPARE, _APPROVE = "finance.read", "finance.debits.prepare", "finance.debits.approve"
_read = require_object_permission(_READ)
_prepare = require_object_permission(_PREPARE)
_approve = require_object_permission(_APPROVE)
_read_any = require_any_object_permission(_READ, _PREPARE, _APPROVE)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict() from exc


def _user(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


class DebitMeta(BaseModel):
    can_prepare: bool
    can_approve: bool
    four_eyes: bool
    prenotification_days: int
    batch_statuses: dict[str, str]
    item_statuses: dict[str, str]
    return_reasons: dict[str, str]
    suggested_date: date
    creditor_id_missing: bool


@router.get("/meta", response_model=DebitMeta)
def meta(principal: Principal = Depends(_read_any), db: Session = Depends(get_db)) -> DebitMeta:
    settings = get_settings(db)
    tomorrow = berlin_today().toordinal() + 1
    return DebitMeta(
        can_prepare=principal.holds(_PREPARE),
        can_approve=principal.holds(_APPROVE),
        four_eyes=settings.debit_four_eyes,
        prenotification_days=settings.prenotification_days,
        batch_statuses=svc.BATCH_STATUS_LABELS,
        item_statuses=svc.ITEM_STATUS_LABELS,
        return_reasons=svc.RETURN_REASONS,
        suggested_date=pain008.next_business_day(date.fromordinal(tomorrow)),
        creditor_id_missing=not get_organization(db).creditor_id,
    )


class CandidateOut(BaseModel):
    invoice_id: uuid.UUID
    number: str | None
    contact_id: uuid.UUID
    name: str
    member_number: str | None
    amount: Decimal
    due_date: date | None
    sent_on: date | None
    mandate_reference: str | None
    problem: str | None


@router.get("/candidates", response_model=list[CandidateOut])
def candidates(
    collection_date: date = Query(...), principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> list[CandidateOut]:
    return [
        CandidateOut(
            invoice_id=c.invoice.id,
            number=c.invoice.number,
            contact_id=c.contact.id,
            name=svc._person_name(c.contact),
            member_number=c.contact.number,
            amount=c.amount,
            due_date=c.invoice.due_date,
            sent_on=c.sent_on,
            mandate_reference=c.mandate.reference if c.mandate else None,
            problem=c.problem,
        )  # fmt: skip
        for c in svc.candidates(db, collection_date)
    ]


class BatchBrief(BaseModel):
    id: uuid.UUID
    collection_date: date
    status: str
    account_name: str
    count: int
    total: Decimal
    note: str | None
    created_at: datetime
    created_by: str | None
    exported_at: datetime | None
    version: int


class ItemOut(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str | None
    contact_id: uuid.UUID
    debtor_name: str
    iban_masked: str
    mandate_reference: str
    amount: Decimal
    end_to_end_id: str
    remittance: str
    status: str
    return_reason_code: str | None
    return_note: str | None


class BatchDetail(BatchBrief):
    creditor_account_id: uuid.UUID
    message_id: str | None
    file_name: str | None
    file_sha256: str | None
    approved_at: datetime | None
    approved_by: str | None
    exported_by: str | None
    booked_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    settlement_transaction_id: uuid.UUID | None
    approval_blocked: bool
    items: list[ItemOut]


def _brief(db: Session, b: DirectDebitBatch) -> BatchBrief:
    acc = db.get(FinanceAccount, b.creditor_account_id)
    count, total = svc.totals(svc.items_of(db, b.id))
    return BatchBrief(
        id=b.id, collection_date=b.collection_date, status=b.status, account_name=acc.name if acc else "",
        count=count, total=total, note=b.note, created_at=b.created_at, created_by=_user(db, b.created_by),
        exported_at=b.exported_at, version=b.version,
    )  # fmt: skip


def _detail(db: Session, b: DirectDebitBatch, principal: Principal) -> BatchDetail:
    items = []
    for i in svc.items_of(db, b.id):
        inv = db.get(Invoice, i.invoice_id)
        m = db.get(SepaMandate, i.mandate_id)
        assert inv is not None and m is not None
        items.append(
            ItemOut(
                id=i.id,
                invoice_id=i.invoice_id,
                invoice_number=inv.number,
                contact_id=inv.recipient_contact_id,
                debtor_name=i.debtor_name,
                iban_masked=i.iban_masked,
                mandate_reference=m.reference,
                amount=i.amount,
                end_to_end_id=i.end_to_end_id,
                remittance=i.remittance,
                status=i.status,
                return_reason_code=i.return_reason_code,
                return_note=i.return_note,
            )  # fmt: skip
        )
    return BatchDetail(
        **_brief(db, b).model_dump(),
        creditor_account_id=b.creditor_account_id, message_id=b.message_id, file_name=b.file_name,
        file_sha256=b.file_sha256, approved_at=b.approved_at, approved_by=_user(db, b.approved_by),
        exported_by=_user(db, b.exported_by), booked_at=b.booked_at, cancelled_at=b.cancelled_at,
        cancel_reason=b.cancel_reason, settlement_transaction_id=b.settlement_transaction_id,
        approval_blocked=svc.approval_blocked(db, b, principal.actor.user_id), items=items,
    )  # fmt: skip


@router.get("/batches", response_model=list[BatchBrief])
def batches(
    status: str | None = Query(default=None),
    principal: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> list[BatchBrief]:
    q = select(DirectDebitBatch).order_by(DirectDebitBatch.collection_date.desc(), DirectDebitBatch.created_at.desc())
    if status:
        q = q.where(DirectDebitBatch.status == status)
    return [_brief(db, b) for b in db.scalars(q.limit(200))]


def _batch(db: Session, principal: Principal, batch_id: uuid.UUID, perm: str) -> DirectDebitBatch:
    return visible_or_404(principal, perm, db.get(DirectDebitBatch, batch_id))


@router.get("/batches/{batch_id}", response_model=BatchDetail)
def batch(batch_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> BatchDetail:
    return _detail(db, _batch(db, principal, batch_id, _READ), principal)


@router.post("/batches", response_model=BatchDetail, status_code=201)
def create_batch(
    body: svc.BatchIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> BatchDetail:
    b = svc.create_batch(db, body, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


class CancelIn(VersionIn):
    reason: str


class BookIn(VersionIn):
    transaction_id: uuid.UUID


@router.post("/batches/{batch_id}/items/{item_id}/remove", response_model=BatchDetail)
def remove_item(
    batch_id: uuid.UUID,
    item_id: uuid.UUID,
    body: VersionIn,
    principal: Principal = Depends(_prepare),
    db: Session = Depends(get_db),
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _PREPARE)
    svc.remove_item(db, b, item_id, body.version, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


@router.post("/batches/{batch_id}/cancel", response_model=BatchDetail)
def cancel_batch(
    batch_id: uuid.UUID, body: CancelIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _PREPARE)
    svc.cancel_batch(db, b, body.version, body.reason, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


@router.post("/batches/{batch_id}/approve", response_model=BatchDetail)
def approve(
    batch_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _APPROVE)
    svc.approve(db, b, body.version, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


@router.post("/batches/{batch_id}/export", response_model=BatchDetail)
def export(
    batch_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _PREPARE)
    svc.export(db, b, body.version, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


@router.get("/batches/{batch_id}/file")
def download_file(
    batch_id: uuid.UUID, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> Response:
    b = _batch(db, principal, batch_id, _PREPARE)
    data = svc.file_of(db, b, principal.actor)
    _commit(db)
    name = b.file_name or "lastschrift.xml"
    if training.active():
        # Übungsinstallation (0.9.4): Datei erkennbar nicht für die Bank bestimmt
        name = f"UEBUNG-NICHT-EINREICHEN-{name}"
    return Response(
        content=data,
        media_type="application/xml",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/batches/{batch_id}/book", response_model=BatchDetail)
def book(
    batch_id: uuid.UUID, body: BookIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _PREPARE)
    svc.book_collective(db, b, body.version, body.transaction_id, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


class MatchOut(BatchDetail):
    matched: int


@router.post("/batches/{batch_id}/match", response_model=MatchOut)
def match(
    batch_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> MatchOut:
    b = _batch(db, principal, batch_id, _PREPARE)
    n = svc.match_single_credits(db, b, body.version, principal.actor)
    _commit(db)
    db.refresh(b)
    return MatchOut(**_detail(db, b, principal).model_dump(), matched=n)


@router.post("/batches/{batch_id}/items/{item_id}/return", response_model=BatchDetail)
def return_item(
    batch_id: uuid.UUID,
    item_id: uuid.UUID,
    body: svc.ReturnIn,
    principal: Principal = Depends(_prepare),
    db: Session = Depends(get_db),
) -> BatchDetail:
    b = _batch(db, principal, batch_id, _PREPARE)
    svc.return_item(db, b, item_id, body, principal.actor)
    _commit(db)
    db.refresh(b)
    return _detail(db, b, principal)


class CreditOut(BaseModel):
    id: uuid.UUID
    booking_date: date
    amount: Decimal
    rest: Decimal
    counterparty_name: str | None
    purpose: str | None


@router.get("/batches/{batch_id}/credits", response_model=list[CreditOut])
def open_credits(
    batch_id: uuid.UUID, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> list[CreditOut]:
    """Mögliche Sammelgutschriften: Zahlungseingänge mit Rest auf dem Konto des Stapels ab dem Einzugstag − 5 Tage."""
    b = _batch(db, principal, batch_id, _PREPARE)
    out = []
    for tx, rest in finance_svc.open_incoming(db, limit=500):
        if tx.account_id == b.creditor_account_id and tx.booking_date.toordinal() >= b.collection_date.toordinal() - 5:
            out.append(CreditOut(id=tx.id, booking_date=tx.booking_date, amount=tx.amount, rest=rest,
                                 counterparty_name=tx.counterparty_name, purpose=tx.purpose))  # fmt: skip
    return out


class ReturnDebitOut(BaseModel):
    id: uuid.UUID
    booking_date: date
    amount: Decimal
    purpose: str | None


@router.get("/batches/{batch_id}/return-debits", response_model=list[ReturnDebitOut])
def return_debits(
    batch_id: uuid.UUID, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> list[ReturnDebitOut]:
    """Belastungen auf dem Konto des Stapels ab dem Einzugstag, die noch nicht als Rücklastschrift verrechnet sind."""
    b = _batch(db, principal, batch_id, _PREPARE)
    used = select(TransactionOffset.debit_transaction_id)
    q = (
        select(AccountTransaction)
        .where(
            AccountTransaction.account_id == b.creditor_account_id,
            AccountTransaction.amount < 0,
            AccountTransaction.reverses_id.is_(None),
            AccountTransaction.booking_date >= b.collection_date,
            AccountTransaction.id.not_in(used),
        )
        .order_by(AccountTransaction.booking_date.desc())
        .limit(200)
    )
    return [
        ReturnDebitOut(id=t.id, booking_date=t.booking_date, amount=t.amount, purpose=t.purpose) for t in db.scalars(q)
    ]
