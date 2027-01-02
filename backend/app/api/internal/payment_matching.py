"""Zuordnungsvorschläge und Umbuchungen (Phase 0.4.3, V-F-07, F-7, docs/KONZEPT_PHASE_0.4.md §7).

Rechte: ``receivables.manage`` (Vorschläge ansehen und übernehmen), ``finance.read`` (mögliche Umbuchungen ansehen),
``finance.transfers.manage`` (Umbuchungen verknüpfen und lösen), zusätzlich ``finance.cash.write`` für die
Gegenbuchung im Kassenbuch. Die Administration hat keines davon (Regel 5).
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, forbidden
from app.db.session import get_db
from app.domain import payment_matching as pm
from app.models import AccountTransaction, AccountTransfer, Contact, FinanceAccount, Invoice
from app.services import payment_matching as svc
from app.services import transfers as tsvc

router = APIRouter(prefix="/finance", tags=["Finanzen"])
_REC_MANAGE, _READ, _TRANSFERS, _CASH = (
    "receivables.manage",
    "finance.read",
    "finance.transfers.manage",
    "finance.cash.write",
)
_rec_manage = require_object_permission(_REC_MANAGE)
_read = require_object_permission(_READ)
_transfers = require_object_permission(_TRANSFERS)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_account_transfers" in str(exc.orig):
            raise bad_request("Die Buchung ist bereits als Umbuchung verknüpft.") from None
        raise conflict() from None


def _label(c: Contact | None) -> str:
    if c is None:
        return ""
    name = " ".join(x for x in (c.first_name, c.last_name) if x)
    return f"{name} ({c.number})" if c.number else name


# ------------------------------------------------------------------------------------------------ Vorschläge


class SuggestedAllocation(BaseModel):
    invoice_id: uuid.UUID
    number: str | None
    contact_id: uuid.UUID
    contact_name: str
    recipient_name: str
    due_date: date | None
    open_amount: Decimal
    amount: Decimal


class SuggestionOut(BaseModel):
    key: str
    allocations: list[SuggestedAllocation]
    total: Decimal
    confidence: str
    confidence_label: str
    ambiguous: bool
    reasons: list[str]


class PaymentSuggestionsOut(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    booking_date: date
    amount: Decimal
    unallocated: Decimal
    counterparty_name: str | None
    counterparty_iban_masked: str | None
    purpose: str | None
    suggestions: list[SuggestionOut]


def _mask(iban: str | None) -> str | None:
    """Fremde IBAN nur gekürzt anzeigen (Datensparsamkeit, V-X-04)."""
    if not iban:
        return None
    return f"{iban[:4]} … {iban[-4:]}" if len(iban) > 8 else iban


def _suggestion_out(ctx: svc.Context, s: pm.Suggestion) -> SuggestionOut:
    allocs = []
    for inv_id, amount in s.allocations:
        inv: Invoice = ctx.invoices[inv_id]
        allocs.append(
            SuggestedAllocation(
                invoice_id=inv.id,
                number=inv.number,
                contact_id=inv.contact_id,
                contact_name=_label(ctx.contacts.get(inv.contact_id) if inv.contact_id else None),
                recipient_name=_label(ctx.contacts.get(inv.recipient_contact_id) if inv.recipient_contact_id else None),
                due_date=inv.due_date,
                open_amount=ctx.open_amounts[inv.id],
                amount=amount,
            )
        )
    return SuggestionOut(
        key=s.key,
        allocations=allocs,
        total=sum((a for _, a in s.allocations), Decimal("0.00")),
        confidence=s.confidence,
        confidence_label=pm.CONFIDENCE_LABELS[s.confidence],
        ambiguous=s.ambiguous,
        reasons=[pm.SIGNAL_LABELS[x] for x in s.signals],
    )


def _payments_out(db: Session, ctx: svc.Context, results: list[svc.Result]) -> list[PaymentSuggestionsOut]:
    names = {a.id: a.name for a in db.scalars(select(FinanceAccount))}
    return [
        PaymentSuggestionsOut(
            transaction_id=r.tx.id,
            account_id=r.tx.account_id,
            account_name=names.get(r.tx.account_id, ""),
            booking_date=r.tx.booking_date,
            amount=r.tx.amount,
            unallocated=r.rest,
            counterparty_name=r.tx.counterparty_name,
            counterparty_iban_masked=_mask(r.tx.counterparty_iban),
            purpose=r.tx.purpose,
            suggestions=[_suggestion_out(ctx, s) for s in r.suggestions],
        )
        for r in results
    ]


_ORDER = {"sure": 0, "likely": 1, "possible": 2}


@router.get("/suggestions", response_model=list[PaymentSuggestionsOut])
def list_suggestions(
    only: str = Query(default="with", pattern="^(with|without|all|sure)$"),
    principal: Principal = Depends(_rec_manage),
    db: Session = Depends(get_db),
) -> list[PaymentSuggestionsOut]:
    """Offene Zahlungseingänge mit Vorschlägen (with), ohne Vorschlag (without), alle oder nur sichere (sure)."""
    ctx = svc.compute(db)
    results = ctx.results
    if only == "with":
        results = [r for r in results if r.suggestions]
    elif only == "without":
        results = [r for r in results if not r.suggestions]
    elif only == "sure":
        results = [r for r in results if r.suggestions and r.suggestions[0].confidence == "sure"]
    results.sort(
        key=lambda r: (
            _ORDER[r.suggestions[0].confidence] if r.suggestions else 3,
            -r.tx.booking_date.toordinal(),
        )
    )
    return _payments_out(db, ctx, results)


@router.get("/suggestions/invoice/{invoice_id}", response_model=list[PaymentSuggestionsOut])
def suggestions_for_invoice(
    invoice_id: uuid.UUID, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> list[PaymentSuggestionsOut]:
    """Zahlungseingänge, die für eine Rechnung vorgeschlagen werden (Dialog „Zahlung zuordnen“)."""
    visible_or_404(principal, _REC_MANAGE, db.get(Invoice, invoice_id))
    ctx = svc.compute(db)
    results = []
    for r in ctx.results:
        hits = [s for s in r.suggestions if any(i == invoice_id for i, _ in s.allocations)]
        if hits:
            results.append(svc.Result(r.tx, r.rest, hits))
    return _payments_out(db, ctx, results)


class AcceptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keys: list[str] = Field(min_length=1, max_length=200)


class AcceptOut(BaseModel):
    allocations: int


@router.post("/suggestions/accept", response_model=AcceptOut)
def accept_suggestions(
    body: AcceptIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> AcceptOut:
    count = svc.accept(db, body.keys, principal.actor)
    _commit(db)
    return AcceptOut(allocations=count)


# ------------------------------------------------------------------------------------------------ Umbuchungen


class TxBrief(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    booking_date: date
    amount: Decimal
    counterparty_name: str | None
    purpose: str | None


class TransferSuggestionOut(BaseModel):
    out_tx: TxBrief
    in_tx: TxBrief
    confidence: str
    confidence_label: str
    reason: str


def _brief(tx: AccountTransaction, names: dict[uuid.UUID, str]) -> TxBrief:
    return TxBrief(
        id=tx.id,
        account_id=tx.account_id,
        account_name=names.get(tx.account_id, ""),
        booking_date=tx.booking_date,
        amount=tx.amount,
        counterparty_name=tx.counterparty_name,
        purpose=tx.purpose,
    )


def _names(db: Session) -> dict[uuid.UUID, str]:
    return {a.id: a.name for a in db.scalars(select(FinanceAccount))}


@router.get("/transfer-suggestions", response_model=list[TransferSuggestionOut])
def transfer_suggestions(
    principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[TransferSuggestionOut]:
    names = _names(db)
    return [
        TransferSuggestionOut(
            out_tx=_brief(s.out_tx, names),
            in_tx=_brief(s.in_tx, names),
            confidence=s.confidence,
            confidence_label=pm.CONFIDENCE_LABELS[s.confidence],
            reason=s.reason,
        )
        for s in tsvc.suggestions(db)
    ]


@router.get("/transactions/{transaction_id}/transfer-candidates", response_model=list[TxBrief])
def transfer_candidates(
    transaction_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[TxBrief]:
    tx = visible_or_404(principal, _READ, db.get(AccountTransaction, transaction_id))
    names = _names(db)
    return [_brief(t, names) for t in tsvc.candidates(db, tx)]


class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    out_transaction_id: uuid.UUID
    in_transaction_id: uuid.UUID
    note: str | None = Field(default=None, max_length=500)


class TransferOut(BaseModel):
    id: uuid.UUID
    out_transaction_id: uuid.UUID
    in_transaction_id: uuid.UUID
    note: str | None


def _transfer_out(t: AccountTransfer) -> TransferOut:
    return TransferOut(
        id=t.id, out_transaction_id=t.out_transaction_id, in_transaction_id=t.in_transaction_id, note=t.note
    )


@router.post("/transfers", response_model=TransferOut, status_code=201)
def link_transfer(
    body: TransferIn, principal: Principal = Depends(_transfers), db: Session = Depends(get_db)
) -> TransferOut:
    for tx_id in (body.out_transaction_id, body.in_transaction_id):
        visible_or_404(principal, _TRANSFERS, db.get(AccountTransaction, tx_id))
    t = tsvc.link(db, body.out_transaction_id, body.in_transaction_id, body.note, principal.actor)
    _commit(db)
    return _transfer_out(t)


class CashCounterpartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    cash_account_id: uuid.UUID
    note: str | None = Field(default=None, max_length=300)


@router.post("/transfers/cash", response_model=TransferOut, status_code=201)
def cash_counterpart(
    body: CashCounterpartIn, principal: Principal = Depends(_transfers), db: Session = Depends(get_db)
) -> TransferOut:
    """Gegenbuchung im Kassenbuch erzeugen und als Umbuchung verknüpfen (braucht zusätzlich Kassenbuchungen)."""
    if not principal.holds(_CASH):
        raise forbidden("Für die Gegenbuchung im Kassenbuch fehlt das Recht „Kassenbuchungen erfassen“.")
    visible_or_404(principal, _TRANSFERS, db.get(AccountTransaction, body.transaction_id))
    visible_or_404(principal, _CASH, db.get(FinanceAccount, body.cash_account_id))
    t = tsvc.create_cash_counterpart(db, body.transaction_id, body.cash_account_id, body.note, principal.actor)
    _commit(db)
    return _transfer_out(t)


class ReleaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


@router.post("/transfers/{transfer_id}/release", response_model=TransferOut)
def release_transfer(
    transfer_id: uuid.UUID, body: ReleaseIn, principal: Principal = Depends(_transfers), db: Session = Depends(get_db)
) -> TransferOut:
    visible_or_404(principal, _TRANSFERS, db.get(AccountTransfer, transfer_id))
    t = tsvc.release(db, transfer_id, body.reason, principal.actor)
    _commit(db)
    return _transfer_out(t)
