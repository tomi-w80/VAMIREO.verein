"""Förderprojekte (Phase 0.5.4, V-D-03, V-D-04, AT-10, P-13).

Förderangaben pflegen mit ``accounting.master_data``; Übersicht ansehen mit einem Recht der Buchhaltung; Unterlagen
(z. B. Förderbescheid) ablegen mit ``documents.write``; Nachweispaket, PDF und CSV herunterladen mit
``accounting.export``. Jeder Download steht im Audit-Protokoll.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import not_found
from app.db.session import get_db
from app.models import Document, Project, ProjectDocument
from app.services import audit
from app.services import funding as svc
from app.services import report_pdf as pdf
from app.services import reports as rp

router = APIRouter(prefix="/accounting/funding", tags=["Förderprojekte"])

_view = require_any_object_permission(
    "accounting.read",
    "accounting.write",
    "accounting.finalize",
    "accounting.close",
    "accounting.export",
    "accounting.master_data",
)
_master = require_object_permission("accounting.master_data")
_docs = require_object_permission("documents.write")
_export = require_object_permission("accounting.export")


class DocRefOut(BaseModel):
    id: uuid.UUID
    label: str
    doc_type: str


class ProjectDocumentOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    label: str
    file_name: str
    created_at: datetime


class FundingProjectOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    active: bool
    starts_on: date | None
    ends_on: date | None
    funder: str | None
    file_reference: str | None
    budget: Decimal | None
    own_share: Decimal | None
    report_date: date | None
    retain_until: date | None
    funding_note: str | None
    eligible_type_ids: list[uuid.UUID]
    eligible_purpose_ids: list[uuid.UUID]
    documents: list[ProjectDocumentOut]
    default_from: date
    default_to: date
    version: int


class FundingSummaryOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    active: bool
    funder: str | None
    budget: Decimal | None
    income: Decimal
    expense: Decimal
    balance: Decimal
    budget_remaining: Decimal | None
    positions: int
    missing: int
    date_from: date
    date_to: date


class FundingRowOut(BaseModel):
    number: int
    transaction_id: uuid.UUID
    split_id: uuid.UUID
    position: int
    booking_date: date
    account_name: str
    account_kind: str
    counterparty: str | None
    purpose_text: str | None
    bank_reference: str | None
    receipt_number: str | None
    finalized: bool
    tx_amount: Decimal
    amount: Decimal
    category: str
    type: str
    purpose: str
    comment: str | None
    receipts: list[DocRefOut]
    statements: list[DocRefOut]
    receipt_not_needed: bool
    eligible: bool | None
    missing: list[str]


class FundingOverviewOut(BaseModel):
    project_id: uuid.UUID
    date_from: date
    date_to: date
    rows: list[FundingRowOut]
    income: Decimal
    expense: Decimal
    balance: Decimal
    budget: Decimal | None
    budget_remaining: Decimal | None
    own_share: Decimal | None
    missing_count: int
    not_finalized: int
    not_eligible: int
    eligible_labels: list[str]
    complete: bool
    period_closed: bool
    created: str


class FundingSave(svc.FundingIn):
    version: int


class DocumentAdd(BaseModel):
    document_id: uuid.UUID


class DocumentRemove(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _project(db: Session, project_id: uuid.UUID) -> Project:
    prj = db.get(Project, project_id)
    if prj is None or not prj.is_funding:
        raise not_found()
    return prj


def _detail(db: Session, prj: Project) -> FundingProjectOut:
    types, purposes = svc.eligibility(db, prj.id)
    start, end = svc.default_range(prj)
    return FundingProjectOut(
        id=prj.id,
        code=prj.code,
        name=prj.name,
        active=prj.active,
        starts_on=prj.starts_on,
        ends_on=prj.ends_on,
        funder=prj.funder,
        file_reference=prj.file_reference,
        budget=prj.budget,
        own_share=prj.own_share,
        report_date=prj.report_date,
        retain_until=prj.retain_until,
        funding_note=prj.funding_note,
        eligible_type_ids=sorted(types),
        eligible_purpose_ids=sorted(purposes),
        documents=[
            ProjectDocumentOut(
                id=lk.id,
                document_id=doc.id,
                label=svc._doc_label(doc),
                file_name=doc.file_name,
                created_at=lk.created_at,
            )  # fmt: skip
            for lk, doc in svc.project_documents(db, prj.id)
        ],
        default_from=start,
        default_to=end,
        version=prj.version,
    )


def _range(prj: Project, date_from: date | None, date_to: date | None) -> tuple[date, date]:
    start, end = svc.default_range(prj)
    return date_from or start, date_to or end


def _overview_out(ov: svc.FundingOverview) -> FundingOverviewOut:
    return FundingOverviewOut(
        project_id=ov.project.id,
        date_from=ov.date_from,
        date_to=ov.date_to,
        rows=[
            FundingRowOut(
                number=r.number,
                transaction_id=r.transaction_id,
                split_id=r.split_id,
                position=r.position,
                booking_date=r.booking_date,
                account_name=r.account_name,
                account_kind=r.account_kind,
                counterparty=r.counterparty,
                purpose_text=r.purpose_text,
                bank_reference=r.bank_reference,
                receipt_number=r.receipt_number,
                finalized=r.finalized,
                tx_amount=r.tx_amount,
                amount=r.amount,
                category=r.category,
                type=r.type,
                purpose=r.purpose,
                comment=r.comment,
                receipts=[DocRefOut(id=d.id, label=d.label, doc_type=d.doc_type) for d in r.receipts],
                statements=[DocRefOut(id=d.id, label=d.label, doc_type=d.doc_type) for d in r.statements],
                receipt_not_needed=r.receipt_not_needed,
                eligible=r.eligible,
                missing=r.missing,
            )
            for r in ov.rows
        ],
        income=ov.income,
        expense=ov.expense,
        balance=ov.balance,
        budget=ov.project.budget,
        budget_remaining=ov.budget_remaining,
        own_share=ov.project.own_share,
        missing_count=ov.missing_count,
        not_finalized=ov.not_finalized,
        not_eligible=ov.not_eligible,
        eligible_labels=ov.eligible_labels,
        complete=ov.complete,
        period_closed=ov.period_closed,
        created=ov.created,
    )


@router.get("/projects", response_model=list[FundingSummaryOut], dependencies=[Depends(_view)])
def list_projects(db: Session = Depends(get_db)) -> list[FundingSummaryOut]:
    out = []
    for prj in svc.funding_projects(db):
        start, end = svc.default_range(prj)
        ov = svc.overview(db, prj, min(start, end), end)
        out.append(
            FundingSummaryOut(
                id=prj.id,
                code=prj.code,
                name=prj.name,
                active=prj.active,
                funder=prj.funder,
                budget=prj.budget,
                income=ov.income,
                expense=ov.expense,
                balance=ov.balance,
                budget_remaining=ov.budget_remaining,
                positions=len(ov.rows),
                missing=ov.missing_count,
                date_from=ov.date_from,
                date_to=ov.date_to,
            )  # fmt: skip
        )
    return out


@router.get("/projects/{project_id}", response_model=FundingProjectOut, dependencies=[Depends(_view)])
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> FundingProjectOut:
    return _detail(db, _project(db, project_id))


@router.put("/projects/{project_id}", response_model=FundingProjectOut)
def save_project(
    project_id: uuid.UUID, body: FundingSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> FundingProjectOut:
    prj = _project(db, project_id)
    data = svc.FundingIn.model_validate(body.model_dump(exclude={"version"}))
    svc.save_funding(db, prj, body.version, data, principal.actor)
    db.commit()
    db.refresh(prj)
    return _detail(db, prj)


@router.post("/projects/{project_id}/documents", response_model=FundingProjectOut)
def add_document(
    project_id: uuid.UUID, body: DocumentAdd, principal: Principal = Depends(_docs), db: Session = Depends(get_db)
) -> FundingProjectOut:
    prj = _project(db, project_id)
    doc = db.get(Document, body.document_id)
    if doc is None:
        raise not_found()
    svc.add_document(db, prj, doc, principal.actor)
    db.commit()
    return _detail(db, prj)


@router.post("/projects/{project_id}/documents/{link_id}/remove", response_model=FundingProjectOut)
def remove_document(
    project_id: uuid.UUID,
    link_id: uuid.UUID,
    body: DocumentRemove,
    principal: Principal = Depends(_docs),
    db: Session = Depends(get_db),
) -> FundingProjectOut:
    prj = _project(db, project_id)
    link = db.get(ProjectDocument, link_id)
    if link is None or link.project_id != prj.id:
        raise not_found()
    svc.remove_document(db, link, body.reason, principal.actor)
    db.commit()
    return _detail(db, prj)


@router.get("/projects/{project_id}/overview", response_model=FundingOverviewOut, dependencies=[Depends(_view)])
def get_overview(
    project_id: uuid.UUID, date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)
) -> FundingOverviewOut:
    prj = _project(db, project_id)
    return _overview_out(svc.overview(db, prj, *_range(prj, date_from, date_to)))


@router.get("/projects/{project_id}/export")
def export(
    project_id: uuid.UUID,
    format: Literal["zip", "pdf", "csv", "xlsx"] = "zip",
    date_from: date | None = None,
    date_to: date | None = None,
    redacted: bool = False,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """Nachweispaket (ZIP mit Übersicht, Belegliste, Originalen bzw. geschwärzten Kopien und Manifest), nur die
    PDF-Übersicht oder nur die Belegliste als CSV."""
    prj = _project(db, project_id)
    ov = svc.overview(db, prj, *_range(prj, date_from, date_to))
    org = pdf.org_header(db)
    files = 1
    if format == "csv":
        data, media = svc.rows_csv(ov), "text/csv; charset=utf-8"
    elif format == "xlsx":
        data, media = svc.rows_csv(ov, "xlsx"), rp.XLSX_MEDIA
    else:
        overview_pdf = pdf.funding_pdf(ov, org)
        if format == "pdf":
            data, media = overview_pdf, "application/pdf"
        else:
            data, files = svc.package(db, ov, overview_pdf, redacted=redacted)
            media = "application/zip"
    audit.record(
        db,
        "reports.exported",
        principal.actor,
        object_type="project",
        object_id=prj.id,
        details={
            "report": "funding",
            "format": format,
            "date_from": ov.date_from.isoformat(),
            "date_to": ov.date_to.isoformat(),
            "redacted": redacted,
            "complete": ov.complete,
            "files": files,
        },
    )
    db.commit()
    name = f"Nachweis_{prj.code}_{ov.date_from.isoformat()}_{ov.date_to.isoformat()}.{format}"
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
