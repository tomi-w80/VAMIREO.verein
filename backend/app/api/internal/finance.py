"""Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md).

Rechte: ``finance.read`` (Konten und Buchungen ansehen), ``finance.accounts.manage`` (Konten pflegen),
``finance.cash.write`` (Kassenbuch), ``receivables.read`` (offene Posten ansehen), ``receivables.manage``
(Zahlungen zuordnen, Ausgleich ohne Umsatz). Die Administration hat keines davon (Regel 5).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, NoReturn

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import dunning as dunning_dom
from app.domain import sepa
from app.models import (
    AccountTransaction,
    Contact,
    DunningItem,
    DunningLetter,
    FinanceAccount,
    Invoice,
    InvoiceDeferral,
)
from app.services import dunning as dunning_svc
from app.services import finance as svc

router = APIRouter(prefix="/finance", tags=["Finanzen"])
_READ, _ACCOUNTS, _CASH = "finance.read", "finance.accounts.manage", "finance.cash.write"
_REC_READ, _REC_MANAGE = "receivables.read", "receivables.manage"
_read = require_object_permission(_READ)
_accounts = require_object_permission(_ACCOUNTS)
_cash = require_object_permission(_CASH)
_IMPORT = "finance.statements.import"
_reverser = require_any_object_permission(_CASH, _IMPORT)
_rec_read = require_any_object_permission(_REC_READ, _REC_MANAGE)
_rec_manage = require_object_permission(_REC_MANAGE)


def _integrity(db: Session, exc: IntegrityError) -> NoReturn:
    """Eindeutigkeitsfehler (beim Flush oder Commit) als verständliche Meldung."""
    db.rollback()
    text = str(exc.orig)
    if "uq_finance_accounts_name" in text:
        raise bad_request("Ein Konto mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"}) from None
    if "uq_finance_accounts_iban" in text:
        raise bad_request("Diese IBAN ist bereits als Vereinskonto erfasst.", {"iban": "Bereits erfasst"}) from None
    if "uq_account_transactions_reverses" in text:
        raise bad_request("Die Buchung ist bereits storniert.") from None
    if "uq_account_transactions_bank_reference" in text:
        raise bad_request("Ein Umsatz mit dieser Bankreferenz ist bereits übernommen.") from None
    raise conflict() from None


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        _integrity(db, exc)


def _label(c: Contact) -> str:
    name = " ".join(x for x in (c.first_name, c.last_name) if x)
    return f"{name} ({c.number})" if c.number else name


# ------------------------------------------------------------------------------------------------ Konten


class AccountOut(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    iban: str | None
    iban_formatted: str | None
    bic: str | None
    bank_name: str | None
    holder: str | None
    currency: str
    opening_balance: Decimal
    opening_date: date
    active: bool
    note: str | None
    short_code: str
    #: Anfangssaldo + erfasste Buchungen; bei Bankkonten bis zum Import nicht der Stand der Bank
    balance: Decimal
    last_booking_date: date | None
    has_transactions: bool
    #: Saldo laut Bank aus dem letzten FinTS-Abruf (0.9.1, FT-4) und Differenz zum Stand am selben Tag
    bank_balance: Decimal | None = None
    bank_balance_date: date | None = None
    bank_balance_fetched_at: datetime | None = None
    bank_balance_difference: Decimal | None = None
    updated_at: datetime
    version: int


class AccountSave(svc.AccountIn):
    version: int


def _account_out(acc: FinanceAccount, balance: tuple[Decimal, date | None], db: Session | None = None) -> AccountOut:
    return AccountOut(
        bank_balance=acc.bank_balance,
        bank_balance_date=acc.bank_balance_date,
        bank_balance_fetched_at=acc.bank_balance_fetched_at,
        bank_balance_difference=svc.bank_balance_difference(db, acc) if db is not None else None,
        id=acc.id,
        kind=acc.kind,
        name=acc.name,
        iban=acc.iban,
        iban_formatted=sepa.format_iban(acc.iban) if acc.iban else None,
        bic=acc.bic,
        bank_name=acc.bank_name,
        holder=acc.holder,
        currency=acc.currency,
        opening_balance=acc.opening_balance,
        opening_date=acc.opening_date,
        active=acc.active,
        note=acc.note,
        short_code=acc.short_code,
        balance=balance[0],
        last_booking_date=balance[1],
        has_transactions=balance[1] is not None,
        updated_at=acc.updated_at,
        version=acc.version,
    )


def _account(db: Session, principal: Principal, perm: str, account_id: uuid.UUID) -> FinanceAccount:
    return visible_or_404(principal, perm, db.get(FinanceAccount, account_id))


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> list[AccountOut]:
    accounts = db.scalars(
        select(FinanceAccount).order_by(FinanceAccount.active.desc(), FinanceAccount.kind, FinanceAccount.name)
    ).all()
    bal = svc.balances(db)
    return [_account_out(a, bal.get(a.id, (a.opening_balance, None)), db) for a in accounts]


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(
    body: svc.AccountIn, principal: Principal = Depends(_accounts), db: Session = Depends(get_db)
) -> AccountOut:
    try:
        acc = svc.create_account(db, body, principal.actor)
    except IntegrityError as exc:
        _integrity(db, exc)
    _commit(db)
    db.refresh(acc)
    return _account_out(acc, svc.balances(db, [acc.id])[acc.id], db)


@router.put("/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: uuid.UUID, body: AccountSave, principal: Principal = Depends(_accounts), db: Session = Depends(get_db)
) -> AccountOut:
    acc = _account(db, principal, _ACCOUNTS, account_id)
    data = svc.AccountIn.model_validate(body.model_dump(exclude={"version"}))
    try:
        svc.update_account(db, acc, body.version, data, principal.actor)
    except IntegrityError as exc:
        _integrity(db, exc)
    _commit(db)
    db.refresh(acc)
    return _account_out(acc, svc.balances(db, [acc.id])[acc.id], db)


# ------------------------------------------------------------------------------------------------ Buchungen


class AllocationBrief(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str | None
    amount: Decimal
    released: bool


class TransferBrief(BaseModel):
    id: uuid.UUID
    counterpart_transaction_id: uuid.UUID
    counterpart_account_id: uuid.UUID
    counterpart_account_name: str
    note: str | None


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    booking_date: date
    value_date: date | None
    amount: Decimal
    counterparty_name: str | None
    purpose: str | None
    source: str
    booking_text: str | None = None
    counterparty_iban: str | None = None
    counterparty_bic: str | None = None
    bank_reference: str | None = None
    end_to_end_id: str | None = None
    mandate_reference: str | None = None
    import_id: uuid.UUID | None = None
    reverses_id: uuid.UUID | None
    reversal_reason: str | None
    reversed: bool
    #: Kontostand nach dieser Buchung (in der Reihenfolge der Liste)
    running_balance: Decimal | None = None
    allocated: Decimal
    unallocated: Decimal
    allocations: list[AllocationBrief] = []
    #: aktive Umbuchung zu einem anderen Vereinskonto (0.4.3)
    transfer: TransferBrief | None = None
    created_at: datetime


class TransactionPage(BaseModel):
    account: AccountOut
    items: list[TransactionOut]
    #: Einnahmen und Ausgaben ohne Umbuchungen zwischen Vereinskonten (V-F-07)
    sum_in: Decimal
    sum_out: Decimal
    transfer_in: Decimal = Decimal("0.00")
    transfer_out: Decimal = Decimal("0.00")


def _transfer_briefs(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, TransferBrief]:
    transfers = svc.transfers_of(db, tx_ids)
    if not transfers:
        return {}
    counter_ids = {t.in_transaction_id if i == t.out_transaction_id else t.out_transaction_id
                   for i, t in transfers.items()}  # fmt: skip
    counters = {t.id: t for t in db.scalars(select(AccountTransaction).where(AccountTransaction.id.in_(counter_ids)))}
    names = {a.id: a.name for a in db.scalars(select(FinanceAccount))}
    out: dict[uuid.UUID, TransferBrief] = {}
    for tx_id, t in transfers.items():
        if tx_id not in tx_ids:
            continue
        other = counters[t.in_transaction_id if tx_id == t.out_transaction_id else t.out_transaction_id]
        out[tx_id] = TransferBrief(
            id=t.id,
            counterpart_transaction_id=other.id,
            counterpart_account_id=other.account_id,
            counterpart_account_name=names.get(other.account_id, ""),
            note=t.note,
        )
    return out


def _tx_out(
    tx: AccountTransaction, allocated: Decimal, reversed_: bool, allocations: list[AllocationBrief] | None = None
) -> TransactionOut:
    unallocated = (tx.amount - allocated) if tx.amount > 0 and tx.reverses_id is None and not reversed_ else Decimal(0)
    return TransactionOut(
        id=tx.id,
        account_id=tx.account_id,
        booking_date=tx.booking_date,
        value_date=tx.value_date,
        amount=tx.amount,
        counterparty_name=tx.counterparty_name,
        purpose=tx.purpose,
        source=tx.source,
        booking_text=tx.booking_text,
        counterparty_iban=tx.counterparty_iban,
        counterparty_bic=tx.counterparty_bic,
        bank_reference=tx.bank_reference,
        end_to_end_id=tx.end_to_end_id,
        mandate_reference=tx.mandate_reference,
        import_id=tx.import_id,
        reverses_id=tx.reverses_id,
        reversal_reason=tx.reversal_reason,
        reversed=reversed_,
        allocated=allocated,
        unallocated=unallocated.quantize(Decimal("0.01")),
        allocations=allocations or [],
        created_at=tx.created_at,
    )


@router.get("/accounts/{account_id}/transactions", response_model=TransactionPage)
def list_transactions(
    account_id: uuid.UUID,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    principal: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> TransactionPage:
    """Buchungen eines Kontos, älteste zuerst, mit laufendem Kontostand (Kassenbuch)."""
    acc = _account(db, principal, _READ, account_id)
    txs = db.scalars(
        select(AccountTransaction)
        .where(AccountTransaction.account_id == acc.id)
        .order_by(AccountTransaction.booking_date, AccountTransaction.created_at)
    ).all()
    ids = [t.id for t in txs]
    allocated = svc.allocated_sums(db, ids)
    reversed_ = svc.reversed_ids(db, ids)
    transfers = _transfer_briefs(db, ids)
    running = acc.opening_balance
    items: list[TransactionOut] = []
    sum_in = sum_out = transfer_in = transfer_out = Decimal("0.00")
    for tx in txs:
        running += tx.amount
        if (date_from and tx.booking_date < date_from) or (date_to and tx.booking_date > date_to):
            continue
        out = _tx_out(tx, allocated.get(tx.id, Decimal("0.00")), tx.id in reversed_)
        out.running_balance = running.quantize(Decimal("0.01"))
        out.transfer = transfers.get(tx.id)
        items.append(out)
        if out.transfer is not None:
            if tx.amount > 0:
                transfer_in += tx.amount
            else:
                transfer_out += tx.amount
        elif tx.amount > 0:
            sum_in += tx.amount
        else:
            sum_out += tx.amount
    balance = svc.balances(db, [acc.id])[acc.id]
    return TransactionPage(
        account=_account_out(acc, balance, db),
        items=items,
        sum_in=sum_in,
        sum_out=sum_out,
        transfer_in=transfer_in,
        transfer_out=transfer_out,
    )


@router.get("/transactions/{transaction_id}", response_model=TransactionOut)
def get_transaction(
    transaction_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> TransactionOut:
    tx = visible_or_404(principal, _READ, db.get(AccountTransaction, transaction_id))
    allocs = [
        AllocationBrief(
            id=a.id, invoice_id=i.id, invoice_number=i.number, amount=a.amount, released=a.released_at is not None
        )
        for a, i in svc.allocations_of_transaction(db, tx.id)
    ]
    out = _tx_out(tx, svc.allocated_sum(db, tx.id), svc.reversal_of(db, tx.id) is not None, allocs)
    out.transfer = _transfer_briefs(db, [tx.id]).get(tx.id)
    return out


@router.post("/accounts/{account_id}/cash-entries", response_model=TransactionOut, status_code=201)
def create_cash_entry(
    account_id: uuid.UUID, body: svc.CashEntryIn, principal: Principal = Depends(_cash), db: Session = Depends(get_db)
) -> TransactionOut:
    acc = _account(db, principal, _CASH, account_id)
    tx = svc.create_cash_entry(db, acc.id, body, principal.actor)
    _commit(db)
    return _tx_out(tx, Decimal("0.00"), False)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


@router.post("/transactions/{transaction_id}/reverse", response_model=TransactionOut, status_code=201)
def reverse_cash_entry(
    transaction_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_reverser), db: Session = Depends(get_db)
) -> TransactionOut:
    """Storno als Gegenbuchung: Kassenbuchungen mit ``finance.cash.write``, importierte Umsätze mit
    ``finance.statements.import``."""
    found = db.get(AccountTransaction, transaction_id)
    tx = visible_or_404(principal, _IMPORT if found is not None and found.source == "import" else _CASH, found)
    try:
        rev = svc.reverse_cash_entry(db, tx.id, body.reason, principal.actor)
    except IntegrityError as exc:
        _integrity(db, exc)
    _commit(db)
    return _tx_out(rev, Decimal("0.00"), False)


class OpenIncomingOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    booking_date: date
    amount: Decimal
    unallocated: Decimal
    counterparty_name: str | None
    purpose: str | None


@router.get("/open-incoming", response_model=list[OpenIncomingOut])
def open_incoming(
    search: str | None = Query(default=None, max_length=100),
    principal: Principal = Depends(_rec_manage),
    db: Session = Depends(get_db),
) -> list[OpenIncomingOut]:
    """Zahlungseingänge mit nicht zugeordnetem Rest, zur Auswahl beim Zuordnen."""
    names = {a.id: a.name for a in db.scalars(select(FinanceAccount))}
    return [
        OpenIncomingOut(
            id=tx.id,
            account_id=tx.account_id,
            account_name=names.get(tx.account_id, ""),
            booking_date=tx.booking_date,
            amount=tx.amount,
            unallocated=rest,
            counterparty_name=tx.counterparty_name,
            purpose=tx.purpose,
        )
        for tx, rest in svc.open_incoming(db, search)
    ]


# ------------------------------------------------------------------------------------------------ offene Posten


class ReceivableOut(BaseModel):
    invoice_id: uuid.UUID
    document_type: str
    number: str | None
    issue_date: date | None
    due_date: date | None
    contact_id: uuid.UUID
    contact_name: str
    recipient_contact_id: uuid.UUID
    recipient_name: str
    total: Decimal
    paid: Decimal
    settled: Decimal
    open_amount: Decimal
    payment_status: str
    overdue: bool
    days_overdue: int
    aging: str
    #: Mahnwesen (0.7.1): wirksame Stundung und erreichte Mahnstufe
    deferred_until: date | None = None
    dunning_level: int = 0
    dunning_label: str | None = None


class AgingOut(BaseModel):
    key: str
    label: str
    amount: Decimal


class ReceivablePage(BaseModel):
    items: list[ReceivableOut]
    total_count: int
    open_sum: Decimal
    aging: list[AgingOut]
    page: int
    page_size: int


def _receivable_out(
    inv: Invoice,
    member: Contact,
    recipient: Contact,
    sums: svc.Receivable,
    today: date,
    deferral: InvoiceDeferral | None = None,
    level: int = 0,
) -> ReceivableOut:
    status, open_amount, overdue = svc.payment_status(inv, sums, today)
    days = (today - inv.due_date).days if overdue and inv.due_date else 0
    return ReceivableOut(
        invoice_id=inv.id,
        document_type=inv.document_type,
        number=inv.number,
        issue_date=inv.issue_date,
        due_date=inv.due_date,
        contact_id=member.id,
        contact_name=_label(member),
        recipient_contact_id=recipient.id,
        recipient_name=_label(recipient),
        total=inv.total,
        paid=sums.paid,
        settled=sums.settled,
        open_amount=open_amount,
        payment_status=status,
        overdue=overdue,
        days_overdue=days,
        aging=svc.aging_bucket(inv.due_date, today) if open_amount > 0 else "",
        deferred_until=deferral.until if deferral is not None and deferral.until >= today else None,
        dunning_level=level,
        dunning_label=dunning_dom.LEVEL_LABELS.get(level),
    )


@router.get("/receivables", response_model=ReceivablePage)
def list_receivables(
    state: Literal["open", "overdue", "partial", "paid", "all"] = Query(default="open"),
    search: str | None = Query(default=None, max_length=100),
    contact_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(_rec_read),
    db: Session = Depends(get_db),
) -> ReceivablePage:
    rows, count, open_sum, aging = svc.list_receivables(
        db, state=state, search=search, contact_id=contact_id, page=page, page_size=page_size
    )
    ids = [inv.id for inv, _m, _r in rows]
    sums = svc.receivable_sums(db, ids)
    deferrals, levels = dunning_svc.active_deferrals(db, ids), dunning_svc.levels_of(db, ids)
    today = berlin_today()
    return ReceivablePage(
        items=[
            _receivable_out(
                inv, m, r, sums[inv.id], today, deferrals.get(inv.id), levels[inv.id].level if inv.id in levels else 0
            )
            for inv, m, r in rows
        ],
        total_count=count,
        open_sum=open_sum,
        aging=[AgingOut(key=k, label=label, amount=aging[k]) for k, label, _lo, _hi in svc.AGING_BUCKETS],
        page=page,
        page_size=page_size,
    )


class AllocationOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    account_name: str
    booking_date: date
    counterparty_name: str | None
    purpose: str | None
    amount: Decimal
    note: str | None
    created_at: datetime
    released_at: datetime | None
    release_reason: str | None


class SettlementOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    amount: Decimal
    settled_on: date
    reason: str
    created_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None


class DeferralOut(BaseModel):
    id: uuid.UUID
    until: date
    reason: str
    created_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None


class DunningRef(BaseModel):
    letter_id: uuid.UUID
    number: str | None
    status: str
    level_label: str
    letter_date: date | None
    deadline: date | None


class ReceivableDetail(ReceivableOut):
    allocations: list[AllocationOut]
    settlements: list[SettlementOut]
    deferrals: list[DeferralOut] = []
    dunning_letters: list[DunningRef] = []


def _receivable_invoice(db: Session, principal: Principal, perm: str, invoice_id: uuid.UUID) -> Invoice:
    inv = visible_or_404(principal, perm, db.get(Invoice, invoice_id))
    if inv.status not in (svc.RECEIVABLE_STATUS, "cancelled") or inv.number is None:
        raise bad_request("Nur festgeschriebene Rechnungen sind offene Posten.")
    return inv


def _detail(db: Session, inv: Invoice) -> ReceivableDetail:
    member = db.get(Contact, inv.contact_id)
    recipient = db.get(Contact, inv.recipient_contact_id)
    assert member is not None and recipient is not None
    sums = svc.receivable_sums(db, [inv.id])[inv.id]
    level = dunning_svc.levels_of(db, [inv.id]).get(inv.id)
    base = _receivable_out(
        inv,
        member,
        recipient,
        sums,
        berlin_today(),
        dunning_svc.active_deferrals(db, [inv.id]).get(inv.id),
        level.level if level else 0,
    )
    allocs, settlements = svc.history(db, inv.id)
    letters = db.execute(
        select(DunningLetter)
        .join(DunningItem, DunningItem.letter_id == DunningLetter.id)
        .where(DunningItem.invoice_id == inv.id, DunningLetter.status != "discarded")
        .order_by(DunningLetter.created_at)
    ).scalars()
    return ReceivableDetail(
        **base.model_dump(),
        allocations=[
            AllocationOut(
                id=a.id,
                transaction_id=t.id,
                account_name=f.name,
                booking_date=t.booking_date,
                counterparty_name=t.counterparty_name,
                purpose=t.purpose,
                amount=a.amount,
                note=a.note,
                created_at=a.created_at,
                released_at=a.released_at,
                release_reason=a.release_reason,
            )
            for a, t, f in allocs
        ],
        settlements=[
            SettlementOut(
                id=s.id,
                kind=s.kind,
                kind_label=svc.SETTLEMENT_LABELS[s.kind],
                amount=s.amount,
                settled_on=s.settled_on,
                reason=s.reason,
                created_at=s.created_at,
                revoked_at=s.revoked_at,
                revoke_reason=s.revoke_reason,
            )
            for s in settlements
        ],
        deferrals=[
            DeferralOut(
                id=d.id,
                until=d.until,
                reason=d.reason,
                created_at=d.created_at,
                revoked_at=d.revoked_at,
                revoke_reason=d.revoke_reason,
            )  # fmt: skip
            for d in dunning_svc.deferral_history(db, inv.id)
        ],
        dunning_letters=[
            DunningRef(
                letter_id=x.id,
                number=x.number,
                status=x.status,
                level_label=dunning_dom.LEVEL_LABELS[x.level],
                letter_date=x.letter_date,
                deadline=x.deadline,
            )
            for x in letters
        ],  # fmt: skip
    )


@router.get("/receivables/{invoice_id}", response_model=ReceivableDetail)
def get_receivable(
    invoice_id: uuid.UUID, principal: Principal = Depends(_rec_read), db: Session = Depends(get_db)
) -> ReceivableDetail:
    perm = _REC_READ if principal.holds(_REC_READ) else _REC_MANAGE
    return _detail(db, _receivable_invoice(db, principal, perm, invoice_id))


@router.post("/allocations", response_model=ReceivableDetail, status_code=201)
def allocate(
    body: svc.AllocationIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> ReceivableDetail:
    inv = _receivable_invoice(db, principal, _REC_MANAGE, body.invoice_id)
    svc.allocate(db, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _detail(db, inv)


@router.post("/allocations/{allocation_id}/release", response_model=ReceivableDetail)
def release_allocation(
    allocation_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> ReceivableDetail:
    alloc = svc.release_allocation(db, allocation_id, body.reason, principal.actor)
    inv = _receivable_invoice(db, principal, _REC_MANAGE, alloc.invoice_id)
    _commit(db)
    return _detail(db, inv)


@router.post("/settlements", response_model=ReceivableDetail, status_code=201)
def settle(
    body: svc.SettlementIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> ReceivableDetail:
    inv = _receivable_invoice(db, principal, _REC_MANAGE, body.invoice_id)
    svc.settle(db, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _detail(db, inv)


@router.post("/settlements/{settlement_id}/revoke", response_model=ReceivableDetail)
def revoke_settlement(
    settlement_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> ReceivableDetail:
    s = svc.revoke_settlement(db, settlement_id, body.reason, principal.actor)
    inv = _receivable_invoice(db, principal, _REC_MANAGE, s.invoice_id)
    _commit(db)
    return _detail(db, inv)


# ------------------------------------------------------------------------------------------------ Stundung (0.7.1)


@router.post("/receivables/{invoice_id}/deferral", response_model=ReceivableDetail, status_code=201)
def defer(
    invoice_id: uuid.UUID,
    body: dunning_svc.DeferralIn,
    principal: Principal = Depends(_rec_manage),
    db: Session = Depends(get_db),
) -> ReceivableDetail:
    """Rechnung stunden (C-5): bis zum Datum keine Mahnung; eine neue Stundung ersetzt die bisherige."""
    inv = _receivable_invoice(db, principal, _REC_MANAGE, invoice_id)
    dunning_svc.defer(db, inv.id, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _detail(db, inv)


@router.post("/deferrals/{deferral_id}/revoke", response_model=ReceivableDetail)
def revoke_deferral(
    deferral_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_rec_manage), db: Session = Depends(get_db)
) -> ReceivableDetail:
    d = dunning_svc.revoke_deferral(db, deferral_id, body.reason, principal.actor)
    inv = _receivable_invoice(db, principal, _REC_MANAGE, d.invoice_id)
    _commit(db)
    return _detail(db, inv)
