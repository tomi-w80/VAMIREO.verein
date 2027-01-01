"""Sys → Bankanbindung: Banken für den FinTS-Abruf und Produkt-ID (0.9.1, ADR 0001, FT-1, FT-2, FT-6, FT-8).

Ansehen mit ``system.settings.read``, Ändern mit ``system.settings.manage`` (FT-8). Administratoren erhalten dadurch
keinen Zugriff auf Bankzugänge, Konten oder Umsätze; diese bleiben beim fachlichen Recht ``finance.banking.use``.
Die Produkt-ID wird nie vollständig ausgegeben.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import conflict
from app.db.session import get_db
from app.domain.fints_adapter import host_of
from app.models import FintsBank
from app.services import fints_config as svc

router = APIRouter(prefix="/admin/fints", tags=["Administration: Bankanbindung"])
_manage = require_system("system.settings.manage")
_view = require_any_system("system.settings.read", "system.settings.manage")


class BankAdminOut(BaseModel):
    id: uuid.UUID
    name: str
    bank_code: str
    url: str
    host: str
    host_allowed: bool
    active: bool
    accepted_on: date | None
    note: str | None
    version: int


class FintsAdminOut(BaseModel):
    switched_on: bool
    product_id_set: bool
    product_id_hint: str | None
    settings_version: int
    allowed_hosts: list[str]
    available: bool
    banks: list[BankAdminOut]


def _bank(b: FintsBank) -> BankAdminOut:
    return BankAdminOut(
        id=b.id,
        name=b.name,
        bank_code=b.bank_code,
        url=b.url,
        host=host_of(b.url),
        host_allowed=svc.host_allowed(b),
        active=b.active,
        accepted_on=b.accepted_on,
        note=b.note,
        version=b.version,
    )


def _out(db: Session) -> FintsAdminOut:
    st = svc.status(db)
    return FintsAdminOut(
        switched_on=st.switched_on,
        product_id_set=st.product_id_set,
        product_id_hint=svc.product_id_hint(svc.product_id(db)),
        settings_version=svc.settings_version(db),
        allowed_hosts=st.allowed_hosts,
        available=st.available,
        banks=[_bank(b) for b in svc.list_banks(db)],
    )


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict() from None


@router.get("", response_model=FintsAdminOut)
def read(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> FintsAdminOut:
    return _out(db)


class ProductIdIn(BaseModel):
    settings_version: int
    #: leer entfernt die Produkt-ID
    product_id: str = Field(max_length=30)


@router.put("/product-id", response_model=FintsAdminOut)
def set_product_id(
    body: ProductIdIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> FintsAdminOut:
    svc.save_product_id(db, body.product_id, body.settings_version, actor.actor)
    _commit(db)
    return _out(db)


@router.post("/banks", response_model=FintsAdminOut, status_code=201)
def create_bank(body: svc.BankIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)) -> FintsAdminOut:
    svc.create_bank(db, body, actor.actor)
    _commit(db)
    return _out(db)


@router.put("/banks/{bank_id}", response_model=FintsAdminOut)
def update_bank(
    bank_id: uuid.UUID, body: svc.BankUpdate, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> FintsAdminOut:
    svc.update_bank(db, svc.get_bank(db, bank_id), body, actor.actor)
    _commit(db)
    return _out(db)


class VersionIn(BaseModel):
    version: int


@router.post("/banks/{bank_id}/delete", status_code=204)
def delete_bank(
    bank_id: uuid.UUID, body: VersionIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> Response:
    svc.delete_bank(db, svc.get_bank(db, bank_id), body.version, actor.actor)
    _commit(db)
    return Response(status_code=204)
