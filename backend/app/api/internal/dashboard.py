"""Übersicht (Dashboard, V-UI-03, ab 0.7.2)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission
from app.authz.principal import Principal
from app.db.session import get_db
from app.services import dashboard as svc

router = APIRouter(prefix="/dashboard", tags=["Übersicht"])
_view = require_any_object_permission(*svc.ALL_PERMS)


class MetricOut(BaseModel):
    label: str
    count: int | None
    amount: Decimal | None
    day: date | None
    link: str | None
    note: str | None
    attention: bool


class TileOut(BaseModel):
    key: str
    title: str
    metrics: list[MetricOut]
    link: str | None
    note: str | None


class DashboardOut(BaseModel):
    today: date
    tiles: list[TileOut]


@router.get("", response_model=DashboardOut)
def dashboard(principal: Principal = Depends(_view), db: Session = Depends(get_db)) -> DashboardOut:
    d = svc.build(db, principal)
    return DashboardOut(
        today=d.today,
        tiles=[
            TileOut(
                key=t.key,
                title=t.title,
                link=t.link,
                note=t.note,
                metrics=[MetricOut(**m.__dict__) for m in t.metrics],
            )
            for t in d.tiles
        ],
    )
