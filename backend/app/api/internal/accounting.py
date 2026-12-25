"""Klassifikation, Buchungen mit Teilpositionen, Festschreiben und Periodenabschluss (Phase 0.5.0 und 0.5.1).

Rechte: Ansehen mit ``accounting.read`` (oder einem anderen Recht der Buchhaltung), Teilpositionen erfassen und
Vorbelegung nachholen mit ``accounting.write``, Stammdaten und Vorgaben pflegen mit ``accounting.master_data``,
Festschreiben und Korrigieren mit ``accounting.finalize``, Zeiträume abschließen mit ``accounting.close``,
wieder öffnen mit ``accounting.reopen``, Einstellungen mit ``accounting.settings``. Die
Antworten enthalten Gegenpartei und Verwendungszweck der Umsätze, aber keine IBAN der Mitglieder aus den
Stammdaten.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.models import (
    AccountTransaction,
    Booking,
    ClassCategory,
    ClassDefault,
    ClassPurpose,
    ClassType,
    FinanceAccount,
    PeriodLock,
    Project,
)
from app.services import accounting as svc
from app.services import finance, ledger, periods, receipts

router = APIRouter(prefix="/accounting", tags=["Buchhaltung"])
_view = require_any_object_permission(
    "accounting.read",
    "accounting.write",
    "accounting.master_data",
    "accounting.finalize",
    "accounting.close",
    "accounting.reopen",
    "accounting.settings",
)
_write = require_object_permission("accounting.write")
_master = require_object_permission("accounting.master_data")
_finalize = require_object_permission("accounting.finalize")
_close = require_object_permission("accounting.close")
_reopen = require_object_permission("accounting.reopen")
_settings = require_object_permission("accounting.settings")

Kind = Literal["category", "type", "purpose", "project"]


@contextmanager
def _guard(db: Session) -> Iterator[None]:
    """Gleichzeitige Änderungen und verletzte Eindeutigkeit als verständlicher Fehler (409 bzw. 400)."""
    try:
        yield
        db.commit()
    except StaleDataError:
        db.rollback()
        raise conflict() from None
    except IntegrityError as exc:
        db.rollback()
        if "uq_" in str(exc.orig) and "_code" in str(exc.orig):
            raise bad_request("Dieser Code ist bereits vergeben.", {"code": "Bereits vergeben"}) from None
        raise conflict() from None


# -------------------------------------------------------------------------------------------------- Stammdaten


class _ValueOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    sort_order: int
    active: bool
    used: bool
    version: int


class PurposeOut(_ValueOut):
    type_id: uuid.UUID
    project_id: uuid.UUID | None
    valid_from: date | None
    valid_to: date | None


class TypeOut(_ValueOut):
    category_id: uuid.UUID
    direction: str
    default_sphere: str | None
    valid_from: date | None
    valid_to: date | None
    purposes: list[PurposeOut]


class CategoryOut(_ValueOut):
    direction: str
    valid_from: date | None
    valid_to: date | None
    types: list[TypeOut]


class ProjectOut(_ValueOut):
    is_funding: bool
    starts_on: date | None
    ends_on: date | None
    description: str | None


class ClassificationOut(BaseModel):
    categories: list[CategoryOut]
    projects: list[ProjectOut]
    spheres: dict[str, str]
    can_seed: bool


def _common(obj: ClassCategory | ClassType | ClassPurpose | Project, used: set[uuid.UUID]) -> dict:
    return {
        "id": obj.id,
        "code": obj.code,
        "name": obj.name,
        "sort_order": obj.sort_order,
        "active": obj.active,
        "used": obj.id in used,
        "version": obj.version,
    }


def _project_out(p: Project, used: set[uuid.UUID]) -> ProjectOut:
    return ProjectOut(
        **_common(p, used), is_funding=p.is_funding, starts_on=p.starts_on, ends_on=p.ends_on, description=p.description
    )


def _classification(db: Session) -> ClassificationOut:
    t = svc.tree(db)
    purposes: dict[uuid.UUID, list[PurposeOut]] = {}
    for p in t.purposes:
        purposes.setdefault(p.type_id, []).append(
            PurposeOut(
                **_common(p, t.used),
                type_id=p.type_id,
                project_id=p.project_id,
                valid_from=p.valid_from,
                valid_to=p.valid_to,
            )
        )
    types: dict[uuid.UUID, list[TypeOut]] = {}
    for ty in t.types:
        types.setdefault(ty.category_id, []).append(
            TypeOut(
                **_common(ty, t.used),
                category_id=ty.category_id,
                direction=ty.direction,
                default_sphere=ty.default_sphere,
                valid_from=ty.valid_from,
                valid_to=ty.valid_to,
                purposes=purposes.get(ty.id, []),
            )
        )
    return ClassificationOut(
        categories=[
            CategoryOut(
                **_common(c, t.used),
                direction=c.direction,
                valid_from=c.valid_from,
                valid_to=c.valid_to,
                types=types.get(c.id, []),
            )
            for c in t.categories
        ],
        projects=[_project_out(p, t.used) for p in t.projects],
        spheres=svc.SPHERE_LABELS,
        can_seed=not t.categories,
    )


@router.get("/classification", response_model=ClassificationOut)
def get_classification(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> ClassificationOut:
    return _classification(db)


class SeedOut(BaseModel):
    types: int


@router.post("/classification/seed", response_model=SeedOut)
def seed(principal: Principal = Depends(_master), db: Session = Depends(get_db)) -> SeedOut:
    with _guard(db):
        n = svc.seed_proposal(db, principal.actor)
    return SeedOut(types=n)


def _get(db: Session, kind: Kind, obj_id: uuid.UUID):  # noqa: ANN202
    obj = db.get(svc._MODELS[kind], obj_id)
    if obj is None:
        raise not_found()
    return obj


class CategorySave(svc.CategoryIn):
    version: int | None = None


class TypeSave(svc.TypeIn):
    version: int | None = None


class PurposeSave(svc.PurposeIn):
    version: int | None = None


class ProjectSave(svc.ProjectIn):
    version: int | None = None


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


@router.post("/categories", response_model=ClassificationOut, status_code=201)
def create_category(
    body: svc.CategoryIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    with _guard(db):
        svc.save_category(db, None, None, body, principal.actor)
    return _classification(db)


@router.put("/categories/{obj_id}", response_model=ClassificationOut)
def update_category(
    obj_id: uuid.UUID, body: CategorySave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    obj = _get(db, "category", obj_id)
    data = svc.CategoryIn.model_validate(body.model_dump(exclude={"version"}))
    with _guard(db):
        svc.save_category(db, obj, body.version, data, principal.actor)
    return _classification(db)


@router.post("/types", response_model=ClassificationOut, status_code=201)
def create_type(
    body: svc.TypeIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    with _guard(db):
        svc.save_type(db, None, None, body, principal.actor)
    return _classification(db)


@router.put("/types/{obj_id}", response_model=ClassificationOut)
def update_type(
    obj_id: uuid.UUID, body: TypeSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    obj = _get(db, "type", obj_id)
    data = svc.TypeIn.model_validate(body.model_dump(exclude={"version"}))
    with _guard(db):
        svc.save_type(db, obj, body.version, data, principal.actor)
    return _classification(db)


@router.post("/purposes", response_model=ClassificationOut, status_code=201)
def create_purpose(
    body: svc.PurposeIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    with _guard(db):
        svc.save_purpose(db, None, None, body, principal.actor)
    return _classification(db)


@router.put("/purposes/{obj_id}", response_model=ClassificationOut)
def update_purpose(
    obj_id: uuid.UUID, body: PurposeSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    obj = _get(db, "purpose", obj_id)
    data = svc.PurposeIn.model_validate(body.model_dump(exclude={"version"}))
    with _guard(db):
        svc.save_purpose(db, obj, body.version, data, principal.actor)
    return _classification(db)


@router.post("/projects", response_model=ClassificationOut, status_code=201)
def create_project(
    body: svc.ProjectIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    with _guard(db):
        svc.save_project(db, None, None, body, principal.actor)
    return _classification(db)


@router.put("/projects/{obj_id}", response_model=ClassificationOut)
def update_project(
    obj_id: uuid.UUID, body: ProjectSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> ClassificationOut:
    obj = _get(db, "project", obj_id)
    data = svc.ProjectIn.model_validate(body.model_dump(exclude={"version"}))
    with _guard(db):
        svc.save_project(db, obj, body.version, data, principal.actor)
    return _classification(db)


@router.post("/{kind}/{obj_id}/delete", response_model=ClassificationOut)
def delete_value(
    kind: Kind,
    obj_id: uuid.UUID,
    body: VersionIn,
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> ClassificationOut:
    obj = _get(db, kind, obj_id)
    with _guard(db):
        svc.delete_value(db, kind, obj, body.version, principal.actor)
    return _classification(db)


class HistoryOut(BaseModel):
    code: str
    name: str
    replaced_at: datetime


@router.get("/{kind}/{obj_id}/history", response_model=list[HistoryOut])
def history(
    kind: Kind, obj_id: uuid.UUID, _: Principal = Depends(_view), db: Session = Depends(get_db)
) -> list[HistoryOut]:
    _get(db, kind, obj_id)
    return [HistoryOut(code=h.code, name=h.name, replaced_at=h.replaced_at) for h in svc.name_history(db, kind, obj_id)]


# -------------------------------------------------------------------------------------------------- Buchungen


class BookingRowOut(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    account_kind: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    counterparty_name: str | None
    purpose: str | None
    status: str
    allocated: Decimal
    remaining: Decimal
    booking_text: str | None
    receipt_number: str | None
    #: Belegstatus (ab 0.5.2): present, missing, not_needed
    receipt_status: str = "missing"


class BookingListOut(BaseModel):
    items: list[BookingRowOut]
    total: int
    counts: dict[str, int]


def _row(tx: AccountTransaction, b: Booking | None, acc: FinanceAccount, status: str, alloc: Decimal) -> BookingRowOut:
    remaining = Decimal("0") if status == "neutral" else tx.amount - alloc
    return BookingRowOut(
        transaction_id=tx.id,
        account_id=acc.id,
        account_name=acc.name,
        account_kind=acc.kind,
        booking_date=tx.booking_date,
        value_date=tx.value_date,
        amount=tx.amount,
        counterparty_name=tx.counterparty_name,
        purpose=tx.purpose,
        status=status,
        allocated=alloc,
        remaining=remaining,
        booking_text=b.booking_text if b else None,
        receipt_number=b.receipt_number if b else None,
    )


@router.get("/bookings", response_model=BookingListOut)
def list_bookings(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    account_id: uuid.UUID | None = Query(default=None),
    status: Literal["open", "partial", "complete", "finalized", "neutral"] | None = Query(default=None),
    direction: Literal["income", "expense"] | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    receipt: Literal["present", "missing", "not_needed"] | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> BookingListOut:
    f = svc.BookingFilter(date_from, date_to, account_id, status, direction, (q or "").strip() or None, receipt)
    rows, total, counts = svc.list_bookings(db, f, offset=offset, limit=limit)
    receipt_map = receipts.receipt_statuses(db, [r[0].id for r in rows])
    items = [_row(*r).model_copy(update={"receipt_status": receipt_map.get(r[0].id, "missing")}) for r in rows]
    return BookingListOut(items=items, total=total, counts=counts)


class SplitOut(BaseModel):
    position: int
    amount: Decimal
    category_id: uuid.UUID
    category_label: str
    type_id: uuid.UUID
    type_label: str
    purpose_id: uuid.UUID
    purpose_label: str
    project_id: uuid.UUID | None
    project_label: str | None
    sphere: str | None
    comment: str | None
    #: manual = von Hand, invoice = Vorbelegung aus Rechnung (P-4)
    origin: str
    invoice_number: str | None


class HistoryEntryOut(BaseModel):
    receipt_number: str | None
    finalized_at: datetime | None
    superseded_at: datetime | None
    correction_reason: str | None
    splits: list[SplitOut]


class AllocationRef(BaseModel):
    invoice_number: str | None
    amount: Decimal


class BookingDetailOut(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    account_kind: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    counterparty_name: str | None
    counterparty_iban: str | None
    purpose: str | None
    bank_booking_text: str | None
    bank_reference: str | None
    mandate_reference: str | None
    source: str
    status: str
    neutral_reason: str | None
    booking_text: str | None
    splits: list[SplitOut]
    allocated: Decimal
    remaining: Decimal
    allocations: list[AllocationRef]
    version: int | None
    updated_at: datetime | None
    receipt_number: str | None
    finalized_at: datetime | None
    #: Warum die aktuelle Person nicht festschreiben kann (None = möglich bzw. bereits festgeschrieben)
    finalize_blocker: str | None
    #: Buchungsdatum liegt in einem abgeschlossenen Zeitraum
    period_locked: bool
    history: list[HistoryEntryOut]


def _splits_out(db: Session, booking_id: uuid.UUID) -> list[SplitOut]:
    numbers = {}
    out: list[SplitOut] = []
    for s, c, ty, p, prj in svc.split_rows(db, booking_id):
        if s.invoice_id and s.invoice_id not in numbers:
            numbers[s.invoice_id] = svc.invoice_number(db, s.invoice_id)
        out.append(
            SplitOut(
                position=s.position,
                amount=s.amount,
                category_id=c.id,
                category_label=f"{c.code} {c.name}",
                type_id=ty.id,
                type_label=f"{ty.code} {ty.name}",
                purpose_id=p.id,
                purpose_label=p.name,
                project_id=prj.id if prj else None,
                project_label=f"{prj.code} {prj.name}" if prj else None,
                sphere=s.sphere,
                comment=s.comment,
                origin=s.origin,
                invoice_number=numbers.get(s.invoice_id) if s.invoice_id else None,
            )
        )
    return out


def _detail(db: Session, tx_id: uuid.UUID, principal: Principal) -> BookingDetailOut:
    tx = db.get(AccountTransaction, tx_id)
    if tx is None:
        raise not_found()
    acc = db.get(FinanceAccount, tx.account_id)
    assert acc is not None
    b = svc.active_booking(db, tx.id)
    reason = svc.neutral_reason(db, tx)
    splits = _splits_out(db, b.id) if b is not None else []
    allocated = sum((s.amount for s in splits), Decimal("0"))
    if reason is not None:
        status = "neutral"
    elif b is not None and b.finalized_at is not None:
        status = "finalized"
    else:
        status = b.status if b is not None else "open"
    blocker = None
    if reason is None and (b is None or b.finalized_at is None):
        blocker = ledger.finalize_blocker(db, tx, b, principal.actor)
    history = [
        HistoryEntryOut(
            receipt_number=h.receipt_number,
            finalized_at=h.finalized_at,
            superseded_at=h.superseded_at,
            correction_reason=h.correction_reason,
            splits=_splits_out(db, h.id),
        )
        for h in ledger.history(db, tx.id)
    ]
    allocations = [
        AllocationRef(invoice_number=inv.number, amount=a.amount)
        for a, inv in finance.allocations_of_transaction(db, tx.id)
        if a.released_at is None
    ]
    return BookingDetailOut(
        transaction_id=tx.id,
        account_id=acc.id,
        account_name=acc.name,
        account_kind=acc.kind,
        booking_date=tx.booking_date,
        value_date=tx.value_date,
        amount=tx.amount,
        counterparty_name=tx.counterparty_name,
        counterparty_iban=tx.counterparty_iban,
        purpose=tx.purpose,
        bank_booking_text=tx.booking_text,
        bank_reference=tx.bank_reference,
        mandate_reference=tx.mandate_reference,
        source=tx.source,
        status=status,
        neutral_reason=svc.NEUTRAL_REASONS[reason] if reason else None,
        booking_text=b.booking_text if b else None,
        splits=splits,
        allocated=allocated,
        remaining=Decimal("0") if reason else tx.amount - allocated,
        allocations=allocations,
        version=b.version if b else None,
        updated_at=b.updated_at if b else None,
        receipt_number=b.receipt_number if b else None,
        finalized_at=b.finalized_at if b else None,
        finalize_blocker=blocker,
        period_locked=periods.lock_on(db, tx.booking_date) is not None,
        history=history,
    )


@router.get("/bookings/{tx_id}", response_model=BookingDetailOut)
def get_booking(
    tx_id: uuid.UUID, principal: Principal = Depends(_view), db: Session = Depends(get_db)
) -> BookingDetailOut:
    return _detail(db, tx_id, principal)


@router.put("/bookings/{tx_id}", response_model=BookingDetailOut)
def save_booking(
    tx_id: uuid.UUID, body: svc.BookingIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> BookingDetailOut:
    if db.get(AccountTransaction, tx_id) is None:
        raise not_found()
    with _guard(db):
        svc.save_booking(db, tx_id, body, principal.actor)
    return _detail(db, tx_id, principal)


class FinalizeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class FinalizedOut(BaseModel):
    transaction_id: uuid.UUID
    receipt_number: str


class SkippedOut(BaseModel):
    transaction_id: uuid.UUID
    reason: str


class FinalizeOut(BaseModel):
    finalized: list[FinalizedOut]
    skipped: list[SkippedOut]


@router.post("/bookings/finalize", response_model=FinalizeOut)
def finalize(body: FinalizeIn, principal: Principal = Depends(_finalize), db: Session = Depends(get_db)) -> FinalizeOut:
    with _guard(db):
        result = ledger.finalize(db, body.transaction_ids, principal.actor)
        out = FinalizeOut(
            finalized=[
                FinalizedOut(transaction_id=b.transaction_id, receipt_number=b.receipt_number or "")
                for b in result.finalized
            ],
            skipped=[SkippedOut(transaction_id=i, reason=r) for i, r in result.skipped],
        )
    return out


@router.post("/bookings/{tx_id}/correct", response_model=BookingDetailOut)
def correct(
    tx_id: uuid.UUID, body: ledger.CorrectIn, principal: Principal = Depends(_finalize), db: Session = Depends(get_db)
) -> BookingDetailOut:
    if db.get(AccountTransaction, tx_id) is None:
        raise not_found()
    with _guard(db):
        ledger.correct(db, tx_id, body, principal.actor)
    return _detail(db, tx_id, principal)


class PrefillOut(BaseModel):
    changed: int


@router.post("/bookings/prefill", response_model=PrefillOut)
def prefill(principal: Principal = Depends(_write), db: Session = Depends(get_db)) -> PrefillOut:
    with _guard(db):
        changed = ledger.prefill_all(db, principal.actor)
    return PrefillOut(changed=changed)


# ------------------------------------------------------------------------------------------- Vorgaben (P-4)


class DefaultOut(BaseModel):
    object_type: str
    object_id: uuid.UUID
    name: str
    active: bool
    category_id: uuid.UUID | None
    type_id: uuid.UUID | None
    purpose_id: uuid.UUID | None


def _default_out(r: ledger.DefaultRow) -> DefaultOut:
    d: ClassDefault | None = r.default
    return DefaultOut(
        object_type=r.object_type,
        object_id=r.object_id,
        name=r.name,
        active=r.active,
        category_id=d.category_id if d else None,
        type_id=d.type_id if d else None,
        purpose_id=d.purpose_id if d else None,
    )


@router.get("/defaults", response_model=list[DefaultOut])
def list_defaults(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> list[DefaultOut]:
    return [_default_out(r) for r in ledger.defaults(db)]


@router.put("/defaults/{object_type}/{object_id}", response_model=list[DefaultOut])
def set_default(
    object_type: ledger.ObjectType,
    object_id: uuid.UUID,
    body: ledger.DefaultIn | None = None,
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> list[DefaultOut]:
    with _guard(db):
        ledger.set_default(db, object_type, object_id, body, principal.actor)
    return [_default_out(r) for r in ledger.defaults(db)]


# ---------------------------------------------------------------------------------------------- Einstellungen


class SettingsOut(ledger.AccountingSettings):
    version: int


@router.get("/settings", response_model=SettingsOut)
def get_settings(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> SettingsOut:
    return SettingsOut(**ledger.get_settings(db).model_dump(), version=ledger.settings_version(db))


@router.put("/settings", response_model=SettingsOut)
def save_settings(
    body: ledger.AccountingSettingsIn, principal: Principal = Depends(_settings), db: Session = Depends(get_db)
) -> SettingsOut:
    with _guard(db):
        ledger.save_settings(db, body, principal.actor)
    return SettingsOut(**ledger.get_settings(db).model_dump(), version=ledger.settings_version(db))


# ------------------------------------------------------------------------------------- Periodenabschluss (P-7)


class BalanceOut(BaseModel):
    account_id: uuid.UUID
    name: str
    kind: str
    short_code: str
    balance: Decimal


class PeriodOut(BaseModel):
    id: uuid.UUID
    date_from: date
    date_to: date
    is_fiscal_year: bool
    balances: list[BalanceOut]
    note: str | None
    closed_at: datetime
    reopened_at: datetime | None
    reopen_reason: str | None
    version: int


def _period_out(p: PeriodLock) -> PeriodOut:
    return PeriodOut(
        id=p.id,
        date_from=p.date_from,
        date_to=p.date_to,
        is_fiscal_year=p.is_fiscal_year,
        balances=[BalanceOut.model_validate(b) for b in p.balances],
        note=p.note,
        closed_at=p.closed_at,
        reopened_at=p.reopened_at,
        reopen_reason=p.reopen_reason,
        version=p.version,
    )


class PeriodsOut(BaseModel):
    items: list[PeriodOut]
    fiscal_year_start_month: int


@router.get("/periods", response_model=PeriodsOut)
def list_periods(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> PeriodsOut:
    rows = db.query(PeriodLock).order_by(PeriodLock.date_from.desc(), PeriodLock.closed_at.desc()).all()
    return PeriodsOut(items=[_period_out(p) for p in rows], fiscal_year_start_month=periods.fiscal_year_start_month(db))


class OpenItemOut(BaseModel):
    transaction_id: uuid.UUID
    booking_date: date
    amount: Decimal
    account_name: str
    counterparty_name: str | None
    purpose: str | None
    status: str


class PeriodCheckOut(BaseModel):
    date_from: date
    date_to: date
    is_fiscal_year: bool
    overlap: PeriodOut | None
    open_count: int
    open_items: list[OpenItemOut]
    balances: list[BalanceOut]


@router.post("/periods/check", response_model=PeriodCheckOut)
def check_period(body: periods.CheckIn, _: Principal = Depends(_view), db: Session = Depends(get_db)) -> PeriodCheckOut:
    items = periods.open_items(db, body.date_from, body.date_to)
    accounts = {a.id: a.name for a in db.query(FinanceAccount).all()}
    overlap = periods._overlap(db, body.date_from, body.date_to)
    return PeriodCheckOut(
        date_from=body.date_from,
        date_to=body.date_to,
        is_fiscal_year=periods.is_fiscal_year(db, body.date_from, body.date_to),
        overlap=_period_out(overlap) if overlap else None,
        open_count=len(items),
        open_items=[
            OpenItemOut(
                transaction_id=tx.id,
                booking_date=tx.booking_date,
                amount=tx.amount,
                account_name=accounts.get(tx.account_id, ""),
                counterparty_name=tx.counterparty_name,
                purpose=tx.purpose,
                status=b.status if b else "open",
            )
            for tx, b in items[:100]
        ],
        balances=[BalanceOut.model_validate(b) for b in periods.balances_at(db, body.date_to)],
    )


@router.post("/periods", response_model=PeriodOut, status_code=201)
def close_period(
    body: periods.CloseIn, principal: Principal = Depends(_close), db: Session = Depends(get_db)
) -> PeriodOut:
    with _guard(db):
        lock = periods.close(db, body, principal.actor)
        out = _period_out(lock)
    return out


class ReopenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
    version: int


@router.post("/periods/{period_id}/reopen", response_model=PeriodOut)
def reopen_period(
    period_id: uuid.UUID, body: ReopenIn, principal: Principal = Depends(_reopen), db: Session = Depends(get_db)
) -> PeriodOut:
    if db.get(PeriodLock, period_id) is None:
        raise not_found()
    with _guard(db):
        lock = periods.reopen(db, period_id, body.version, body.reason, principal.actor)
        out = _period_out(lock)
    return out
