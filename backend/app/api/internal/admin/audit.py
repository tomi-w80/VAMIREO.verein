"""Audit-Log (SI-02): nur Referenzen, keine Inhalte."""

import csv
import io
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.authn.deps import require_system
from app.authz.principal import Principal
from app.core.time import berlin_today, end_of_day_berlin, format_berlin, start_of_day_berlin
from app.db.session import get_db
from app.models import AuditEntry, User
from app.schemas.admin import AuditEntryOut, AuditPage
from app.services import audit

router = APIRouter(prefix="/admin/audit", tags=["Administration: Protokoll"])
_audit = require_system("audit.read")
_export = require_system("audit.read", "audit.export")
EXPORT_LIMIT = 100_000


def _filtered(
    stmt: Select,
    action: str | None,
    object_id: str | None,
    actor_user_id: str | None,
    date_from: date | None,
    date_to: date | None,
) -> Select:
    if action:
        stmt = stmt.where(AuditEntry.action.startswith(action))
    if object_id:
        stmt = stmt.where(AuditEntry.object_id == object_id)
    if actor_user_id:
        stmt = stmt.where(AuditEntry.actor_user_id == actor_user_id)
    if date_from:
        stmt = stmt.where(AuditEntry.occurred_at >= start_of_day_berlin(date_from))
    if date_to:
        stmt = stmt.where(AuditEntry.occurred_at <= end_of_day_berlin(date_to))
    return stmt


@router.get("", response_model=AuditPage)
def list_entries(
    action: str | None = Query(default=None, max_length=100),
    object_id: str | None = Query(default=None, max_length=100),
    actor_user_id: str | None = Query(default=None, max_length=100),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    actor: Principal = Depends(_audit),
    db: Session = Depends(get_db),
) -> AuditPage:
    args = (action, object_id, actor_user_id, date_from, date_to)
    stmt = _filtered(select(AuditEntry, User).outerjoin(User, User.id == AuditEntry.actor_user_id), *args)
    count = _filtered(select(func.count()).select_from(AuditEntry), *args)
    rows = db.execute(stmt.order_by(AuditEntry.id.desc()).offset(offset).limit(limit)).all()
    items = []
    for e, u in rows:
        item = AuditEntryOut.model_validate(e)
        item.actor_name = u.display_name if u else None
        items.append(item)
    return AuditPage(items=items, total=db.execute(count).scalar_one())


@router.get("/export")
def export_entries(
    action: str | None = Query(default=None, max_length=100),
    object_id: str | None = Query(default=None, max_length=100),
    actor_user_id: str | None = Query(default=None, max_length=100),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    actor: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """CSV-Export (SI-02). Enthält wie die Ansicht nur Referenzen, keine Inhalte."""
    if date_from is None and date_to is None:
        date_to = berlin_today()
        date_from = date_to - timedelta(days=90)
    stmt = _filtered(
        select(AuditEntry, User).outerjoin(User, User.id == AuditEntry.actor_user_id),
        action,
        object_id,
        actor_user_id,
        date_from,
        date_to,
    )
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["ID", "Zeitpunkt", "Art", "Person", "Aktion", "Objekttyp", "Objekt", "Details"])
    n = 0
    for e, u in db.execute(stmt.order_by(AuditEntry.id).limit(EXPORT_LIMIT)):
        details = ", ".join(f"{k}={v}" for k, v in sorted((e.details or {}).items()))
        w.writerow(
            [
                e.id,
                format_berlin(e.occurred_at),
                e.actor_type,
                _safe(u.display_name if u else ""),
                e.action,
                e.object_type or "",
                e.object_id or "",
                _safe(details),
            ]
        )
        n += 1
    audit.record(
        db,
        "audit.exported",
        actor.actor,
        details={
            "entries": n,
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None,
        },
    )
    db.commit()
    return Response(
        ("\ufeff" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="Audit-Protokoll.csv"', "Cache-Control": "no-store"},
    )


def _safe(text: str) -> str:
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.post("/verify")
def verify(actor: Principal = Depends(_audit), db: Session = Depends(get_db)) -> dict:
    ok, checked, broken = audit.verify_chain(db)
    audit.record(db, "audit.verified", actor.actor, details={"valid": ok, "checked": checked})
    db.commit()
    return {"valid": ok, "checked": checked, "first_invalid_id": broken}
