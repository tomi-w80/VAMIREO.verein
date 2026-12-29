"""Budgets und Plan-Ist (Phase 0.7.6, V-A-03, Entscheidungen BU-1 bis BU-5, BU-8).

Ansehen mit einem Recht der Buchhaltung, Budgets und Warnschwelle pflegen mit ``accounting.master_data``, Plan-Ist
herunterladen mit ``accounting.export`` (Audit-Eintrag). Der Hinweis beim Zuordnen braucht ``accounting.write``.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import conflict, not_found
from app.db.session import get_db
from app.models import AccountTransaction, Budget
from app.services import budgets as svc
from app.services import report_pdf as pdf
from app.services import tax_export as tax

from .reports import _file

router = APIRouter(prefix="/accounting/budgets", tags=["Budgets"])
_view = require_any_object_permission(
    "accounting.read",
    "accounting.write",
    "accounting.master_data",
    "accounting.finalize",
    "accounting.close",
    "accounting.export",
)
_master = require_object_permission("accounting.master_data")
_write = require_object_permission("accounting.write")
_export = require_object_permission("accounting.export")


class BudgetOut(BaseModel):
    id: uuid.UUID
    fiscal_year: int
    direction: str
    type_id: uuid.UUID | None
    purpose_id: uuid.UUID | None
    project_id: uuid.UUID | None
    label: str
    category: str | None
    type_label: str | None
    purpose_label: str | None
    project_label: str | None
    plan: Decimal
    actual: Decimal
    finalized: Decimal
    rest: Decimal
    percent: int | None
    status: str
    funding_budget: Decimal | None
    funding_spent: Decimal | None
    note: str | None
    version: int


class TotalsOut(BaseModel):
    plan_income: Decimal
    plan_expense: Decimal
    plan_result: Decimal
    actual_income: Decimal
    actual_expense: Decimal
    actual_result: Decimal


class CategorySumOut(BaseModel):
    direction: str
    category: str
    plan: Decimal
    actual: Decimal
    finalized: Decimal
    count: int


class PlanActualOut(BaseModel):
    year: int
    date_from: date
    date_to: date
    current_year: int
    warn_percent: int
    settings_version: int
    rows: list[BudgetOut]
    #: Summe je Richtung und Kategorie (BU-1)
    categories: list[CategorySumOut]
    totals: TotalsOut
    year_income: Decimal
    year_expense: Decimal
    overlaps: bool
    closed: bool
    warn_count: int
    over_count: int


def _row(r: svc.BudgetRow) -> BudgetOut:
    b = r.budget
    return BudgetOut(
        id=b.id,
        fiscal_year=b.fiscal_year,
        direction=b.direction,
        type_id=b.type_id,
        purpose_id=b.purpose_id,
        project_id=b.project_id,
        label=r.label,
        category=r.category,
        type_label=r.type_label,
        purpose_label=r.purpose_label,
        project_label=r.project_label,
        plan=r.plan,
        actual=r.actual,
        finalized=r.finalized,
        rest=r.rest,
        percent=r.percent,
        status=r.status,
        funding_budget=r.funding_budget,
        funding_spent=r.funding_spent,
        note=b.note,
        version=b.version,
    )


def _out(db: Session, year: int) -> PlanActualOut:
    pa = svc.plan_actual(db, year)
    t = pa.totals
    return PlanActualOut(
        year=pa.year,
        date_from=pa.date_from,
        date_to=pa.date_to,
        current_year=svc.current_fiscal_year(db),
        warn_percent=pa.warn_percent,
        settings_version=svc.settings_version(db),
        rows=[_row(r) for r in pa.rows],
        categories=[
            CategorySumOut(
                direction=c.direction,
                category=c.category,
                plan=c.plan,
                actual=c.actual,
                finalized=c.finalized,
                count=c.count,
            )
            for c in svc.category_sums(pa)
        ],
        totals=TotalsOut(
            plan_income=t.plan_income,
            plan_expense=t.plan_expense,
            plan_result=t.plan_result,
            actual_income=t.actual_income,
            actual_expense=t.actual_expense,
            actual_result=t.actual_result,
        ),
        year_income=pa.year_income,
        year_expense=pa.year_expense,
        overlaps=pa.overlaps,
        closed=pa.closed,
        warn_count=pa.counts.get("warn", 0),
        over_count=pa.counts.get("over", 0),
    )


def _budget(db: Session, budget_id: uuid.UUID) -> Budget:
    b = db.get(Budget, budget_id)
    if b is None:
        raise not_found("Budget nicht gefunden.")
    return b


def _commit(db: Session) -> None:
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise conflict() from None


@router.get("", response_model=PlanActualOut, dependencies=[Depends(_view)])
def get_plan_actual(
    year: int | None = Query(default=None, ge=2000, le=2100), db: Session = Depends(get_db)
) -> PlanActualOut:
    return _out(db, year if year is not None else svc.current_fiscal_year(db))


@router.post("", response_model=PlanActualOut, status_code=201)
def create_budget(
    body: svc.BudgetIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> PlanActualOut:
    svc.create(db, body, principal.actor)
    _commit(db)
    return _out(db, body.fiscal_year)


@router.put("/settings", response_model=PlanActualOut)
def save_settings(
    body: svc.BudgetSettingsIn,
    year: int | None = Query(default=None, ge=2000, le=2100),
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> PlanActualOut:
    svc.save_settings(db, body, principal.actor)
    _commit(db)
    return _out(db, year if year is not None else svc.current_fiscal_year(db))


@router.put("/{budget_id}", response_model=PlanActualOut)
def update_budget(
    budget_id: uuid.UUID, body: svc.BudgetUpdate, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> PlanActualOut:
    b = _budget(db, budget_id)
    svc.update(db, b, body, principal.actor)
    _commit(db)
    return _out(db, b.fiscal_year)


@router.delete("/{budget_id}", response_model=PlanActualOut)
def delete_budget(
    budget_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> PlanActualOut:
    b = _budget(db, budget_id)
    year = b.fiscal_year
    svc.delete(db, b, version, principal.actor)
    _commit(db)
    return _out(db, year)


class CopyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_year: int
    target_year: int


class CopyOut(PlanActualOut):
    copied: int


@router.post("/copy", response_model=CopyOut)
def copy_budgets(body: CopyIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)) -> CopyOut:
    n = svc.copy_year(db, body.source_year, body.target_year, principal.actor)
    _commit(db)
    return CopyOut(**_out(db, body.target_year).model_dump(), copied=n)


@router.get("/export")
def export_plan_actual(
    format: Literal["pdf", "csv", "xlsx"],  # noqa: A002
    year: int = Query(ge=2000, le=2100),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    pa = svc.plan_actual(db, year)
    data = svc.plan_actual_csv(pa, format) if format != "pdf" else pdf.plan_actual_pdf(pa, pdf.org_header(db))
    return _file(db, principal, "plan_actual", format, data, f"Plan-Ist_{year}", {"year": year})


class ImpactOut(BaseModel):
    budget_id: uuid.UUID
    label: str
    plan: Decimal
    actual: Decimal
    after: Decimal
    status: str
    percent: int | None


@router.post("/impact", response_model=list[ImpactOut], dependencies=[Depends(_write)])
def budget_impact(body: svc.ImpactIn, db: Session = Depends(get_db)) -> list[ImpactOut]:
    tx = db.get(AccountTransaction, body.transaction_id)
    if tx is None:
        raise not_found("Umsatz nicht gefunden.")
    return [
        ImpactOut(
            budget_id=i.budget.id,
            label=i.label,
            plan=i.plan,
            actual=i.actual,
            after=i.after,
            status=i.status,
            percent=i.percent,
        )
        for i in svc.impact(db, tx, body.lines)
    ]


# ----------------------------------------------------------------------- Kontenzuordnung und Steuerberatung

tax_router = APIRouter(prefix="/accounting/tax-export", tags=["Steuerberatung"])


class MappingTypeOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    category: str
    direction: str
    active: bool
    tax_account: str | None
    version: int


class MappingAccountOut(BaseModel):
    id: uuid.UUID
    short_code: str
    name: str
    kind: str
    active: bool
    tax_account: str | None
    version: int


class MappingOut(BaseModel):
    types: list[MappingTypeOut]
    accounts: list[MappingAccountOut]


def _mapping(db: Session) -> MappingOut:
    mp = tax.mapping(db)
    return MappingOut(
        types=[
            MappingTypeOut(
                id=x.obj.id,
                code=x.obj.code,
                name=x.obj.name,
                category=f"{x.category.code} {x.category.name}",
                direction=x.obj.direction,
                active=x.obj.active,
                tax_account=x.obj.tax_account,
                version=x.obj.version,
            )
            for x in mp.types
        ],
        accounts=[
            MappingAccountOut(
                id=a.id,
                short_code=a.short_code,
                name=a.name,
                kind=a.kind,
                active=a.active,
                tax_account=a.tax_account,
                version=a.version,
            )
            for a in mp.accounts
        ],
    )


@tax_router.get("/mapping", response_model=MappingOut, dependencies=[Depends(_view)])
def get_mapping(db: Session = Depends(get_db)) -> MappingOut:
    return _mapping(db)


@tax_router.put("/mapping", response_model=MappingOut)
def save_mapping(
    body: tax.MappingIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> MappingOut:
    tax.save_mapping(db, body, principal.actor)
    _commit(db)
    return _mapping(db)


class TaxStatusOut(BaseModel):
    date_from: date
    date_to: date
    split_count: int
    transfer_count: int
    open_count: int
    closed: bool
    provisional: bool
    missing_types: list[str]
    missing_accounts: list[str]
    income: Decimal
    expense: Decimal
    transfer: Decimal
    hints: list[str]


@tax_router.get("/status", response_model=TaxStatusOut, dependencies=[Depends(_view)])
def get_tax_status(date_from: date, date_to: date, db: Session = Depends(get_db)) -> TaxStatusOut:
    ex = tax.build(db, date_from, date_to)
    return TaxStatusOut(
        date_from=ex.date_from,
        date_to=ex.date_to,
        split_count=ex.split_count,
        transfer_count=ex.transfer_count,
        open_count=ex.open_count,
        closed=ex.closed,
        provisional=ex.provisional,
        missing_types=ex.missing_types,
        missing_accounts=ex.missing_accounts,
        income=ex.totals["income"],
        expense=ex.totals["expense"],
        transfer=ex.totals["transfer"],
        hints=tax.hint_lines(ex),
    )


@tax_router.get("/export")
def export_tax(
    format: Literal["csv", "xlsx"],  # noqa: A002
    date_from: date,
    date_to: date,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    ex = tax.build(db, date_from, date_to)
    name = f"Steuerberatung_{date_from:%Y%m%d}-{date_to:%Y%m%d}"
    details = {"date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "provisional": ex.provisional}
    return _file(db, principal, "tax_export", format, tax.to_file(ex, format), name, details)
