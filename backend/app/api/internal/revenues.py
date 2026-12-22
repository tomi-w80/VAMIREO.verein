"""Erlöse pflegen (Phase 0.3.5, Festlegung S-2): Bezeichnung, Einzelpreis netto und steuerliche Behandlung.

Rechte: Pflegen mit ``revenues.write``; Ansehen zusätzlich mit ``billing.prepare`` oder ``billing.approve``
(für das Anlegen und Prüfen von Rechnungen über Erlöse). Erlöse enthalten keine Personendaten.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.domain import revenue as dom
from app.models import RevenueItem
from app.services import revenues as svc

router = APIRouter(prefix="/revenues", tags=["Erlöse"])
_view = require_any_object_permission("revenues.write", "billing.prepare", "billing.approve")
_write = require_object_permission("revenues.write")


class RevenueItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    unit: str | None
    unit_price: Decimal
    tax_category: str
    tax_rate: Decimal
    tax_note: str | None
    tax_label: str
    gross_price: Decimal
    active: bool
    used: bool
    updated_at: datetime
    version: int


class RevenueItemSave(svc.RevenueItemIn):
    version: int | None = None


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


def _out(db: Session, item: RevenueItem) -> RevenueItemOut:
    line = dom.Line(Decimal(1), item.unit_price, item.tax_category, item.tax_rate, item.tax_note)
    return RevenueItemOut(
        id=item.id,
        name=item.name,
        description=item.description,
        unit=item.unit,
        unit_price=item.unit_price,
        tax_category=item.tax_category,
        tax_rate=item.tax_rate,
        tax_note=item.tax_note,
        tax_label=dom.tax_label(item.tax_category, item.tax_rate),
        gross_price=dom.totals([line]).gross,
        active=item.active,
        used=svc.item_used(db, item.id),
        updated_at=item.updated_at,
        version=item.version,
    )


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_revenue_items_name" in str(exc.orig):
            raise bad_request(
                "Ein Erlös mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"}
            ) from None
        raise conflict() from None


def _get(db: Session, item_id: uuid.UUID) -> RevenueItem:
    item = db.get(RevenueItem, item_id)
    if item is None:
        raise not_found()
    return item


@router.get("/items", response_model=list[RevenueItemOut])
def list_items(
    include_inactive: bool = Query(default=True),
    _: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> list[RevenueItemOut]:
    return [_out(db, i) for i in svc.list_items(db, include_inactive=include_inactive)]


@router.post("/items", response_model=RevenueItemOut, status_code=201)
def create_item(
    body: svc.RevenueItemIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> RevenueItemOut:
    item = svc.save_item(db, None, None, body, principal.actor)
    _commit(db)
    db.refresh(item)
    return _out(db, item)


@router.put("/items/{item_id}", response_model=RevenueItemOut)
def update_item(
    item_id: uuid.UUID, body: RevenueItemSave, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> RevenueItemOut:
    item = _get(db, item_id)
    data = svc.RevenueItemIn.model_validate(body.model_dump(exclude={"version"}))
    svc.save_item(db, item, body.version, data, principal.actor)
    _commit(db)
    db.refresh(item)
    return _out(db, item)


@router.delete("/items/{item_id}", status_code=204, response_class=Response)
def delete_item(
    item_id: uuid.UUID, version: int = Query(), principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> Response:
    svc.delete_item(db, _get(db, item_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)
