"""Budgets und Plan-Ist (Phase 0.7.6, V-A-03, Entscheidungen BU-1 bis BU-5).

- Ein Budget ist ein Planbetrag je Geschäftsjahr und Richtung (Einnahme oder Ausgabe) für eine Kosten-/Erlösart, eine
  Verwendung (mit ihrer Art), ein Projekt oder eine Kombination (BU-1, BU-2).
- Das Ist wird nie gespeichert: Es ist die Summe der zugeordneten Teilpositionen im Geschäftsjahr nach Buchungstag,
  ohne Umbuchungen und Stornos, wie in den Auswertungen (BU-4). Der festgeschriebene Anteil steht getrennt.
- Eine Teilposition zählt für jedes Budget, dessen gesetzte Merkmale sie trägt; Budgets können sich also überschneiden
  (z. B. Art „Verpflegung“ und Projekt „Sommerfest“ × Art „Verpflegung“).
- Warnung nur bei Ausgaben: ab der Warnschwelle (Voreinstellung 90 %) und über 100 % des Plans (BU-3); nie eine Sperre.
- Förderprojekte behalten ihr Gesamtbudget über die Laufzeit; es wird neben dem Jahresbudget gezeigt (BU-5).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.models import (
    AccountTransaction,
    Booking,
    BookingSplit,
    Budget,
    ClassCategory,
    ClassPurpose,
    ClassType,
    Project,
    Setting,
)
from app.services import accounting, audit, periods, reports
from app.services.audit import Actor

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")
SETTINGS_KEY = "accounting.budgets"
MAX_BUDGETS_PER_YEAR = 1000
#: Ein Budget lässt sich nur für Geschäftsjahre bis 10 Jahre zurück und 5 Jahre voraus anlegen
YEARS_BACK, YEARS_AHEAD = 10, 5

Direction = Literal["income", "expense"]
Amount = Annotated[Decimal, Field(ge=0, le=Decimal("9999999999.99"), decimal_places=2)]
STATUS_LABELS = {"ok": "im Plan", "warn": "Warnschwelle erreicht", "over": "überschritten"}


# ------------------------------------------------------------------------------------------- Einstellungen


class BudgetSettings(BaseModel):
    #: Warnschwelle in Prozent des Plans (BU-3)
    warn_percent: int = Field(default=90, ge=50, le=100)


class BudgetSettingsIn(BudgetSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_settings(db: Session) -> BudgetSettings:
    row = db.get(Setting, SETTINGS_KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return BudgetSettings.model_validate({k: v for k, v in data.items() if k in BudgetSettings.model_fields})


def settings_version(db: Session) -> int:
    row = db.get(Setting, SETTINGS_KEY)
    return row.version if row else 0


def save_settings(db: Session, body: BudgetSettingsIn, actor: Actor) -> None:
    row = db.get(Setting, SETTINGS_KEY)
    if (row.version if row else 0) != body.version:
        raise conflict()
    old = get_settings(db)
    new = BudgetSettings(warn_percent=body.warn_percent)
    if row is None:
        db.add(Setting(key=SETTINGS_KEY, value=new.model_dump(mode="json"), updated_by=actor.user_id))
    else:
        row.value, row.updated_by = new.model_dump(mode="json"), actor.user_id
    db.flush()
    if old != new:
        audit.record(db, "accounting.budget_settings_changed", actor, details={"warn_percent": new.warn_percent})


# ---------------------------------------------------------------------------------------------- Stammdaten


class BudgetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fiscal_year: int = Field(ge=2000, le=2100)
    direction: Direction
    type_id: uuid.UUID | None = None
    purpose_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    amount: Amount
    note: str | None = Field(default=None, max_length=500)


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Amount
    note: str | None = Field(default=None, max_length=500)
    version: int


def current_fiscal_year(db: Session) -> int:
    return periods.fiscal_year_of(berlin_today(), periods.fiscal_year_start_month(db))


def year_range(db: Session, year: int) -> tuple[date, date]:
    return periods.fiscal_year_range(year, periods.fiscal_year_start_month(db))


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _check_year(db: Session, year: int) -> None:
    now = current_fiscal_year(db)
    if not now - YEARS_BACK <= year <= now + YEARS_AHEAD:
        raise bad_request(
            f"Budgets lassen sich für die Geschäftsjahre {now - YEARS_BACK} bis {now + YEARS_AHEAD} anlegen.",
            {"fiscal_year": "Außerhalb des zulässigen Bereichs"},
        )


def _resolve(db: Session, body: BudgetIn) -> tuple[ClassType | None, ClassPurpose | None, Project | None]:
    purpose = db.get(ClassPurpose, body.purpose_id) if body.purpose_id else None
    if body.purpose_id and purpose is None:
        raise bad_request("Die Verwendung gibt es nicht.", {"purpose_id": "Unbekannt"})
    type_id = body.type_id or (purpose.type_id if purpose else None)
    if purpose and type_id != purpose.type_id:
        raise bad_request(
            "Die Verwendung gehört zu einer anderen Kosten-/Erlösart.", {"purpose_id": "Passt nicht zur Art"}
        )
    ctype = db.get(ClassType, type_id) if type_id else None
    if type_id and ctype is None:
        raise bad_request("Die Kosten-/Erlösart gibt es nicht.", {"type_id": "Unbekannt"})
    project = db.get(Project, body.project_id) if body.project_id else None
    if body.project_id and project is None:
        raise bad_request("Das Projekt gibt es nicht.", {"project_id": "Unbekannt"})
    if ctype is None and project is None:
        raise bad_request(
            "Bitte eine Kosten-/Erlösart, eine Verwendung oder ein Projekt wählen.",
            {"type_id": "Art, Verwendung oder Projekt wählen"},
        )
    if ctype is not None and ctype.direction not in ("both", body.direction):
        raise bad_request(
            "Die Kosten-/Erlösart passt nicht zur Richtung des Budgets.",
            {"direction": "Passt nicht zur Art"},
        )
    return ctype, purpose, project


def _unique_guard(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if "uq_budgets_target" in str(exc.orig):
            raise bad_request(
                "Für diese Kombination gibt es im Geschäftsjahr schon ein Budget.", {"type_id": "Bereits geplant"}
            ) from None
        raise


def create(db: Session, body: BudgetIn, actor: Actor) -> Budget:
    _check_year(db, body.fiscal_year)
    ctype, purpose, project = _resolve(db, body)
    count = db.scalar(select(func.count()).select_from(Budget).where(Budget.fiscal_year == body.fiscal_year)) or 0
    if count >= MAX_BUDGETS_PER_YEAR:
        raise bad_request(f"Je Geschäftsjahr sind höchstens {MAX_BUDGETS_PER_YEAR} Budgets möglich.")
    b = Budget(
        fiscal_year=body.fiscal_year,
        direction=body.direction,
        type_id=ctype.id if ctype else None,
        purpose_id=purpose.id if purpose else None,
        project_id=project.id if project else None,
        amount=body.amount,
        note=_clean(body.note),
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    db.add(b)
    _unique_guard(db)
    audit.record(
        db,
        "accounting.budget_created",
        actor,
        object_type="budget",
        object_id=str(b.id),
        details={"fiscal_year": b.fiscal_year, "direction": b.direction, "amount": str(b.amount)},
    )
    return b


def update(db: Session, b: Budget, body: BudgetUpdate, actor: Actor) -> Budget:
    if b.version != body.version:
        raise conflict()
    old = b.amount
    b.amount, b.note, b.updated_by = body.amount, _clean(body.note), actor.user_id
    db.flush()
    audit.record(
        db,
        "accounting.budget_changed",
        actor,
        object_type="budget",
        object_id=str(b.id),
        details={"fiscal_year": b.fiscal_year, "old": str(old), "new": str(b.amount)},
    )
    return b


def delete(db: Session, b: Budget, version: int, actor: Actor) -> None:
    if b.version != version:
        raise conflict()
    audit.record(
        db,
        "accounting.budget_deleted",
        actor,
        object_type="budget",
        object_id=str(b.id),
        details={"fiscal_year": b.fiscal_year, "amount": str(b.amount)},
    )
    db.delete(b)
    db.flush()


def copy_year(db: Session, source: int, target: int, actor: Actor) -> int:
    """Budgets eines Geschäftsjahres in ein anderes übernehmen; vorhandene Kombinationen bleiben unberührt."""
    if source == target:
        raise bad_request("Quell- und Zieljahr sind gleich.", {"source_year": "Anderes Jahr wählen"})
    _check_year(db, target)
    existing = {
        (b.direction, b.type_id, b.purpose_id, b.project_id)
        for b in db.scalars(select(Budget).where(Budget.fiscal_year == target))
    }
    n = 0
    for b in db.scalars(select(Budget).where(Budget.fiscal_year == source)):
        key = (b.direction, b.type_id, b.purpose_id, b.project_id)
        if key in existing:
            continue
        db.add(
            Budget(
                fiscal_year=target,
                direction=b.direction,
                type_id=b.type_id,
                purpose_id=b.purpose_id,
                project_id=b.project_id,
                amount=b.amount,
                note=b.note,
                created_by=actor.user_id,
                updated_by=actor.user_id,
            )
        )
        n += 1
    if len(existing) + n > MAX_BUDGETS_PER_YEAR:
        raise bad_request(f"Je Geschäftsjahr sind höchstens {MAX_BUDGETS_PER_YEAR} Budgets möglich.")
    db.flush()
    audit.record(
        db, "accounting.budgets_copied", actor, details={"source_year": source, "target_year": target, "count": n}
    )
    return n


# --------------------------------------------------------------------------------------------------- Ist


def _actual(
    db: Session,
    b: Budget,
    date_from: date,
    date_to: date,
    *,
    finalized_only: bool = False,
    exclude_tx: uuid.UUID | None = None,
) -> Decimal:
    f = reports.ReportFilter(
        date_from=date_from,
        date_to=date_to,
        direction=b.direction,
        type_id=b.type_id,
        purpose_id=b.purpose_id,
        project_id=b.project_id,
    )
    sign = 1 if b.direction == "income" else -1
    stmt = reports._split_stmt(f, func.coalesce(func.sum(BookingSplit.amount * sign), 0))
    if finalized_only:
        stmt = stmt.where(Booking.finalized_at.is_not(None))
    if exclude_tx:
        stmt = stmt.where(AccountTransaction.id != exclude_tx)
    return reports.money(db.scalar(stmt))


def _funding_spent(db: Session, project_id: uuid.UUID) -> Decimal:
    """Ausgaben eines Förderprojekts über alle Zeiträume (für das Restbudget der Förderung, BU-5)."""
    stmt = (
        select(func.coalesce(func.sum(-BookingSplit.amount), 0))
        .join(Booking, and_(Booking.id == BookingSplit.booking_id, Booking.superseded_at.is_(None)))
        .join(AccountTransaction, AccountTransaction.id == Booking.transaction_id)
        .where(~accounting.neutral_expr(), BookingSplit.project_id == project_id, BookingSplit.amount < 0)
    )
    return reports.money(db.scalar(stmt))


def status_of(direction: str, plan: Decimal, actual: Decimal, warn_percent: int) -> str:
    if direction != "expense":
        return "ok"
    if actual > plan:
        return "over"
    if actual > 0 and actual * HUNDRED >= plan * warn_percent:
        return "warn"
    return "ok"


def percent(plan: Decimal, actual: Decimal) -> int | None:
    if plan <= 0:
        return None
    return int((actual * HUNDRED / plan).to_integral_value(rounding="ROUND_FLOOR"))


@dataclass
class BudgetRow:
    budget: Budget
    label: str
    category: str | None
    category_code: str
    type_label: str | None
    purpose_label: str | None
    project_label: str | None
    plan: Decimal
    actual: Decimal
    finalized: Decimal
    status: str
    funding_budget: Decimal | None = None
    funding_spent: Decimal | None = None

    @property
    def rest(self) -> Decimal:
        return self.plan - self.actual

    @property
    def percent(self) -> int | None:
        return percent(self.plan, self.actual)


@dataclass
class Totals:
    plan_income: Decimal = ZERO
    plan_expense: Decimal = ZERO
    actual_income: Decimal = ZERO
    actual_expense: Decimal = ZERO

    @property
    def plan_result(self) -> Decimal:
        return self.plan_income - self.plan_expense

    @property
    def actual_result(self) -> Decimal:
        return self.actual_income - self.actual_expense


@dataclass
class PlanActual:
    year: int
    date_from: date
    date_to: date
    warn_percent: int
    rows: list[BudgetRow]
    totals: Totals
    #: tatsächliche Einnahmen und Ausgaben des Geschäftsjahres insgesamt (alle Teilpositionen)
    year_income: Decimal
    year_expense: Decimal
    overlaps: bool
    closed: bool
    created: str = ""
    counts: dict[str, int] = field(default_factory=dict)


def _labels(db: Session, b: Budget) -> tuple[str, str | None, str, str | None, str | None, str | None]:
    ctype = db.get(ClassType, b.type_id) if b.type_id else None
    cat = db.get(ClassCategory, ctype.category_id) if ctype else None
    purpose = db.get(ClassPurpose, b.purpose_id) if b.purpose_id else None
    prj = db.get(Project, b.project_id) if b.project_id else None
    type_label = f"{ctype.code} {ctype.name}" if ctype else None
    purpose_label = f"{purpose.code} {purpose.name}" if purpose else None
    project_label = f"{prj.code} {prj.name}" if prj else None
    parts = [p for p in (project_label and f"Projekt {project_label}", purpose_label or type_label) if p]
    return (
        " × ".join(parts),
        f"{cat.code} {cat.name}" if cat else None,
        cat.code if cat else "~",
        type_label,
        purpose_label,
        project_label,
    )


def _overlaps(budgets: list[Budget]) -> bool:
    """True, wenn eine Teilposition für zwei Budgets derselben Richtung zählen kann (z. B. Art und Projekt × Art)."""

    def covers(a: Budget, b: Budget) -> bool:
        return all(x is None or x == y for x, y in ((a.type_id, b.type_id), (a.purpose_id, b.purpose_id)))

    for i, a in enumerate(budgets):
        for b in budgets[i + 1 :]:
            if a.direction != b.direction:
                continue
            dims_compatible = all(
                x is None or y is None or x == y
                for x, y in ((a.type_id, b.type_id), (a.purpose_id, b.purpose_id), (a.project_id, b.project_id))
            )
            if dims_compatible and (covers(a, b) or covers(b, a) or a.project_id is None or b.project_id is None):
                return True
    return False


def plan_actual(db: Session, year: int) -> PlanActual:
    a, b_ = year_range(db, year)
    settings = get_settings(db)
    budgets = list(db.scalars(select(Budget).where(Budget.fiscal_year == year)))
    rows: list[BudgetRow] = []
    totals = Totals()
    funding: dict[uuid.UUID, Decimal] = {}
    for b in budgets:
        label, cat, cat_code, tl, pl, prl = _labels(db, b)
        actual = _actual(db, b, a, b_)
        row = BudgetRow(
            budget=b,
            label=label,
            category=cat,
            category_code=cat_code,
            type_label=tl,
            purpose_label=pl,
            project_label=prl,
            plan=reports.money(b.amount),
            actual=actual,
            finalized=_actual(db, b, a, b_, finalized_only=True),
            status=status_of(b.direction, reports.money(b.amount), actual, settings.warn_percent),
        )
        prj = db.get(Project, b.project_id) if b.project_id else None
        if prj is not None and prj.is_funding and prj.budget is not None:
            if prj.id not in funding:
                funding[prj.id] = _funding_spent(db, prj.id)
            row.funding_budget, row.funding_spent = reports.money(prj.budget), funding[prj.id]
        rows.append(row)
        if b.direction == "income":
            totals.plan_income += row.plan
            totals.actual_income += row.actual
        else:
            totals.plan_expense += row.plan
            totals.actual_expense += row.actual
    rows.sort(
        key=lambda r: (
            r.budget.direction != "income",
            r.category_code,
            r.type_label or "~",
            r.purpose_label or "",
            r.project_label or "",
        )
    )
    f = reports.ReportFilter(date_from=a, date_to=b_)
    year_income = reports.money(db.scalar(reports._split_stmt(f, reports._income(BookingSplit.amount))))
    year_expense = reports.money(db.scalar(reports._split_stmt(f, reports._expense(BookingSplit.amount))))
    counts = {s: sum(1 for r in rows if r.status == s and r.budget.direction == "expense") for s in ("warn", "over")}
    return PlanActual(
        year=year,
        date_from=a,
        date_to=b_,
        warn_percent=settings.warn_percent,
        rows=rows,
        totals=totals,
        year_income=year_income,
        year_expense=year_expense,
        overlaps=_overlaps(budgets),
        closed=reports.fiscal_year_lock(db, year) is not None,
        created=reports.created_label(),
        counts=counts,
    )


# -------------------------------------------------------------------------------- Hinweis beim Zuordnen


class ImpactLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type_id: uuid.UUID
    purpose_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    amount: Decimal = Field(ge=Decimal("-9999999999.99"), le=Decimal("9999999999.99"), decimal_places=2)


class ImpactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    lines: list[ImpactLine] = Field(max_length=200)


@dataclass
class Impact:
    budget: Budget
    label: str
    plan: Decimal
    actual: Decimal
    after: Decimal
    status: str
    percent: int | None


def _matches(b: Budget, line: ImpactLine) -> bool:
    return all(
        x is None or x == y
        for x, y in ((b.type_id, line.type_id), (b.purpose_id, line.purpose_id), (b.project_id, line.project_id))
    )


def impact(db: Session, tx: AccountTransaction, lines: list[ImpactLine]) -> list[Impact]:
    """Ausgabenbudgets, die mit dieser Aufteilung die Warnschwelle erreichen oder überschritten werden (BU-3).

    Die bisherige Zuordnung desselben Umsatzes zählt nicht mit, damit eine Änderung nicht doppelt gerechnet wird. Ein
    Hinweis, keine Sperre.
    """
    expense_lines = [ln for ln in lines if ln.amount < 0]
    if not expense_lines:
        return []
    year = periods.fiscal_year_of(tx.booking_date, periods.fiscal_year_start_month(db))
    a, b_ = year_range(db, year)
    warn = get_settings(db).warn_percent
    out: list[Impact] = []
    for b in db.scalars(select(Budget).where(Budget.fiscal_year == year, Budget.direction == "expense")):
        add = sum((-ln.amount for ln in expense_lines if _matches(b, ln)), ZERO)
        if add == 0:
            continue
        base = _actual(db, b, a, b_, exclude_tx=tx.id)
        after = base + add
        plan = reports.money(b.amount)
        st = status_of("expense", plan, after, warn)
        if st != "ok":
            out.append(Impact(b, _labels(db, b)[0], plan, base, after, st, percent(plan, after)))
    out.sort(key=lambda i: (i.status != "over", i.label))
    return out


def attention_count(db: Session, year: int | None = None) -> tuple[int, int, int]:
    """(Anzahl Ausgabenbudgets an der Warnschwelle, überschritten, Budgets insgesamt) im Geschäftsjahr."""
    year = year if year is not None else current_fiscal_year(db)
    budgets = list(db.scalars(select(Budget).where(Budget.fiscal_year == year)))
    if not budgets:
        return 0, 0, 0
    a, b_ = year_range(db, year)
    warn_n = over_n = 0
    warn = get_settings(db).warn_percent
    for b in budgets:
        if b.direction != "expense":
            continue
        st = status_of("expense", reports.money(b.amount), _actual(db, b, a, b_), warn)
        warn_n += st == "warn"
        over_n += st == "over"
    return warn_n, over_n, len(budgets)


# ------------------------------------------------------------------------------------------------- Export


@dataclass
class CategorySum:
    direction: str
    category: str
    plan: Decimal
    actual: Decimal
    finalized: Decimal
    count: int


NO_CATEGORY = "Projekte ohne Kosten-/Erlösart"


def category_sums(pa: PlanActual) -> list[CategorySum]:
    """Summe der Budgets je Richtung und Kategorie (BU-1: „Die Kategorie zeigt die Summe ihrer Arten“)."""
    out: dict[tuple[str, str], CategorySum] = {}
    for r in pa.rows:
        key = (r.budget.direction, r.category or NO_CATEGORY)
        cs = out.setdefault(key, CategorySum(key[0], key[1], ZERO, ZERO, ZERO, 0))
        cs.plan += r.plan
        cs.actual += r.actual
        cs.finalized += r.finalized
        cs.count += 1
    return list(out.values())


def plan_actual_csv(pa: PlanActual, fmt: str = "csv") -> bytes:
    m = reports.fmt_money
    head = [
        "Richtung",
        "Kategorie",
        "Kosten-/Erlösart",
        "Verwendung",
        "Projekt",
        "Plan",
        "Ist",
        "davon festgeschrieben",
        "Rest",
        "Prozent",
        "Stand",
        "Förderbudget gesamt",
        "Förderausgaben gesamt",
        "Bemerkung",
    ]
    rows = [
        [
            "Einnahme" if r.budget.direction == "income" else "Ausgabe",
            r.category or "",
            r.type_label or "",
            r.purpose_label or "",
            r.project_label or "",
            m(r.plan),
            m(r.actual),
            m(r.finalized),
            m(r.rest),
            "" if r.percent is None else str(r.percent),
            STATUS_LABELS[r.status] if r.budget.direction == "expense" else "",
            m(r.funding_budget) if r.funding_budget is not None else "",
            m(r.funding_spent) if r.funding_spent is not None else "",
            r.budget.note or "",
        ]
        for r in pa.rows
    ]
    sums = category_sums(pa)
    if sums:
        rows.append([])
    for cs in sums:
        rows.append(
            [
                "Einnahme" if cs.direction == "income" else "Ausgabe",
                f"Summe {cs.category}",
                "",
                "",
                "",
                m(cs.plan),
                m(cs.actual),
                m(cs.finalized),
                m(cs.plan - cs.actual),
            ]
        )
    t = pa.totals
    rows += [
        [],
        ["Summe Einnahmen", "", "", "", "", m(t.plan_income), m(t.actual_income)],
        ["Summe Ausgaben", "", "", "", "", m(t.plan_expense), m(t.actual_expense)],
        ["Ergebnis", "", "", "", "", m(t.plan_result), m(t.actual_result)],
    ]
    meta = [
        f"Geschäftsjahr {pa.year}: {reports.fmt_date(pa.date_from)} bis {reports.fmt_date(pa.date_to)}",
        "Ist: zugeordnete Teilpositionen nach Buchungstag, ohne Umbuchungen und Stornos; "
        f"Warnschwelle {pa.warn_percent} %",
    ]
    if pa.overlaps:
        meta.append("Hinweis: Budgets überschneiden sich; dieselbe Teilposition zählt dann in mehreren Zeilen.")
    preamble = reports._meta_rows(f"Plan-Ist {pa.year}", meta, pa.created)
    return reports.table_file(fmt, head, rows, preamble, sheet="Plan-Ist")
