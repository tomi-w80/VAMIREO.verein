"""Datenübernahme: Stichtag und Abstimmungsprotokolle (Phase 0.9.0, V-I-06, AT-15, Entscheidungen M-1 bis M-8).

Alle Endpunkte verlangen ``migration.reconcile`` (M-5). Das PDF gibt es erst nach der zweiten Bestätigung; jeder
Abruf steht im Audit-Protokoll.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.authn.deps import require_object_permission
from app.authz.principal import Principal
from app.core.errors import conflict, not_found
from app.db.session import get_db
from app.models import Reconciliation, User
from app.services import audit, billing, organization
from app.services import migration as svc

router = APIRouter(prefix="/migration", tags=["Datenübernahme"])
_perm = require_object_permission(svc.PERMISSION)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise conflict() from None


def _user(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


def _get(db: Session, rec_id: uuid.UUID) -> Reconciliation:
    rec = svc.get(db, rec_id)
    if rec is None:
        raise not_found("Abstimmungsprotokoll nicht gefunden.")
    return rec


# ------------------------------------------------------------------------------------------------ Übersicht


class SummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    cutoff_date: date
    status: str
    created_at: datetime
    created_by: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    confirmed_by: list[str]
    match: int | None
    deviation: int | None
    missing: int | None


class OverviewOut(BaseModel):
    cutoff_date: date | None
    settings_version: int
    billing_start: date | None
    fiscal_year_start_month: int
    hints: list[str]
    items: list[SummaryOut]


def _summary(db: Session, r: Reconciliation) -> SummaryOut:
    c = svc.counts(svc._snapshot_rows(r.snapshot)) if r.snapshot is not None else None
    return SummaryOut(
        id=r.id,
        title=r.title,
        cutoff_date=r.cutoff_date,
        status=r.status,
        created_at=r.created_at,
        created_by=_user(db, r.created_by),
        submitted_at=r.submitted_at,
        confirmed_at=r.second_confirmed_at,
        confirmed_by=[n["name"] for n in (r.confirmed_names or [])],
        match=c["match"] if c else None,
        deviation=c["deviation"] if c else None,
        missing=c["missing"] if c else None,
    )


def _overview(db: Session) -> OverviewOut:
    cutoff = svc.get_settings(db).cutoff_date
    return OverviewOut(
        cutoff_date=cutoff,
        settings_version=svc.settings_version(db),
        billing_start=billing.get_settings(db).billing_start,
        fiscal_year_start_month=organization.get_organization(db).fiscal_year_start_month,
        hints=svc.hints(db, cutoff) if cutoff else [],
        items=[_summary(db, r) for r in svc.list_all(db)],
    )


@router.get("", response_model=OverviewOut, dependencies=[Depends(_perm)])
def overview(db: Session = Depends(get_db)) -> OverviewOut:
    return _overview(db)


@router.put("/settings", response_model=OverviewOut)
def save_settings(
    body: svc.MigrationSettingsIn, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> OverviewOut:
    svc.save_settings(db, body, principal.actor)
    db.commit()
    return _overview(db)


# ------------------------------------------------------------------------------------------------ Protokoll


class RowOut(BaseModel):
    key: str
    group: str
    label: str
    unit: str
    app: Decimal | None
    wiso: Decimal | None
    difference: Decimal | None
    status: str
    reason: str | None
    needs_reason: bool
    free: bool


class ConfirmationOut(BaseModel):
    name: str
    at: datetime


class DetailOut(SummaryOut):
    rows: list[RowOut]
    hints: list[str]
    version: int
    submitted_by: str | None
    first_confirmed_by_me: bool
    confirmations: list[ConfirmationOut]
    rejected_at: datetime | None
    rejected_by: str | None
    reject_reason: str | None
    min_reason: int


def _detail(db: Session, r: Reconciliation, principal: Principal) -> DetailOut:
    rows, hints = svc.view_rows(db, r)
    c = svc.counts(rows)
    base = _summary(db, r).model_dump()
    base.update(match=c["match"], deviation=c["deviation"], missing=c["missing"])
    if r.confirmed_names:
        confirmations = [ConfirmationOut(name=n["name"], at=datetime.fromisoformat(n["at"])) for n in r.confirmed_names]
    elif r.first_confirmed_at is not None:
        confirmations = [ConfirmationOut(name=_user(db, r.first_confirmed_by) or "unbekannt", at=r.first_confirmed_at)]
    else:
        confirmations = []
    return DetailOut(
        **base,
        rows=[
            RowOut(
                key=x.key,
                group=x.group,
                label=x.label,
                unit=x.unit,
                app=x.app,
                wiso=x.wiso,
                difference=x.difference,
                status=x.status,
                reason=x.reason,
                needs_reason=x.needs_reason,
                free=x.free,
            )
            for x in rows
        ],
        hints=hints,
        version=r.version,
        submitted_by=_user(db, r.submitted_by),
        first_confirmed_by_me=r.first_confirmed_by is not None and r.first_confirmed_by == principal.actor.user_id,
        confirmations=confirmations,
        rejected_at=r.rejected_at,
        rejected_by=_user(db, r.rejected_by),
        reject_reason=r.reject_reason,
        min_reason=svc.MIN_REASON,
    )


@router.post("/reconciliations", response_model=DetailOut, status_code=201)
def create(
    body: svc.ReconciliationCreate, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> DetailOut:
    rec = svc.create(db, body, principal.actor)
    db.commit()
    return _detail(db, rec, principal)


@router.get("/reconciliations/{rec_id}", response_model=DetailOut)
def detail(rec_id: uuid.UUID, principal: Principal = Depends(_perm), db: Session = Depends(get_db)) -> DetailOut:
    return _detail(db, _get(db, rec_id), principal)


@router.put("/reconciliations/{rec_id}", response_model=DetailOut)
def update(
    rec_id: uuid.UUID,
    body: svc.ReconciliationUpdate,
    principal: Principal = Depends(_perm),
    db: Session = Depends(get_db),
) -> DetailOut:
    rec = _get(db, rec_id)
    svc.update(db, rec, body, principal.actor)
    _commit(db)
    return _detail(db, rec, principal)


@router.post("/reconciliations/{rec_id}/submit", response_model=DetailOut)
def submit(
    rec_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> DetailOut:
    rec = _get(db, rec_id)
    svc.submit(db, rec, body.version, principal.actor)
    _commit(db)
    return _detail(db, rec, principal)


@router.post("/reconciliations/{rec_id}/confirm", response_model=DetailOut)
def confirm(
    rec_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> DetailOut:
    rec = _get(db, rec_id)
    svc.confirm(db, rec, body.version, principal.actor)
    _commit(db)
    return _detail(db, rec, principal)


@router.post("/reconciliations/{rec_id}/reject", response_model=DetailOut)
def reject(
    rec_id: uuid.UUID, body: svc.ReasonIn, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> DetailOut:
    rec = _get(db, rec_id)
    svc.reject(db, rec, body, principal.actor)
    _commit(db)
    return _detail(db, rec, principal)


@router.delete("/reconciliations/{rec_id}", status_code=204)
def delete(
    rec_id: uuid.UUID, version: int, principal: Principal = Depends(_perm), db: Session = Depends(get_db)
) -> Response:
    rec = _get(db, rec_id)
    svc.delete(db, rec, version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.get("/reconciliations/{rec_id}/pdf")
def pdf(rec_id: uuid.UUID, principal: Principal = Depends(_perm), db: Session = Depends(get_db)) -> Response:
    rec = _get(db, rec_id)
    if rec.status != "confirmed" or rec.pdf is None:
        raise conflict("Das PDF entsteht mit der zweiten Bestätigung.")
    audit.record(db, "migration.reconciliation_pdf", principal.actor, object_type="reconciliation", object_id=rec.id)
    db.commit()
    name = f"Abstimmungsprotokoll_{rec.cutoff_date:%Y-%m-%d}_{rec.created_at:%Y%m%d%H%M}.pdf"
    return Response(
        content=rec.pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
