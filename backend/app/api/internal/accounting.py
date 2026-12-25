"""Klassifikation und Buchungen mit Teilpositionen (Phase 0.5.0, docs/KONZEPT_PHASE_0.5.md).

Rechte: Ansehen mit ``accounting.read`` (auch mit ``accounting.write`` oder ``accounting.master_data``),
Teilpositionen erfassen mit ``accounting.write``, Stammdaten pflegen mit ``accounting.master_data``. Die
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
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.models import AccountTransaction, Booking, ClassCategory, ClassPurpose, ClassType, FinanceAccount, Project
from app.services import accounting as svc
from app.services import finance

router = APIRouter(prefix="/accounting", tags=["Buchhaltung"])
_view = require_any_object_permission("accounting.read", "accounting.write", "accounting.master_data")
_write = require_object_permission("accounting.write")
_master = require_object_permission("accounting.master_data")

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
    )


@router.get("/bookings", response_model=BookingListOut)
def list_bookings(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    account_id: uuid.UUID | None = Query(default=None),
    status: Literal["open", "partial", "complete", "neutral"] | None = Query(default=None),
    direction: Literal["income", "expense"] | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> BookingListOut:
    f = svc.BookingFilter(date_from, date_to, account_id, status, direction, (q or "").strip() or None)
    rows, total, counts = svc.list_bookings(db, f, offset=offset, limit=limit)
    return BookingListOut(items=[_row(*r) for r in rows], total=total, counts=counts)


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


def _detail(db: Session, tx_id: uuid.UUID) -> BookingDetailOut:
    tx = db.get(AccountTransaction, tx_id)
    if tx is None:
        raise not_found()
    acc = db.get(FinanceAccount, tx.account_id)
    assert acc is not None
    b = db.query(Booking).filter(Booking.transaction_id == tx.id).one_or_none()
    reason = svc.neutral_reason(db, tx)
    splits: list[SplitOut] = []
    if b is not None:
        for s, c, ty, p, prj in svc.split_rows(db, b.id):
            splits.append(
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
                )
            )
    allocated = sum((s.amount for s in splits), Decimal("0"))
    if reason is not None:
        status = "neutral"
    else:
        status = b.status if b is not None else "open"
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
    )


@router.get("/bookings/{tx_id}", response_model=BookingDetailOut)
def get_booking(tx_id: uuid.UUID, _: Principal = Depends(_view), db: Session = Depends(get_db)) -> BookingDetailOut:
    return _detail(db, tx_id)


@router.put("/bookings/{tx_id}", response_model=BookingDetailOut)
def save_booking(
    tx_id: uuid.UUID, body: svc.BookingIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> BookingDetailOut:
    if db.get(AccountTransaction, tx_id) is None:
        raise not_found()
    with _guard(db):
        svc.save_booking(db, tx_id, body, principal.actor)
    return _detail(db, tx_id)
