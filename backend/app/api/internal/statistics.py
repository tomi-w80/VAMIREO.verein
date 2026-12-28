"""Mitgliederstatistik und Beitrags-Soll/Ist (Phase 0.7.0, V-A-02).

Mitgliederstatistik: ansehen mit ``members.read``, herunterladen (PDF, CSV, XLSX) mit ``members.export``.
Beitrags-Soll/Ist: ansehen mit einem Recht der offenen Posten oder der Buchhaltung, herunterladen mit
``accounting.export`` (V-R-02: Export ist ein eigenes Recht). Jeder Download steht im Audit-Protokoll.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.db.session import get_db
from app.models import ContributionType
from app.services import audit
from app.services import report_pdf as pdf
from app.services import reports as rp
from app.services import statistics as svc

router = APIRouter(prefix="/statistics", tags=["Auswertungen"])
_members_view = require_object_permission("members.read")
_members_export = require_object_permission("members.export")
_status_view = require_any_object_permission(
    "receivables.read", "receivables.manage", "accounting.read", "accounting.export"
)
_status_export = require_object_permission("accounting.export")

Format = Literal["pdf", "csv", "xlsx"]
MEDIA = {"pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "xlsx": rp.XLSX_MEDIA}


def _file(db: Session, principal: Principal, kind: str, fmt: str, data: bytes, name: str, details: dict) -> Response:
    audit.record(db, "reports.exported", principal.actor, details={"report": kind, "format": fmt, **details})
    db.commit()
    return Response(
        content=data,
        media_type=MEDIA[fmt],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{name}.{fmt}')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


# ------------------------------------------------------------------------------------------ Mitgliederstatistik


class CountOut(BaseModel):
    key: str
    label: str
    value: int
    previous: int | None


class MonthOut(BaseModel):
    month: date
    active: int
    entries: int
    exits: int


class MemberStatisticsOut(BaseModel):
    date_from: date
    date_to: date
    compare: bool
    previous_from: date | None
    previous_to: date | None
    active: int
    entries: int
    exits: int
    future: int
    without_entry: int
    previous_active: int | None
    previous_entries: int | None
    previous_exits: int | None
    by_kind: list[CountOut]
    by_contribution: list[CountOut]
    by_function: list[CountOut]
    by_age: list[CountOut]
    months: list[MonthOut]
    notes: list[str]
    created: str


def _counts(items: list[svc.Count]) -> list[CountOut]:
    return [CountOut(key=x.key, label=x.label, value=x.value, previous=x.previous) for x in items]


@router.get("/members", response_model=MemberStatisticsOut, dependencies=[Depends(_members_view)])
def get_member_statistics(
    date_from: date, date_to: date, compare: bool = False, db: Session = Depends(get_db)
) -> MemberStatisticsOut:
    st = svc.member_statistics(db, date_from, date_to, compare)
    return MemberStatisticsOut(
        date_from=st.date_from,
        date_to=st.date_to,
        compare=st.compare,
        previous_from=st.previous_from,
        previous_to=st.previous_to,
        active=st.active,
        entries=st.entries,
        exits=st.exits,
        future=st.future,
        without_entry=st.without_entry,
        previous_active=st.previous_active,
        previous_entries=st.previous_entries,
        previous_exits=st.previous_exits,
        by_kind=_counts(st.by_kind),
        by_contribution=_counts(st.by_contribution),
        by_function=_counts(st.by_function),
        by_age=_counts(st.by_age),
        months=[MonthOut(month=m.month, active=m.active, entries=m.entries, exits=m.exits) for m in st.months],
        notes=st.notes,
        created=st.created,
    )


@router.get("/members/export")
def export_member_statistics(
    format: Format,  # noqa: A002 – Abfrageparameter
    date_from: date,
    date_to: date,
    compare: bool = False,
    principal: Principal = Depends(_members_export),
    db: Session = Depends(get_db),
) -> Response:
    st = svc.member_statistics(db, date_from, date_to, compare)
    data = (
        svc.member_statistics_file(st, format) if format != "pdf" else pdf.member_statistics_pdf(st, pdf.org_header(db))
    )
    return _file(
        db,
        principal,
        "member_statistics",
        format,
        data,
        f"Mitgliederstatistik_{date_from}_{date_to}",
        {"date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "compare": compare},
    )


# ---------------------------------------------------------------------------------------------- Beitrags-Soll/Ist


class AmountsOut(BaseModel):
    count: int
    base: Decimal
    additional: Decimal
    target: Decimal
    paid: Decimal
    waived: Decimal
    written_off: Decimal
    open: Decimal


class TargetRowOut(BaseModel):
    key: str
    label: str
    current: AmountsOut
    previous: AmountsOut | None


class ContributionStatusOut(BaseModel):
    date_from: date
    date_to: date
    contribution_type_id: uuid.UUID | None
    compare: bool
    previous_from: date | None
    previous_to: date | None
    by_type: list[TargetRowOut]
    by_month: list[TargetRowOut]
    total: AmountsOut
    previous_total: AmountsOut | None
    pending_count: int
    pending_sum: Decimal
    cancelled_count: int
    cancelled_sum: Decimal
    notes: list[str]
    created: str


class TypeOut(BaseModel):
    id: uuid.UUID
    name: str
    active: bool


def _amounts(a: svc.Amounts | None) -> AmountsOut | None:
    if a is None:
        return None
    return AmountsOut(
        count=a.count,
        base=a.base,
        additional=a.additional,
        target=a.target,
        paid=a.paid,
        waived=a.waived,
        written_off=a.written_off,
        open=a.open,
    )


def _row(r: svc.TargetRow) -> TargetRowOut:
    cur = _amounts(r.current)
    assert cur is not None
    return TargetRowOut(key=r.key, label=r.label, current=cur, previous=_amounts(r.previous))


@router.get("/contribution-types", response_model=list[TypeOut], dependencies=[Depends(_status_view)])
def get_types(db: Session = Depends(get_db)) -> list[TypeOut]:
    """Beiträge (ohne Spenden) für den Filter – auch für Rollen ohne Recht auf den Beitrags-Pool."""
    rows = db.scalars(
        select(ContributionType)
        .where(ContributionType.kind == "contribution")
        .order_by(func.lower(ContributionType.name))
    )
    return [TypeOut(id=t.id, name=t.name, active=t.active) for t in rows]


@router.get("/contributions", response_model=ContributionStatusOut, dependencies=[Depends(_status_view)])
def get_contribution_status(
    date_from: date,
    date_to: date,
    contribution_type_id: uuid.UUID | None = None,
    compare: bool = False,
    db: Session = Depends(get_db),
) -> ContributionStatusOut:
    cs = svc.contribution_status(db, date_from, date_to, contribution_type_id, compare)
    total = _amounts(cs.total)
    assert total is not None
    return ContributionStatusOut(
        date_from=cs.date_from,
        date_to=cs.date_to,
        contribution_type_id=contribution_type_id,
        compare=cs.compare,
        previous_from=cs.previous_from,
        previous_to=cs.previous_to,
        by_type=[_row(r) for r in cs.by_type],
        by_month=[_row(r) for r in cs.by_month],
        total=total,
        previous_total=_amounts(cs.previous_total),
        pending_count=cs.pending_count,
        pending_sum=cs.pending_sum,
        cancelled_count=cs.cancelled_count,
        cancelled_sum=cs.cancelled_sum,
        notes=cs.notes,
        created=cs.created,
    )


@router.get("/contributions/export")
def export_contribution_status(
    format: Format,  # noqa: A002 – Abfrageparameter
    date_from: date,
    date_to: date,
    contribution_type_id: uuid.UUID | None = None,
    compare: bool = False,
    principal: Principal = Depends(_status_export),
    db: Session = Depends(get_db),
) -> Response:
    cs = svc.contribution_status(db, date_from, date_to, contribution_type_id, compare)
    data = (
        svc.contribution_status_file(cs, format)
        if format != "pdf"
        else pdf.contribution_status_pdf(cs, pdf.org_header(db))
    )
    return _file(
        db,
        principal,
        "contribution_status",
        format,
        data,
        f"Beitrags-Soll-Ist_{date_from}_{date_to}",
        {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "contribution_type_id": str(contribution_type_id) if contribution_type_id else None,
            "compare": compare,
        },
    )
