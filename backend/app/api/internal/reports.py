"""Auswertungen der Buchhaltung (Phase 0.5.3, V-A-01, V-A-02, V-D-02, V-K-05).

Ansehen mit einem Recht der Buchhaltung; Herunterladen als PDF, CSV oder XLSX (ab 0.7.0) nur mit
``accounting.export`` (V-R-02: Export ist ein eigenes Recht). Jeder Download steht im Audit-Protokoll.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.db.session import get_db
from app.models import FinanceAccount
from app.services import audit
from app.services import report_pdf as pdf
from app.services import reports as rp

router = APIRouter(prefix="/accounting/reports", tags=["Auswertungen"])
_view = require_any_object_permission(
    "accounting.read",
    "accounting.write",
    "accounting.finalize",
    "accounting.close",
    "accounting.export",
)
_export = require_object_permission("accounting.export")

Format = Literal["pdf", "csv", "xlsx"]
Direction = Literal["income", "expense"]
Status = Literal["open", "partial", "complete", "finalized"]
ReceiptStatus = Literal["present", "missing", "not_needed"]
Sphere = Literal["ideell", "vermoegen", "zweck", "wirtschaft"]


def _filter(
    date_from: date,
    date_to: date,
    account_id: uuid.UUID | None = None,
    direction: Direction | None = None,
    category_id: uuid.UUID | None = None,
    type_id: uuid.UUID | None = None,
    purpose_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    sphere: Sphere | None = None,
    status: Status | None = None,
    receipt: ReceiptStatus | None = None,
) -> rp.ReportFilter:
    return rp.ReportFilter(
        date_from, date_to, account_id, direction, category_id, type_id, purpose_id, project_id, sphere, status, receipt
    )


def _file(
    db: Session, principal: Principal, kind: str, fmt: str, data: bytes, name: str, details: dict | None = None
) -> Response:
    audit.record(db, "reports.exported", principal.actor, details={"report": kind, "format": fmt, **(details or {})})
    db.commit()
    media = {"pdf": "application/pdf", "xlsx": rp.XLSX_MEDIA}.get(fmt, "text/csv; charset=utf-8")
    filename = f"{name}.{fmt}"
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


def _org(db: Session) -> str:
    """Vereinsname mit Vereinslogo für den Kopf der PDF-Auswertungen (Z-4)."""
    return pdf.org_header(db)


def _span(f: rp.ReportFilter) -> dict[str, str]:
    return {"date_from": f.date_from.isoformat(), "date_to": f.date_to.isoformat()}


# ------------------------------------------------------------------------------------------------- Modelle


class SumsOut(BaseModel):
    income: Decimal
    expense: Decimal
    balance: Decimal
    count: int


class NodeOut(BaseModel):
    level: str
    id: uuid.UUID
    code: str
    name: str
    sums: SumsOut
    children: list[NodeOut]


class EvaluationOut(BaseModel):
    filter_lines: list[str]
    nodes: list[NodeOut]
    classified: SumsOut
    unassigned: SumsOut | None
    total: SumsOut
    neutral_count: int
    open_receivables: Decimal
    report_basis: str
    date_basis: str
    created: str


def _sums(s: rp.Sums) -> SumsOut:
    return SumsOut(income=s.income, expense=s.expense, balance=s.balance, count=s.count)


def _node(n: rp.Node) -> NodeOut:
    return NodeOut(
        level=n.level, id=n.id, code=n.code, name=n.name, sums=_sums(n.sums), children=[_node(c) for c in n.children]
    )


class DocRefOut(BaseModel):
    id: uuid.UUID
    label: str
    doc_type: str


class DrillRowOut(BaseModel):
    transaction_id: uuid.UUID
    booking_date: date
    account_name: str
    text: str
    amount: Decimal
    receipt_number: str | None
    status: str
    split_id: uuid.UUID | None
    position: int | None
    category: str | None
    type: str | None
    purpose: str | None
    project: str | None
    comment: str | None
    documents: list[DocRefOut]


class DrillOut(BaseModel):
    rows: list[DrillRowOut]
    truncated: bool


class YearLineOut(BaseModel):
    key: str
    label: str
    months: list[Decimal]
    total: Decimal


class YearOut(BaseModel):
    year: int
    date_from: date
    date_to: date
    months: list[date]
    income: list[YearLineOut]
    expense: list[YearLineOut]
    income_total: list[Decimal]
    expense_total: list[Decimal]
    balance: list[Decimal]
    created: str


class FiscalYearOut(BaseModel):
    year: int
    date_from: date
    date_to: date
    closed: bool


class MissingRowOut(BaseModel):
    transaction_id: uuid.UUID
    booking_date: date
    account_name: str
    text: str
    amount: Decimal
    status: str


class OverviewRowOut(BaseModel):
    transaction_id: uuid.UUID
    booking_date: date
    value_date: date | None
    text: str
    reference: str | None
    receipt_number: str | None
    amount: Decimal
    balance: Decimal
    neutral: bool


class OverviewOut(BaseModel):
    account_id: uuid.UUID
    account_name: str
    account_kind: str
    iban: str | None
    date_from: date
    date_to: date
    effective_from: date
    opening: Decimal | None
    closing: Decimal | None
    income: Decimal
    expense: Decimal
    rows: list[OverviewRowOut]
    warnings: list[str]
    confirmed: list[str]
    created: str


def _overview(ov: rp.AccountOverview) -> OverviewOut:
    return OverviewOut(
        account_id=ov.account.id,
        account_name=ov.account.name,
        account_kind=ov.account.kind,
        iban=ov.account.iban,
        date_from=ov.date_from,
        date_to=ov.date_to,
        effective_from=ov.effective_from,
        opening=ov.opening,
        closing=ov.closing,
        income=ov.income,
        expense=ov.expense,
        rows=[OverviewRowOut(**r.__dict__) for r in ov.rows],
        warnings=ov.warnings,
        confirmed=ov.confirmed,
        created=ov.created,
    )


class AuditStatusOut(BaseModel):
    year: int
    date_from: date
    date_to: date
    closed: bool
    closed_at: str | None


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    short_code: str
    iban: str | None
    opening_date: date
    active: bool


@router.get("/accounts", response_model=list[AccountOut], dependencies=[Depends(_view)])
def get_accounts(db: Session = Depends(get_db)) -> list[AccountOut]:
    """Konten für die Auswahl in den Auswertungen (auch ohne Recht für die Finanzen, z. B. Kassenprüfung)."""
    rows = db.scalars(select(FinanceAccount).order_by(FinanceAccount.active.desc(), FinanceAccount.name))
    return [
        AccountOut(
            id=a.id,
            name=a.name,
            kind=a.kind,
            short_code=a.short_code,
            iban=a.iban,
            opening_date=a.opening_date,
            active=a.active,
        )
        for a in rows
    ]


# ------------------------------------------------------------------------------------------------- Auswertung


@router.get("/evaluation", response_model=EvaluationOut, dependencies=[Depends(_view)])
def get_evaluation(f: rp.ReportFilter = Depends(_filter), db: Session = Depends(get_db)) -> EvaluationOut:
    ev = rp.evaluation(db, f)
    return EvaluationOut(
        filter_lines=ev.filter_lines,
        nodes=[_node(n) for n in ev.nodes],
        classified=_sums(ev.classified),
        unassigned=_sums(ev.unassigned) if ev.unassigned_shown else None,
        total=_sums(ev.total),
        neutral_count=ev.neutral_count,
        open_receivables=ev.open_receivables,
        report_basis=rp.REPORT_BASIS,
        date_basis=rp.DATE_BASIS,
        created=ev.created,
    )


@router.get("/evaluation/rows", response_model=DrillOut, dependencies=[Depends(_view)])
def get_evaluation_rows(
    f: rp.ReportFilter = Depends(_filter),
    unassigned: bool = False,
    db: Session = Depends(get_db),
) -> DrillOut:
    rows, truncated = rp.drill(db, f, unassigned=unassigned)
    return DrillOut(
        rows=[
            DrillRowOut(
                **{k: v for k, v in r.__dict__.items() if k != "documents"},
                documents=[DocRefOut(**x.__dict__) for x in r.documents],
            )
            for r in rows
        ],
        truncated=truncated,
    )


@router.get("/evaluation/export")
def export_evaluation(
    format: Format,  # noqa: A002 – Abfrageparameter
    f: rp.ReportFilter = Depends(_filter),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    ev = rp.evaluation(db, f)
    data = rp.evaluation_csv(ev, format) if format != "pdf" else pdf.evaluation_pdf(ev, _org(db))
    return _file(db, principal, "evaluation", format, data, f"Auswertung_{f.date_from}_{f.date_to}", _span(f))


# ------------------------------------------------------------------------------------------- Jahresübersicht


@router.get("/fiscal-years", response_model=list[FiscalYearOut], dependencies=[Depends(_view)])
def get_fiscal_years(db: Session = Depends(get_db)) -> list[FiscalYearOut]:
    return [FiscalYearOut(year=y, date_from=a, date_to=b, closed=c) for y, a, b, c in rp.fiscal_years(db)]


def _year_out(yo: rp.YearOverview) -> YearOut:
    def line(x: rp.YearLine) -> YearLineOut:
        return YearLineOut(key=x.key, label=x.label, months=x.months, total=x.total)

    return YearOut(
        year=yo.year,
        date_from=yo.date_from,
        date_to=yo.date_to,
        months=yo.months,
        income=[line(x) for x in yo.income],
        expense=[line(x) for x in yo.expense],
        income_total=yo.income_total,
        expense_total=yo.expense_total,
        balance=yo.balance,
        created=yo.created,
    )


@router.get("/year", response_model=YearOut, dependencies=[Depends(_view)])
def get_year(
    year: int = Query(ge=2000, le=2100),
    account_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> YearOut:
    return _year_out(rp.year_overview(db, year, account_id))


@router.get("/year/export")
def export_year(
    format: Format,  # noqa: A002
    year: int = Query(ge=2000, le=2100),
    account_id: uuid.UUID | None = None,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    yo = rp.year_overview(db, year, account_id)
    data = rp.year_csv(yo, format) if format != "pdf" else pdf.year_pdf(yo, _org(db))
    return _file(db, principal, "year", format, data, f"Jahresuebersicht_{year}", {"year": year})


# ------------------------------------------------------------------------------------------- fehlende Belege


@router.get("/missing-receipts", response_model=list[MissingRowOut], dependencies=[Depends(_view)])
def get_missing(f: rp.ReportFilter = Depends(_filter), db: Session = Depends(get_db)) -> list[MissingRowOut]:
    return [MissingRowOut(**r.__dict__) for r in rp.missing_receipts(db, f)]


@router.get("/missing-receipts/export")
def export_missing(
    format: Format,  # noqa: A002
    f: rp.ReportFilter = Depends(_filter),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    rows = rp.missing_receipts(db, f)
    lines = f.describe(db)
    data = rp.missing_csv(rows, lines, format) if format != "pdf" else pdf.missing_pdf(rows, lines, _org(db))
    return _file(
        db, principal, "missing_receipts", format, data, f"Fehlende_Belege_{f.date_from}_{f.date_to}", _span(f)
    )


# ------------------------------------------------------------------------------- Umsatzübersicht und Kasse


@router.get("/account-overview", response_model=OverviewOut, dependencies=[Depends(_view)])
def get_overview(account_id: uuid.UUID, date_from: date, date_to: date, db: Session = Depends(get_db)) -> OverviewOut:
    return _overview(rp.account_overview(db, account_id, date_from, date_to))


@router.get("/account-overview/export")
def export_overview(
    format: Format,  # noqa: A002
    account_id: uuid.UUID,
    date_from: date,
    date_to: date,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    ov = rp.account_overview(db, account_id, date_from, date_to)
    data = rp.overview_csv(ov, format) if format != "pdf" else pdf.overview_pdf(ov, _org(db))
    name = f"Interne_Umsatzuebersicht_{ov.account.short_code}_{date_from}_{date_to}"
    return _file(
        db,
        principal,
        "account_overview",
        format,
        data,
        name,
        {"account_id": str(account_id), "date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
    )


@router.get("/cash-report", response_model=OverviewOut, dependencies=[Depends(_view)])
def get_cash_report(
    account_id: uuid.UUID, date_from: date, date_to: date, db: Session = Depends(get_db)
) -> OverviewOut:
    return _overview(rp.cash_report(db, account_id, date_from, date_to))


@router.get("/cash-report/export")
def export_cash_report(
    account_id: uuid.UUID,
    date_from: date,
    date_to: date,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    ov = rp.cash_report(db, account_id, date_from, date_to)
    name = f"Kassenbericht_{ov.account.short_code}_{date_from}_{date_to}"
    return _file(
        db,
        principal,
        "cash_report",
        "pdf",
        pdf.cash_pdf(ov, _org(db)),
        name,
        {"account_id": str(account_id), "date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
    )


# ----------------------------------------------------------------------------- Export für die Kassenprüfung


@router.get("/audit-export", response_model=AuditStatusOut, dependencies=[Depends(_view)])
def get_audit_status(year: int = Query(ge=2000, le=2100), db: Session = Depends(get_db)) -> AuditStatusOut:
    from app.services import periods

    a, b = periods.fiscal_year_range(year, periods.fiscal_year_start_month(db))
    lock = rp.fiscal_year_lock(db, year)
    return AuditStatusOut(
        year=year,
        date_from=a,
        date_to=b,
        closed=lock is not None,
        closed_at=rp.created_label(lock.closed_at) if lock else None,
    )


@router.get("/audit-export/export")
def export_audit(
    format: Format,  # noqa: A002
    year: int = Query(ge=2000, le=2100),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    ex = rp.audit_export(db, year)
    data = rp.audit_csv(ex, format) if format != "pdf" else pdf.audit_pdf(ex, _org(db))
    return _file(db, principal, "audit_export", format, data, f"Kassenpruefung_{year}", {"year": year})
