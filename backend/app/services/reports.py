"""Auswertungen der Buchhaltung (Phase 0.5.3, V-A-01, V-A-02, V-D-02, V-K-05, AT-09, AT-11).

Grundlage aller Summen sind ausschließlich die **Teilpositionen** der aktiven Buchungen (kein Doppelzählen, V-K-03).
Nicht zugeordnete Restbeträge erscheinen getrennt, Umbuchungen und Stornos sind neutral und nicht enthalten. Das
Datumsfeld ist stets der **Buchungstag** des Umsatzes (Zuflussprinzip der Einnahmen-/Ausgabenrechnung).

Die **interne Umsatzübersicht** je Konto zeigt alle Umsätze mit laufendem Saldo; sie ist kein Bank-Original und
weist auf unbekannte Anfangssalden, Lücken in den Kontoauszügen und abweichende Bank-Salden hin. Der **Kassenbericht**
ist die Umsatzübersicht einer Barkasse mit Belegnummern und Unterschriftszeilen (P-14). Der **Export für die
Kassenprüfung** setzt den Jahresabschluss voraus (P-7) und enthält die unveränderlichen Buchungsreferenzen (P-12).
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.core.time import berlin_today, to_berlin, utcnow
from app.domain import wiso_csv
from app.models import (
    AccountTransaction,
    Booking,
    BookingSplit,
    ClassCategory,
    ClassPurpose,
    ClassType,
    Document,
    DocumentLink,
    FinanceAccount,
    PeriodLock,
    Project,
    StatementImport,
)
from app.services import accounting, finance, periods, receipts

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
#: Höchstzahl Zeilen beim Aufklappen bis zur Teilposition
DRILL_LIMIT = 500
#: Höchstzeitraum einer Auswertung (Schutz vor versehentlich riesigen Abfragen)
MAX_DAYS = 3660

DATE_BASIS = "Buchungstag des Umsatzes (Zuflussprinzip)"
REPORT_BASIS = (
    "Teilpositionen der aktiven Buchungen; nicht zugeordnete Restbeträge getrennt; Umbuchungen und Stornos neutral, "
    "nicht enthalten"
)
STATUS_LABELS = {"open": "offen", "partial": "teilweise", "complete": "vollständig", "finalized": "festgeschrieben"}
RECEIPT_LABELS = {"present": "vorhanden", "missing": "fehlt", "not_needed": "nicht nötig"}


def money(v: Decimal | int | float | None) -> Decimal:
    return Decimal(v or 0).quantize(CENT)


def fmt_money(v: Decimal | None) -> str:
    """Deutsches Zahlenformat ohne Tausenderpunkt (für CSV und Tabellen)."""
    if v is None:
        return ""
    return f"{money(v):.2f}".replace(".", ",")


def fmt_date(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def created_label(now: datetime | None = None) -> str:
    return to_berlin(now or utcnow()).strftime("%d.%m.%Y %H:%M")


def _check_range(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise bad_request("Das Enddatum liegt vor dem Anfangsdatum.", {"date_to": "Nach dem Anfangsdatum wählen"})
    if (date_to - date_from).days > MAX_DAYS:
        raise bad_request("Der Zeitraum darf höchstens zehn Jahre umfassen.", {"date_to": "Zeitraum zu lang"})


# --------------------------------------------------------------------------------------------- Filter


@dataclass
class ReportFilter:
    date_from: date
    date_to: date
    account_id: uuid.UUID | None = None
    #: income | expense (Vorzeichen der Teilposition bzw. des Restbetrags)
    direction: str | None = None
    category_id: uuid.UUID | None = None
    type_id: uuid.UUID | None = None
    purpose_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    sphere: str | None = None
    #: open | partial | complete | finalized
    status: str | None = None
    #: present | missing | not_needed
    receipt: str | None = None

    @property
    def classified(self) -> bool:
        """Filter auf Klassifikation: nicht zugeordnete Beträge passen nie."""
        return any((self.category_id, self.type_id, self.purpose_id, self.project_id, self.sphere))

    def describe(self, db: Session) -> list[str]:
        out = [f"Zeitraum: {fmt_date(self.date_from)} bis {fmt_date(self.date_to)}"]
        if self.account_id:
            acc = db.get(FinanceAccount, self.account_id)
            out.append(f"Konto: {acc.name if acc else '?'}")
        if self.direction:
            out.append("Richtung: " + ("Einnahmen" if self.direction == "income" else "Ausgaben"))
        for label, model, value in (
            ("Kategorie", ClassCategory, self.category_id),
            ("Kosten-/Erlösart", ClassType, self.type_id),
            ("Verwendung", ClassPurpose, self.purpose_id),
            ("Projekt", Project, self.project_id),
        ):
            if value:
                obj: Any = db.get(model, value)
                out.append(f"{label}: {obj.code} {obj.name}" if obj else f"{label}: ?")
        if self.sphere:
            out.append("Bereich: " + accounting.SPHERE_LABELS.get(self.sphere, self.sphere))
        if self.status:
            out.append("Buchungsstatus: " + STATUS_LABELS.get(self.status, self.status))
        if self.receipt:
            out.append("Belegstatus: " + RECEIPT_LABELS.get(self.receipt, self.receipt))
        return out


def _tx_conds(f: ReportFilter) -> list:  # noqa: ANN401
    conds = [AccountTransaction.booking_date >= f.date_from, AccountTransaction.booking_date <= f.date_to]
    if f.account_id:
        conds.append(AccountTransaction.account_id == f.account_id)
    if f.status:
        conds.append(accounting.status_expr() == f.status)
    if f.receipt:
        conds.append(receipts.receipt_expr() == f.receipt)
    return conds


def _split_stmt(f: ReportFilter, *cols: Any) -> Select:  # noqa: ANN401
    stmt = (
        select(*cols)
        .select_from(BookingSplit)
        .join(Booking, and_(Booking.id == BookingSplit.booking_id, Booking.superseded_at.is_(None)))
        .join(AccountTransaction, AccountTransaction.id == Booking.transaction_id)
        .where(~accounting.neutral_expr(), *_tx_conds(f))
    )
    if f.direction == "income":
        stmt = stmt.where(BookingSplit.amount > 0)
    elif f.direction == "expense":
        stmt = stmt.where(BookingSplit.amount < 0)
    for col, value in (
        (BookingSplit.category_id, f.category_id),
        (BookingSplit.type_id, f.type_id),
        (BookingSplit.purpose_id, f.purpose_id),
        (BookingSplit.project_id, f.project_id),
        (BookingSplit.sphere, f.sphere),
    ):
        if value:
            stmt = stmt.where(col == value)
    return stmt


def _rest_expr():  # noqa: ANN202 – nicht zugeordneter Rest eines Umsatzes
    split_sum = (
        select(func.coalesce(func.sum(BookingSplit.amount), 0))
        .join(Booking, Booking.id == BookingSplit.booking_id)
        .where(Booking.transaction_id == AccountTransaction.id, Booking.superseded_at.is_(None))
        .correlate(AccountTransaction)
        .scalar_subquery()
    )
    return AccountTransaction.amount - split_sum


def _rest_stmt(f: ReportFilter, *cols: Any) -> Select:  # noqa: ANN401
    rest = _rest_expr()
    stmt = (
        select(*cols)
        .select_from(AccountTransaction)
        .outerjoin(Booking, accounting.active_join())
        .where(~accounting.neutral_expr(), rest != 0, *_tx_conds(f))
    )
    if f.direction == "income":
        stmt = stmt.where(rest > 0)
    elif f.direction == "expense":
        stmt = stmt.where(rest < 0)
    return stmt


def _income(col: Any):  # noqa: ANN202,ANN401
    return func.coalesce(func.sum(case((col > 0, col), else_=0)), 0)


def _expense(col: Any):  # noqa: ANN202,ANN401 – als positive Zahl
    return func.coalesce(func.sum(case((col < 0, -col), else_=0)), 0)


# ------------------------------------------------------------------------------------- Auswertung V-A-01


@dataclass
class Sums:
    income: Decimal = ZERO
    expense: Decimal = ZERO
    count: int = 0

    @property
    def balance(self) -> Decimal:
        return self.income - self.expense

    def add(self, other: Sums) -> None:
        self.income += other.income
        self.expense += other.expense
        self.count += other.count


@dataclass
class Node:
    level: str  # category | type | purpose
    id: uuid.UUID
    code: str
    name: str
    sums: Sums = field(default_factory=Sums)
    children: list[Node] = field(default_factory=list)


@dataclass
class Evaluation:
    filter_lines: list[str]
    nodes: list[Node]
    classified: Sums
    unassigned: Sums
    #: Umbuchungen und Stornos im Zeitraum (neutral, nicht enthalten)
    neutral_count: int
    #: Offene Forderungen zum heutigen Stand (getrennt, nicht in den Summen)
    open_receivables: Decimal
    unassigned_shown: bool
    created: str

    @property
    def total(self) -> Sums:
        t = Sums()
        t.add(self.classified)
        t.add(self.unassigned)
        return t


def _sorted_names(db: Session, model: Any, ids: set[uuid.UUID]) -> dict[uuid.UUID, Any]:  # noqa: ANN401
    if not ids:
        return {}
    return {o.id: o for o in db.scalars(select(model).where(model.id.in_(ids)))}


def evaluation(db: Session, f: ReportFilter) -> Evaluation:
    _check_range(f.date_from, f.date_to)
    rows = db.execute(
        _split_stmt(
            f,
            BookingSplit.category_id,
            BookingSplit.type_id,
            BookingSplit.purpose_id,
            _income(BookingSplit.amount),
            _expense(BookingSplit.amount),
            func.count(BookingSplit.id),
        ).group_by(BookingSplit.category_id, BookingSplit.type_id, BookingSplit.purpose_id)
    ).all()
    cats = _sorted_names(db, ClassCategory, {r[0] for r in rows})
    types = _sorted_names(db, ClassType, {r[1] for r in rows})
    purposes = _sorted_names(db, ClassPurpose, {r[2] for r in rows})
    by_cat: dict[uuid.UUID, Node] = {}
    by_type: dict[uuid.UUID, Node] = {}
    classified = Sums()
    for cat_id, type_id, purpose_id, inc, exp, n in rows:
        s = Sums(money(inc), money(exp), int(n))
        classified.add(s)
        c = cats[cat_id]
        cn = by_cat.setdefault(cat_id, Node("category", cat_id, c.code, c.name))
        cn.sums.add(s)
        t = types[type_id]
        if type_id not in by_type:
            by_type[type_id] = Node("type", type_id, t.code, t.name)
            cn.children.append(by_type[type_id])
        tn = by_type[type_id]
        tn.sums.add(s)
        p = purposes[purpose_id]
        tn.children.append(Node("purpose", purpose_id, p.code, p.name, s))

    def order(model_map: dict[uuid.UUID, Any]):  # noqa: ANN202
        return lambda n: (model_map[n.id].sort_order, n.code)

    nodes = sorted(by_cat.values(), key=order(cats))
    for cn in nodes:
        cn.children.sort(key=order(types))
        for tn in cn.children:
            tn.children.sort(key=order(purposes))

    unassigned = Sums()
    if not f.classified:
        rest = _rest_expr()
        inc, exp, n = db.execute(_rest_stmt(f, _income(rest), _expense(rest), func.count())).one()
        unassigned = Sums(money(inc), money(exp), int(n))
    neutral_count = (
        db.scalar(
            select(func.count())
            .select_from(AccountTransaction)
            .where(
                accounting.neutral_expr(),
                AccountTransaction.booking_date >= f.date_from,
                AccountTransaction.booking_date <= f.date_to,
                *([AccountTransaction.account_id == f.account_id] if f.account_id else []),
            )
        )
        or 0
    )
    open_sum = finance.list_receivables(db, state="open", page_size=1)[2]
    return Evaluation(
        filter_lines=f.describe(db),
        nodes=nodes,
        classified=classified,
        unassigned=unassigned,
        neutral_count=int(neutral_count),
        open_receivables=money(open_sum),
        unassigned_shown=not f.classified,
        created=created_label(),
    )


# ------------------------------------------------------------------------------- Aufklappen bis Teilposition


@dataclass
class DocRef:
    id: uuid.UUID
    label: str
    doc_type: str


@dataclass
class DrillRow:
    transaction_id: uuid.UUID
    booking_date: date
    account_name: str
    text: str
    amount: Decimal
    receipt_number: str | None
    status: str
    split_id: uuid.UUID | None = None
    position: int | None = None
    category: str | None = None
    type: str | None = None
    purpose: str | None = None
    project: str | None = None
    comment: str | None = None
    documents: list[DocRef] = field(default_factory=list)


def tx_text(tx: AccountTransaction) -> str:
    parts = [tx.counterparty_name, tx.purpose or tx.booking_text]
    return " – ".join(p for p in parts if p) or "–"


def documents_of(db: Session, tx_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[DocRef]]:
    """Belege und Kontoauszüge je Umsatz (Originale, V-A-01: von der Teilbuchung zum Beleg)."""
    out: dict[uuid.UUID, list[DocRef]] = {}
    if not tx_ids:
        return out
    rows = db.execute(
        select(DocumentLink.transaction_id, Document)
        .join(Document, Document.id == DocumentLink.document_id)
        .where(DocumentLink.transaction_id.in_(list(tx_ids)), Document.discarded_at.is_(None))
        .order_by(Document.doc_date, Document.created_at)
    ).all()
    for tx_id, doc in rows:
        label = receipts.TYPE_LABELS.get(doc.doc_type, doc.doc_type)
        if doc.number:
            label += f" {doc.number}"
        elif doc.statement_number:
            label += f" Nr. {doc.statement_number}"
        out.setdefault(tx_id, []).append(DocRef(doc.id, label, doc.doc_type))
    return out


def drill(db: Session, f: ReportFilter, *, unassigned: bool = False) -> tuple[list[DrillRow], bool]:
    """Teilpositionen (oder nicht zugeordnete Restbeträge) zu einem Knoten der Auswertung; zweiter Wert: gekürzt."""
    _check_range(f.date_from, f.date_to)
    status = accounting.status_expr()
    if unassigned:
        if f.classified:
            return [], False
        rest = _rest_expr()
        q = (
            _rest_stmt(f, AccountTransaction, Booking, FinanceAccount.name, rest, status)
            .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
            .order_by(AccountTransaction.booking_date, AccountTransaction.created_at)
            .limit(DRILL_LIMIT + 1)
        )
        raw = db.execute(q).all()
        rows = [
            DrillRow(tx.id, tx.booking_date, acc, tx_text(tx), money(r), b.receipt_number if b else None, st)
            for tx, b, acc, r, st in raw[:DRILL_LIMIT]
        ]
    else:
        q = (
            _split_stmt(
                f,
                BookingSplit,
                AccountTransaction,
                Booking,
                FinanceAccount.name,
                ClassCategory,
                ClassType,
                ClassPurpose,
                Project,
                status,
            )
            .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
            .join(ClassCategory, ClassCategory.id == BookingSplit.category_id)
            .join(ClassType, ClassType.id == BookingSplit.type_id)
            .join(ClassPurpose, ClassPurpose.id == BookingSplit.purpose_id)
            .outerjoin(Project, Project.id == BookingSplit.project_id)
            .order_by(AccountTransaction.booking_date, AccountTransaction.created_at, BookingSplit.position)
            .limit(DRILL_LIMIT + 1)
        )
        raw = db.execute(q).all()
        rows = [
            DrillRow(
                tx.id,
                tx.booking_date,
                acc,
                tx_text(tx),
                money(s.amount),
                b.receipt_number,
                st,
                split_id=s.id,
                position=s.position,
                category=f"{c.code} {c.name}",
                type=f"{t.code} {t.name}",
                purpose=f"{p.code} {p.name}",
                project=f"{prj.code} {prj.name}" if prj else None,
                comment=s.comment,
            )
            for s, tx, b, acc, c, t, p, prj, st in raw[:DRILL_LIMIT]
        ]
    docs = documents_of(db, list({r.transaction_id for r in rows}))
    for r in rows:
        r.documents = docs.get(r.transaction_id, [])
    return rows, len(raw) > DRILL_LIMIT


# ---------------------------------------------------------------------------------- Jahresübersicht V-A-02


@dataclass
class YearLine:
    key: str  # Kategorie-ID oder "unassigned"
    label: str
    direction: str
    months: list[Decimal]

    @property
    def total(self) -> Decimal:
        return sum(self.months, ZERO)


@dataclass
class YearOverview:
    year: int
    date_from: date
    date_to: date
    months: list[date]
    income: list[YearLine]
    expense: list[YearLine]
    income_total: list[Decimal]
    expense_total: list[Decimal]
    filter_lines: list[str]
    created: str

    @property
    def balance(self) -> list[Decimal]:
        return [i - e for i, e in zip(self.income_total, self.expense_total, strict=True)]


def fiscal_years(db: Session) -> list[tuple[int, date, date, bool]]:
    """Geschäftsjahre mit Umsätzen (und das laufende) mit Abschlussstand."""
    start_month = periods.fiscal_year_start_month(db)
    first = db.scalar(select(func.min(AccountTransaction.booking_date)))
    today = berlin_today()
    years = range(periods.fiscal_year_of(first or today, start_month), periods.fiscal_year_of(today, start_month) + 1)
    out = []
    for y in reversed(list(years)):
        a, b = periods.fiscal_year_range(y, start_month)
        out.append((y, a, b, fiscal_year_lock(db, y) is not None))
    return out


def year_overview(db: Session, year: int, account_id: uuid.UUID | None = None) -> YearOverview:
    start_month = periods.fiscal_year_start_month(db)
    a, b = periods.fiscal_year_range(year, start_month)
    months = [date(a.year + (a.month - 1 + i) // 12, (a.month - 1 + i) % 12 + 1, 1) for i in range(12)]
    index = {(m.year, m.month): i for i, m in enumerate(months)}
    f = ReportFilter(a, b, account_id=account_id)
    year_col = func.extract("year", AccountTransaction.booking_date)
    month_col = func.extract("month", AccountTransaction.booking_date)
    rows = db.execute(
        _split_stmt(f, BookingSplit.category_id, year_col, month_col, func.sum(BookingSplit.amount)).group_by(
            BookingSplit.category_id, year_col, month_col
        )
    ).all()
    cats = _sorted_names(db, ClassCategory, {r[0] for r in rows})
    lines: dict[tuple[uuid.UUID | str, str], YearLine] = {}
    for cat_id, y, m, amount in rows:
        amount = money(amount)
        direction = "income" if amount > 0 else "expense"
        c = cats[cat_id]
        line = lines.setdefault(
            (cat_id, direction), YearLine(str(cat_id), f"{c.code} {c.name}", direction, [ZERO] * 12)
        )
        line.months[index[(int(y), int(m))]] += abs(amount)
    rest = _rest_expr()
    for y, m, amount in db.execute(_rest_stmt(f, year_col, month_col, rest).order_by(None)).all():
        amount = money(amount)
        direction = "income" if amount > 0 else "expense"
        line = lines.setdefault(
            ("unassigned", direction), YearLine("unassigned", "nicht zugeordnet", direction, [ZERO] * 12)
        )
        line.months[index[(int(y), int(m))]] += abs(amount)

    def sort_key(line: YearLine) -> tuple:
        if line.key == "unassigned":
            return (1, 0, "")
        c = cats[uuid.UUID(line.key)]
        return (0, c.sort_order, c.code)

    income = sorted((x for x in lines.values() if x.direction == "income"), key=sort_key)
    expense = sorted((x for x in lines.values() if x.direction == "expense"), key=sort_key)
    return YearOverview(
        year=year,
        date_from=a,
        date_to=b,
        months=months,
        income=income,
        expense=expense,
        income_total=[sum((x.months[i] for x in income), ZERO) for i in range(12)],
        expense_total=[sum((x.months[i] for x in expense), ZERO) for i in range(12)],
        filter_lines=f.describe(db),
        created=created_label(),
    )


# ------------------------------------------------------------------------------------- fehlende Belege


@dataclass
class MissingRow:
    transaction_id: uuid.UUID
    booking_date: date
    account_name: str
    text: str
    amount: Decimal
    status: str


def missing_receipts(db: Session, f: ReportFilter) -> list[MissingRow]:
    _check_range(f.date_from, f.date_to)
    f.receipt = "missing"
    stmt = (
        select(AccountTransaction, FinanceAccount.name, accounting.status_expr())
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .outerjoin(Booking, accounting.active_join())
        .where(*_tx_conds(f))
    )
    if f.direction == "income":
        stmt = stmt.where(AccountTransaction.amount > 0)
    elif f.direction == "expense":
        stmt = stmt.where(AccountTransaction.amount < 0)
    rows = db.execute(stmt.order_by(AccountTransaction.booking_date, AccountTransaction.created_at)).all()
    return [MissingRow(tx.id, tx.booking_date, acc, tx_text(tx), money(tx.amount), st) for tx, acc, st in rows]


# -------------------------------------------------------------------------- interne Umsatzübersicht V-D-02


@dataclass
class OverviewRow:
    transaction_id: uuid.UUID
    booking_date: date
    value_date: date | None
    text: str
    reference: str | None
    receipt_number: str | None
    amount: Decimal
    balance: Decimal
    neutral: bool


@dataclass
class AccountOverview:
    account: FinanceAccount
    date_from: date
    date_to: date
    #: Beginn der Übersicht (frühestens Anfangsdatum des Kontos)
    effective_from: date
    opening: Decimal | None
    closing: Decimal | None
    income: Decimal
    expense: Decimal
    rows: list[OverviewRow]
    warnings: list[str]
    #: Bank-Salden, die mit dem berechneten Saldo übereinstimmen
    confirmed: list[str]
    created: str


def _covered_ranges(db: Session, account_id: uuid.UUID) -> tuple[list[tuple[date, date]], list[tuple[date, Decimal]]]:
    """Zeiträume übernommener Kontoauszüge und die Schlusssalden laut Bank."""
    ranges: list[tuple[date, date]] = []
    closings: list[tuple[date, Decimal]] = []
    imports = db.scalars(
        select(StatementImport).where(StatementImport.account_id == account_id, StatementImport.applied_at.is_not(None))
    )
    for imp in imports:
        summary = imp.summary or {}
        found = False
        for st in summary.get("statements") or []:
            if st.get("opening_date") and st.get("closing_date"):
                ranges.append((date.fromisoformat(st["opening_date"]), date.fromisoformat(st["closing_date"])))
                found = True
            if st.get("closing_date") and st.get("closing_balance") is not None:
                closings.append((date.fromisoformat(st["closing_date"]), Decimal(str(st["closing_balance"]))))
        if not found and summary.get("period"):
            p = summary["period"]
            ranges.append((date.fromisoformat(p[0]), date.fromisoformat(p[1])))
    return ranges, closings


def _gaps(ranges: list[tuple[date, date]], start: date, end: date) -> list[tuple[date, date]]:
    gaps: list[tuple[date, date]] = []
    cursor = start
    for a, b in sorted(ranges):
        if b < cursor:
            continue
        if a > cursor:
            gaps.append((cursor, min(a - timedelta(days=1), end)))
        cursor = max(cursor, b + timedelta(days=1))
        if cursor > end:
            break
    if cursor <= end:
        gaps.append((cursor, end))
    return [g for g in gaps if g[0] <= g[1] and g[0] <= end]


def account_overview(db: Session, account_id: uuid.UUID, date_from: date, date_to: date) -> AccountOverview:
    _check_range(date_from, date_to)
    acc = db.get(FinanceAccount, account_id)
    if acc is None:
        raise bad_request("Unbekanntes Konto.", {"account_id": "Konto wählen"})
    warnings: list[str] = []
    today = berlin_today()
    eff = max(date_from, acc.opening_date)
    if date_from < acc.opening_date:
        warnings.append(
            f"Anfangssaldo vor dem {fmt_date(acc.opening_date)} unbekannt: Das Konto wird in der Anwendung erst ab "
            f"diesem Tag geführt. Die Übersicht beginnt am {fmt_date(acc.opening_date)}."
        )
    if date_to < acc.opening_date:
        return AccountOverview(
            acc, date_from, date_to, acc.opening_date, None, None, ZERO, ZERO, [], warnings, [], created_label()
        )
    before = db.scalar(
        select(func.coalesce(func.sum(AccountTransaction.amount), 0)).where(
            AccountTransaction.account_id == acc.id, AccountTransaction.booking_date < eff
        )
    )
    opening = money(acc.opening_balance + Decimal(before or 0))
    txs = list(
        db.scalars(
            select(AccountTransaction)
            .where(
                AccountTransaction.account_id == acc.id,
                AccountTransaction.booking_date >= eff,
                AccountTransaction.booking_date <= date_to,
            )
            .order_by(AccountTransaction.booking_date, AccountTransaction.created_at)
        )
    )
    ids = [t.id for t in txs]
    neutral = accounting.neutral_ids(db, ids)
    numbers = (
        dict(
            db.execute(
                select(Booking.transaction_id, Booking.receipt_number).where(
                    Booking.transaction_id.in_(ids), Booking.superseded_at.is_(None)
                )
            ).all()
        )
        if ids
        else {}
    )
    rows: list[OverviewRow] = []
    balance = opening
    income = expense = ZERO
    for t in txs:
        amount = money(t.amount)
        balance += amount
        if amount > 0:
            income += amount
        else:
            expense -= amount
        text = " – ".join(p for p in (t.booking_text, t.counterparty_name, t.purpose) if p) or "–"
        rows.append(
            OverviewRow(
                t.id,
                t.booking_date,
                t.value_date,
                text,
                t.end_to_end_id or t.bank_reference,
                numbers.get(t.id),
                amount,
                balance,
                t.id in neutral,
            )
        )
    confirmed: list[str] = []
    if date_to > today:
        warnings.append(f"Der Zeitraum reicht über heute ({fmt_date(today)}) hinaus; spätere Umsätze fehlen noch.")
    if acc.kind == "bank":
        ranges, closings = _covered_ranges(db, acc.id)
        gaps = _gaps(ranges, eff, min(date_to, today))
        if not ranges:
            warnings.append("Für dieses Konto wurde noch kein Kontoauszug übernommen; Vollständigkeit ungeprüft.")
        elif gaps:
            listed = ", ".join(fmt_date(a) if a == b else f"{fmt_date(a)} bis {fmt_date(b)}" for a, b in gaps[:10])
            more = f" und {len(gaps) - 10} weitere" if len(gaps) > 10 else ""
            warnings.append(f"Kein übernommener Kontoauszug für: {listed}{more}. Dort können Umsätze fehlen.")
        for day, bank in sorted(closings):
            if not (eff <= day <= date_to):
                continue
            ours = money(
                acc.opening_balance
                + Decimal(
                    db.scalar(
                        select(func.coalesce(func.sum(AccountTransaction.amount), 0)).where(
                            AccountTransaction.account_id == acc.id, AccountTransaction.booking_date <= day
                        )
                    )
                    or 0
                )
            )
            if ours == money(bank):
                confirmed.append(f"Saldo zum {fmt_date(day)} stimmt mit dem Kontoauszug überein ({fmt_money(bank)} €).")
            else:
                warnings.append(
                    f"Saldo laut Kontoauszug zum {fmt_date(day)}: {fmt_money(bank)} €, berechnet: {fmt_money(ours)} €."
                )
    return AccountOverview(
        acc, date_from, date_to, eff, opening, balance, income, expense, rows, warnings, confirmed, created_label()
    )


def cash_report(db: Session, account_id: uuid.UUID, date_from: date, date_to: date) -> AccountOverview:
    acc = db.get(FinanceAccount, account_id)
    if acc is None or acc.kind != "cash":
        raise bad_request("Der Kassenbericht ist nur für Barkassen möglich.", {"account_id": "Kasse wählen"})
    return account_overview(db, account_id, date_from, date_to)


# ---------------------------------------------------------------------------- Export für die Kassenprüfung


def fiscal_year_lock(db: Session, year: int) -> PeriodLock | None:
    """Abschluss des Geschäftsjahres: ein Jahresabschluss oder lückenlos abgeschlossene Teilzeiträume (z. B. zwölf
    Monate). Rückgabe ist der zuletzt abgeschlossene der beteiligten Zeiträume, sonst None (P-7)."""
    start_month = periods.fiscal_year_start_month(db)
    a, b = periods.fiscal_year_range(year, start_month)
    locks = list(
        db.scalars(
            select(PeriodLock)
            .where(PeriodLock.reopened_at.is_(None), PeriodLock.date_from <= b, PeriodLock.date_to >= a)
            .order_by(PeriodLock.date_from)
        )
    )
    cursor = a
    for lock in locks:
        if lock.date_from > cursor:
            return None
        cursor = max(cursor, lock.date_to + timedelta(days=1))
    if cursor <= b:
        return None
    return max(locks, key=lambda x: x.closed_at)


@dataclass
class AuditLine:
    account: str
    booking_date: date
    value_date: date | None
    tx_amount: Decimal
    counterparty: str | None
    purpose: str | None
    transaction_id: uuid.UUID
    booking_id: uuid.UUID | None
    receipt_number: str | None
    status: str
    finalized_at: datetime | None
    position: int | None = None
    amount: Decimal | None = None
    category: str | None = None
    type: str | None = None
    purpose_class: str | None = None
    project: str | None = None
    sphere: str | None = None
    comment: str | None = None
    documents: str = ""


@dataclass
class AccountSummary:
    name: str
    opening: Decimal
    income: Decimal
    expense: Decimal
    closing: Decimal


@dataclass
class AuditExport:
    year: int
    date_from: date
    date_to: date
    lock: PeriodLock
    lines: list[AuditLine]
    accounts: list[AccountSummary]
    categories: list[tuple[str, Decimal, Decimal]]
    created: str


def audit_export(db: Session, year: int) -> AuditExport:
    lock = fiscal_year_lock(db, year)
    if lock is None:
        raise bad_request(
            f"Das Geschäftsjahr {year} ist noch nicht abgeschlossen. Der Export für die Kassenprüfung setzt den "
            "Jahresabschluss voraus (Finanzen → Periodenabschluss).",
            {"year": "Geschäftsjahr zuerst abschließen"},
            code="fiscal_year_open",
        )
    a, b = periods.fiscal_year_range(year, periods.fiscal_year_start_month(db))
    txs = db.execute(
        select(AccountTransaction, FinanceAccount, Booking)
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .outerjoin(Booking, accounting.active_join())
        .where(AccountTransaction.booking_date >= a, AccountTransaction.booking_date <= b)
        .order_by(FinanceAccount.short_code, AccountTransaction.booking_date, AccountTransaction.created_at)
    ).all()
    tx_ids = [t.id for t, _, _ in txs]
    by_id = {t.id: t for t, _, _ in txs}
    neutral = {t: accounting.neutral_reason(db, by_id[t]) for t in accounting.neutral_ids(db, tx_ids)}
    booking_ids = [bk.id for _, _, bk in txs if bk is not None]
    splits: dict[uuid.UUID, list[tuple[BookingSplit, ClassCategory, ClassType, ClassPurpose, Project | None]]] = {}
    if booking_ids:
        for s, c, t, p, prj in db.execute(
            select(BookingSplit, ClassCategory, ClassType, ClassPurpose, Project)
            .join(ClassCategory, ClassCategory.id == BookingSplit.category_id)
            .join(ClassType, ClassType.id == BookingSplit.type_id)
            .join(ClassPurpose, ClassPurpose.id == BookingSplit.purpose_id)
            .outerjoin(Project, Project.id == BookingSplit.project_id)
            .where(BookingSplit.booking_id.in_(booking_ids))
            .order_by(BookingSplit.position)
        ).all():
            splits.setdefault(s.booking_id, []).append((s, c, t, p, prj))
    docs = documents_of(db, tx_ids)
    lines: list[AuditLine] = []
    cat_sums: dict[str, list[Decimal]] = {}
    for tx, acc, bk in txs:
        reason = neutral.get(tx.id)
        status = (
            "neutral: " + accounting.NEUTRAL_REASONS.get(reason, reason)
            if reason
            else (
                "festgeschrieben"
                if bk and bk.finalized_at
                else STATUS_LABELS.get(bk.status, bk.status)
                if bk
                else "offen"
            )
        )
        base: dict[str, Any] = dict(
            account=acc.short_code,
            booking_date=tx.booking_date,
            value_date=tx.value_date,
            tx_amount=money(tx.amount),
            counterparty=tx.counterparty_name,
            purpose=tx.purpose or tx.booking_text,
            transaction_id=tx.id,
            booking_id=bk.id if bk else None,
            receipt_number=bk.receipt_number if bk else None,
            status=status,
            finalized_at=bk.finalized_at if bk else None,
            documents="; ".join(d.label for d in docs.get(tx.id, [])),
        )
        parts = splits.get(bk.id, []) if bk else []
        if not parts:
            lines.append(AuditLine(**base))
            continue
        for s, c, t, p, prj_ in parts:
            label = f"{c.code} {c.name}"
            sums = cat_sums.setdefault(label, [ZERO, ZERO])
            if s.amount > 0:
                sums[0] += money(s.amount)
            else:
                sums[1] -= money(s.amount)
            lines.append(
                AuditLine(
                    **base,
                    position=s.position,
                    amount=money(s.amount),
                    category=label,
                    type=f"{t.code} {t.name}",
                    purpose_class=f"{p.code} {p.name}",
                    project=f"{prj_.code} {prj_.name}" if prj_ else None,
                    sphere=accounting.SPHERE_LABELS.get(s.sphere, s.sphere) if s.sphere else None,
                    comment=s.comment,
                )
            )
    accounts: list[AccountSummary] = []
    for acc in db.scalars(select(FinanceAccount).order_by(FinanceAccount.short_code)):
        if acc.opening_date > b:
            continue
        ov = account_overview(db, acc.id, a, b)
        accounts.append(AccountSummary(acc.name, ov.opening or ZERO, ov.income, ov.expense, ov.closing or ZERO))
    categories = [(k, v[0], v[1]) for k, v in sorted(cat_sums.items())]
    return AuditExport(year, a, b, lock, lines, accounts, categories, created_label())


# ------------------------------------------------------------------------------------------------- CSV


_NUMBER = re.compile(r"-?\d+(,\d+)?")


def _cell(v: Any) -> str:  # noqa: ANN401
    """Reine Zahlen (z. B. -20,00) bleiben Zahlen; alles andere mit Schutz vor Formel-Injektion."""
    text = "" if v is None else str(v)
    return text if _NUMBER.fullmatch(text) else wiso_csv.guard_formula(text)


def to_csv(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    preamble: Iterable[Sequence[Any]] = (),  # noqa: ANN401
) -> bytes:
    """UTF-8 mit BOM, Semikolon, Schutz vor Formel-Injektion (wie die Mitgliederliste, V-I-06). Vorspann (Titel,
    Filter, Erstellungszeitpunkt) vor der Kopfzeile, danach die Daten."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    for row in preamble:
        writer.writerow([_cell(v) for v in row])
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_cell(v) for v in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


#: Dateiarten der Auswertungen: CSV wie bisher, XLSX zusätzlich ab 0.7.0 (V-A-02)
TABLE_FORMATS = ("csv", "xlsx")
_INT = re.compile(r"-?(0|[1-9]\d{0,14})")
_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_value(v: Any) -> tuple[Any, str | None]:  # noqa: ANN401
    """Zellwert und Zahlenformat für XLSX: Beträge (Dezimalkomma) als exakte Dezimalzahl, ganze Zahlen ohne führende
    Null als Zahl, Datumsangaben TT.MM.JJJJ als Datum; alles andere bleibt Text (Postleitzahlen, Nummern)."""
    if v is None:
        return None, None
    if isinstance(v, bool):
        return ("ja" if v else "nein"), None
    if isinstance(v, int):
        return v, None
    if isinstance(v, Decimal):
        return v, "#,##0.00"
    text = str(v)
    if _NUMBER.fullmatch(text) and "," in text:
        return Decimal(text.replace(",", ".")), "#,##0.00"
    if _INT.fullmatch(text):
        return int(text), None
    m = _DATE.fullmatch(text)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), "DD.MM.YYYY"
        except ValueError:
            return text, None
    return text, None


def to_xlsx(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    preamble: Iterable[Sequence[Any]] = (),  # noqa: ANN401
    sheet: str = "Auswertung",
) -> bytes:
    """Dieselben Zeilen wie die CSV-Datei als Excel-Arbeitsmappe (lokal mit openpyxl, MIT-Lizenz). Texte werden nie
    als Formel gespeichert und tragen das Textpräfix, damit Excel sie auch beim Bearbeiten nicht ausführt (N-7)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", " ", sheet)[:31] or "Auswertung"
    wb.properties.creator = "VAMIREO.verein"
    widths: dict[int, int] = {}
    bold = Font(bold=True)

    def put(r: int, values: Sequence[Any], strong: bool = False) -> None:  # noqa: ANN401
        for c, raw in enumerate(values, start=1):
            value, number_format = _xlsx_value(raw)
            if value is None or value == "":
                continue
            cell = ws.cell(row=r, column=c, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
                cell.quotePrefix = True
            if number_format:
                cell.number_format = number_format
            if strong:
                cell.font = bold
            if r > header_row or strong:
                widths[c] = max(widths.get(c, 8), min(len(str(raw)) + 2, 60))

    r = 0
    header_row = 10**9
    for i, line in enumerate(preamble):
        r += 1
        put(r, line, strong=i == 0)
    r += 1
    header_row = r
    put(r, headers, strong=True)
    for line in rows:
        r += 1
        put(r, line)
    for c, w in widths.items():
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def table_file(
    fmt: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    preamble: Iterable[Sequence[Any]] = (),  # noqa: ANN401
    sheet: str = "Auswertung",
) -> bytes:
    """Tabelle als CSV oder XLSX – gleiche Zeilen, gleiche Summen, gleiche Filterangaben (V-A-02)."""
    if fmt == "xlsx":
        return to_xlsx(headers, list(rows), list(preamble), sheet)
    return to_csv(headers, rows, preamble)


def _meta_rows(title: str, lines: Sequence[str], created: str) -> list[list[str]]:
    return [[title], *[[x] for x in lines], [f"Erstellt am {created}"], []]


def evaluation_csv(ev: Evaluation, fmt: str = "csv") -> bytes:
    rows: list[list[Any]] = []
    for cn in ev.nodes:
        for tn in cn.children:
            for pn in tn.children:
                rows.append(
                    [
                        f"{cn.code} {cn.name}",
                        f"{tn.code} {tn.name}",
                        f"{pn.code} {pn.name}",
                        pn.sums.count,
                        fmt_money(pn.sums.income),
                        fmt_money(pn.sums.expense),
                        fmt_money(pn.sums.balance),
                    ]
                )
    rows.append(
        [
            "Summe zugeordnet",
            "",
            "",
            ev.classified.count,
            fmt_money(ev.classified.income),
            fmt_money(ev.classified.expense),
            fmt_money(ev.classified.balance),
        ]
    )
    if ev.unassigned_shown:
        rows.append(
            [
                "nicht zugeordnet",
                "",
                "",
                ev.unassigned.count,
                fmt_money(ev.unassigned.income),
                fmt_money(ev.unassigned.expense),
                fmt_money(ev.unassigned.balance),
            ]
        )
        rows.append(
            [
                "Gesamt",
                "",
                "",
                ev.total.count,
                fmt_money(ev.total.income),
                fmt_money(ev.total.expense),
                fmt_money(ev.total.balance),
            ]
        )
    rows.append([])
    rows.append([f"Umbuchungen und Stornos (neutral, nicht enthalten): {ev.neutral_count}"])
    rows.append([f"Offene Forderungen, heutiger Stand (nicht enthalten): {fmt_money(ev.open_receivables)}"])
    rows.append([f"Berichtsgrundlage: {REPORT_BASIS}"])
    rows.append([f"Datumsfeld: {DATE_BASIS}"])
    return table_file(
        fmt,
        ["Kategorie", "Kosten-/Erlösart", "Verwendung", "Anzahl", "Einnahmen", "Ausgaben", "Saldo"],
        rows,
        _meta_rows("Auswertung", ev.filter_lines, ev.created),
    )


def year_csv(yo: YearOverview, fmt: str = "csv") -> bytes:
    headers = ["Zeile", *[m.strftime("%m/%Y") for m in yo.months], "Summe"]
    pre: list[list[Any]] = [
        [f"Jahresübersicht Geschäftsjahr {yo.year}"],
        *[[x] for x in yo.filter_lines],
        [f"Erstellt am {yo.created}"],
        [f"Datumsfeld: {DATE_BASIS}"],
        [],
    ]
    rows: list[list[Any]] = [["Einnahmen"]]
    rows += [[x.label, *map(fmt_money, x.months), fmt_money(x.total)] for x in yo.income]
    rows.append(["Summe Einnahmen", *map(fmt_money, yo.income_total), fmt_money(sum(yo.income_total, ZERO))])
    rows.append(["Ausgaben"])
    rows += [[x.label, *map(fmt_money, x.months), fmt_money(x.total)] for x in yo.expense]
    rows.append(["Summe Ausgaben", *map(fmt_money, yo.expense_total), fmt_money(sum(yo.expense_total, ZERO))])
    rows.append(["Saldo", *map(fmt_money, yo.balance), fmt_money(sum(yo.balance, ZERO))])
    return table_file(fmt, headers, rows, pre)


def missing_csv(rows: list[MissingRow], lines: list[str], fmt: str = "csv") -> bytes:
    body: list[list[Any]] = [
        [
            fmt_date(r.booking_date),
            r.account_name,
            r.text,
            fmt_money(r.amount),
            STATUS_LABELS.get(r.status, r.status),
            str(r.transaction_id),
        ]
        for r in rows
    ]
    return table_file(
        fmt,
        ["Buchungstag", "Konto", "Text", "Betrag", "Buchungsstatus", "Umsatz-ID"],
        body,
        _meta_rows("Fehlende Belege", [*lines, f"Anzahl: {len(rows)}"], created_label()),
    )


def overview_csv(ov: AccountOverview, fmt: str = "csv") -> bytes:
    acc = ov.account
    pre: list[list[Any]] = [
        ["Interne Umsatzübersicht – kein Bank-Original"],
        [f"Konto: {acc.name}" + (f", IBAN {acc.iban}" if acc.iban else "")],
        [f"Zeitraum: {fmt_date(ov.date_from)} bis {fmt_date(ov.date_to)}"],
        [f"Erstellt am {ov.created}"],
        *[[f"Hinweis: {w}"] for w in ov.warnings],
        *[[x] for x in ov.confirmed],
        [],
    ]
    body: list[list[Any]] = [
        ["", "", f"Anfangssaldo {fmt_date(ov.effective_from)}", "", "", fmt_money(ov.opening), ""],
    ]
    body += [
        [
            fmt_date(r.booking_date),
            fmt_date(r.value_date),
            r.text,
            r.reference or "",
            r.receipt_number or "",
            fmt_money(r.amount),
            fmt_money(r.balance),
        ]
        for r in ov.rows
    ]
    body.append(["", "", f"Einnahmen {fmt_money(ov.income)}, Ausgaben {fmt_money(ov.expense)}", "", "", "", ""])
    body.append(["", "", f"Endsaldo {fmt_date(ov.date_to)}", "", "", fmt_money(ov.closing), ""])
    return table_file(
        fmt, ["Buchungstag", "Wertstellung", "Text", "Referenz", "Belegnummer", "Betrag", "Saldo"], body, pre
    )


def audit_csv(ex: AuditExport, fmt: str = "csv") -> bytes:
    pre: list[list[Any]] = [
        [
            f"Export für die Kassenprüfung, Geschäftsjahr {ex.year} "
            f"({fmt_date(ex.date_from)} bis {fmt_date(ex.date_to)})"
        ],
        [f"Abgeschlossen (zuletzt) am {created_label(ex.lock.closed_at)}"],
        [f"Erstellt am {ex.created}"],
        [],
    ]
    body: list[list[Any]] = []
    for ln in ex.lines:
        body.append(
            [
                ln.account,
                fmt_date(ln.booking_date),
                fmt_date(ln.value_date),
                fmt_money(ln.tx_amount),
                ln.counterparty or "",
                ln.purpose or "",
                ln.receipt_number or "",
                ln.status,
                ln.position or "",
                fmt_money(ln.amount),
                ln.category or "",
                ln.type or "",
                ln.purpose_class or "",
                ln.project or "",
                ln.sphere or "",
                ln.comment or "",
                ln.documents,
                str(ln.transaction_id),
                str(ln.booking_id or ""),
                created_label(ln.finalized_at) if ln.finalized_at else "",
            ]
        )
    return table_file(
        fmt,
        [
            "Konto",
            "Buchungstag",
            "Wertstellung",
            "Umsatzbetrag",
            "Gegenseite",
            "Verwendungszweck",
            "Belegnummer",
            "Status",
            "Teilposition",
            "Betrag Teilposition",
            "Kategorie",
            "Kosten-/Erlösart",
            "Verwendung",
            "Projekt",
            "Bereich",
            "Kommentar",
            "Belege",
            "Umsatz-ID",
            "Buchungs-ID",
            "Festgeschrieben am",
        ],
        body,
        pre,
    )
