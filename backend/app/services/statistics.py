"""Mitgliederstatistik und Beitrags-Soll/Ist (Phase 0.7.0, V-A-02).

**Mitgliederstatistik:** Bestand aktiver Mitglieder am Stichtag (Ende des Zeitraums), Eintritte und Austritte im
Zeitraum, Aufteilung nach Personenart, Beitrag, Funktion und Altersgruppe sowie der Verlauf je Monat. Aktiv ist ein
Mitglied, dessen Eintrittsdatum am Stichtag erreicht und dessen Austrittsdatum nicht überschritten ist – dieselbe
Regel wie der Status in der Mitgliederliste. Archivierte Kontakte zählen nicht mit; anonymisierte zählen weiter, weil
Eintritt, Austritt und Personenart erhalten bleiben (Q-5).

**Beitrags-Soll/Ist:** festgeschriebene Beitragsrechnungen, deren Abrechnungszeitraum im gewählten Zeitraum beginnt,
mit Soll (Grundbetrag und zusätzlicher Betrag), bezahlt (Zahlungszuordnungen und „Zahlung ohne erfassten Umsatz“),
erlassen, ausgebucht und offen – nach heutigem Stand der offenen Posten. Stornierte Rechnungen sind nicht im Soll und
werden getrennt gezählt, Entwürfe und freigegebene, noch nicht festgeschriebene Rechnungen ebenso. Rechnungen über
Erlöse gehören nicht dazu.
"""

from __future__ import annotations

import calendar
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Contact,
    ContactFunction,
    ContributionType,
    Invoice,
    MemberContribution,
    MemberFunction,
    PaymentAllocation,
    ReceivableSettlement,
)
from app.services import reports as rp

ZERO = Decimal("0.00")
CONTRIBUTION_DOCUMENT = "contribution_invoice"

KIND_LABELS = {"person": "natürliche Person", "organization": "juristische Person"}
#: Altersgruppen am Stichtag (Schlüssel, Bezeichnung, von, bis – jeweils einschließlich)
AGE_GROUPS: tuple[tuple[str, str, int | None, int | None], ...] = (
    ("u18", "unter 18 Jahre", None, 17),
    ("18_29", "18 bis 29 Jahre", 18, 29),
    ("30_49", "30 bis 49 Jahre", 30, 49),
    ("50_64", "50 bis 64 Jahre", 50, 64),
    ("65_79", "65 bis 79 Jahre", 65, 79),
    ("80", "80 Jahre und älter", 80, None),
)
NO_BIRTH = ("no_birth_date", "ohne Geburtsdatum")
ORGANIZATION = ("organization", "juristische Person (kein Alter)")
NO_CONTRIBUTION = ("none", "ohne Beitrag")
NO_FUNCTION = ("none", "ohne Funktion")

MULTI_NOTE = (
    "Ein Mitglied mit mehreren Beiträgen bzw. Funktionen zählt bei jedem mit; die Summe dieser Aufteilungen kann "
    "daher über der Zahl der aktiven Mitglieder liegen."
)
ACTIVE_RULE = (
    "Aktiv: Eintrittsdatum am Stichtag erreicht, Austrittsdatum nicht überschritten. Archivierte Kontakte zählen nicht "
    "mit, Mitglieder ohne Eintrittsdatum werden getrennt gezählt."
)
TARGET_BASIS = (
    "Festgeschriebene Beitragsrechnungen, deren Abrechnungszeitraum im gewählten Zeitraum beginnt; Zahlungen, "
    "Erlass und Ausbuchung nach heutigem Stand"
)


def prev_year(d: date) -> date:
    """Gleicher Tag im Vorjahr; der 29. Februar wird zum 28. Februar."""
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return d.replace(year=d.year - 1, day=28)


def _months(date_from: date, date_to: date) -> list[tuple[date, date]]:
    """Kalendermonate im Zeitraum, an den Rändern auf den Zeitraum gekürzt."""
    out: list[tuple[date, date]] = []
    cur = date_from.replace(day=1)
    while cur <= date_to:
        last = cur.replace(day=calendar.monthrange(cur.year, cur.month)[1])
        out.append((max(cur, date_from), min(last, date_to)))
        cur = last + timedelta(days=1)
    return out


def _age(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


# ------------------------------------------------------------------------------------------ Mitgliederstatistik


@dataclass
class Count:
    key: str
    label: str
    value: int
    previous: int | None = None


@dataclass
class MonthRow:
    month: date
    active: int
    entries: int
    exits: int


@dataclass
class MemberStatistics:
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
    by_kind: list[Count]
    by_contribution: list[Count]
    by_function: list[Count]
    by_age: list[Count]
    months: list[MonthRow]
    created: str
    notes: list[str] = field(default_factory=list)

    @property
    def filter_lines(self) -> list[str]:
        out = [
            f"Zeitraum: {rp.fmt_date(self.date_from)} bis {rp.fmt_date(self.date_to)}, "
            f"Stichtag {rp.fmt_date(self.date_to)}"
        ]
        if self.compare and self.previous_from and self.previous_to:
            out.append(f"Vorjahr: {rp.fmt_date(self.previous_from)} bis {rp.fmt_date(self.previous_to)}")
        return out


@dataclass
class _Member:
    id: uuid.UUID
    kind: str
    entry: date | None
    exit: date | None
    birth: date | None

    def active_on(self, d: date) -> bool:
        return self.entry is not None and self.entry <= d and (self.exit is None or self.exit >= d)


def _members(db: Session) -> list[_Member]:
    rows = db.execute(
        select(Contact.id, Contact.kind, Contact.entry_date, Contact.exit_date, Contact.birth_date).where(
            Contact.is_member.is_(True), Contact.archived_at.is_(None)
        )
    )
    return [_Member(*r) for r in rows]


def _contribution_map(db: Session, on: date) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Gültige Beitragszuordnungen (nur Beiträge, keine Spenden) je Mitglied am Stichtag."""
    out: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for contact_id, type_id in db.execute(
        select(MemberContribution.contact_id, MemberContribution.contribution_type_id)
        .join(ContributionType, ContributionType.id == MemberContribution.contribution_type_id)
        .where(
            ContributionType.kind == "contribution",
            MemberContribution.valid_from <= on,
            (MemberContribution.valid_to.is_(None)) | (MemberContribution.valid_to >= on),
        )
    ):
        out[contact_id].add(type_id)
    return out


def _function_map(db: Session, on: date) -> dict[uuid.UUID, set[uuid.UUID]]:
    out: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for contact_id, function_id in db.execute(
        select(ContactFunction.contact_id, ContactFunction.function_id).where(
            (ContactFunction.valid_from.is_(None)) | (ContactFunction.valid_from <= on),
            (ContactFunction.valid_to.is_(None)) | (ContactFunction.valid_to >= on),
        )
    ):
        out[contact_id].add(function_id)
    return out


def _counts(keys: Iterable[str]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for k in keys:
        out[k] += 1
    return out


def _breakdowns(db: Session, members: list[_Member], on: date) -> dict[str, dict[str, int]]:
    active = [m for m in members if m.active_on(on)]
    contributions = _contribution_map(db, on)
    functions = _function_map(db, on)
    by_contribution: list[str] = []
    by_function: list[str] = []
    by_age: list[str] = []
    for m in active:
        by_contribution += [str(t) for t in contributions.get(m.id, ())] or [NO_CONTRIBUTION[0]]
        by_function += [str(f) for f in functions.get(m.id, ())] or [NO_FUNCTION[0]]
        if m.kind != "person":
            by_age.append(ORGANIZATION[0])
        elif m.birth is None:
            by_age.append(NO_BIRTH[0])
        else:
            age = _age(m.birth, on)
            by_age.append(
                next(k for k, _l, lo, hi in AGE_GROUPS if (lo is None or age >= lo) and (hi is None or age <= hi))
            )
    return {
        "kind": _counts(m.kind for m in active),
        "contribution": _counts(by_contribution),
        "function": _counts(by_function),
        "age": _counts(by_age),
    }


def _merge(
    order: list[tuple[str, str]], cur: dict[str, int], prev: dict[str, int] | None, keep_empty: bool = False
) -> list[Count]:
    """Zeilen in fester Reihenfolge; Einträge ohne Mitglieder (auch im Vorjahr) entfallen, außer ``keep_empty``."""
    out = []
    for key, label in order:
        value, before = cur.get(key, 0), (prev.get(key, 0) if prev is not None else None)
        if value or before or keep_empty:
            out.append(Count(key, label, value, before))
    return out


def _in(d: date | None, a: date, b: date) -> bool:
    return d is not None and a <= d <= b


def member_statistics(db: Session, date_from: date, date_to: date, compare: bool = False) -> MemberStatistics:
    rp._check_range(date_from, date_to)
    members = _members(db)
    cur = _breakdowns(db, members, date_to)
    p_from = prev_year(date_from) if compare else None
    p_to = prev_year(date_to) if compare else None
    prev = _breakdowns(db, members, p_to) if p_to else None

    type_order = [
        (str(t.id), t.name + ("" if t.active else " (inaktiv)"))
        for t in db.scalars(select(ContributionType).where(ContributionType.kind == "contribution"))
    ]
    type_order.sort(key=lambda x: x[1].lower())
    function_order = [
        (str(f.id), f.name + ("" if f.active else " (inaktiv)"))
        for f in db.scalars(select(MemberFunction).order_by(MemberFunction.sort_order, func.lower(MemberFunction.name)))
    ]

    months = [
        MonthRow(
            a.replace(day=1),
            sum(1 for m in members if m.active_on(b)),
            sum(1 for m in members if _in(m.entry, a, b)),
            sum(1 for m in members if _in(m.exit, a, b)),
        )
        for a, b in _months(date_from, date_to)
    ]
    return MemberStatistics(
        date_from=date_from,
        date_to=date_to,
        compare=compare,
        previous_from=p_from,
        previous_to=p_to,
        active=sum(1 for m in members if m.active_on(date_to)),
        entries=sum(1 for m in members if _in(m.entry, date_from, date_to)),
        exits=sum(1 for m in members if _in(m.exit, date_from, date_to)),
        future=sum(1 for m in members if m.entry is not None and m.entry > date_to),
        without_entry=sum(1 for m in members if m.entry is None),
        previous_active=sum(1 for m in members if m.active_on(p_to)) if p_to else None,
        previous_entries=sum(1 for m in members if _in(m.entry, p_from, p_to)) if p_from and p_to else None,
        previous_exits=sum(1 for m in members if _in(m.exit, p_from, p_to)) if p_from and p_to else None,
        by_kind=_merge(list(KIND_LABELS.items()), cur["kind"], prev["kind"] if prev else None, keep_empty=True),
        by_contribution=_merge(
            [*type_order, NO_CONTRIBUTION], cur["contribution"], prev["contribution"] if prev else None
        ),
        by_function=_merge([*function_order, NO_FUNCTION], cur["function"], prev["function"] if prev else None),
        by_age=_merge(
            [(k, label) for k, label, *_ in AGE_GROUPS] + [NO_BIRTH, ORGANIZATION],
            cur["age"],
            prev["age"] if prev else None,
        ),
        months=months,
        created=rp.created_label(),
        notes=[ACTIVE_RULE, MULTI_NOTE, "Altersgruppen nach dem Alter am Stichtag; Beiträge ohne Spenden."],
    )


def _with_prev(cur: Any, prev: Any, compare: bool) -> list[Any]:  # noqa: ANN401
    return [cur, "" if prev is None else prev] if compare else [cur]


def member_statistics_table(st: MemberStatistics) -> tuple[list[str], list[list[Any]], list[list[Any]]]:
    """Kopfzeile, Zeilen und Vorspann – gemeinsam für CSV und XLSX."""
    c = st.compare
    headers = ["Bereich", "Eintrag", "Anzahl", *(["Vorjahr"] if c else [])]
    rows: list[list[Any]] = [
        ["Übersicht", "Aktive Mitglieder am Stichtag", *_with_prev(st.active, st.previous_active, c)],
        ["Übersicht", "Eintritte im Zeitraum", *_with_prev(st.entries, st.previous_entries, c)],
        ["Übersicht", "Austritte im Zeitraum", *_with_prev(st.exits, st.previous_exits, c)],
        ["Übersicht", "Eintritt nach dem Stichtag", st.future, *([""] if c else [])],
        ["Übersicht", "ohne Eintrittsdatum", st.without_entry, *([""] if c else [])],
    ]
    for area, items in (
        ("Personenart", st.by_kind),
        ("Beitrag", st.by_contribution),
        ("Funktion", st.by_function),
        ("Altersgruppe", st.by_age),
    ):
        rows += [[area, x.label, *_with_prev(x.value, x.previous, c)] for x in items]
    rows.append([])
    rows.append(["Monat", "Bestand am Monatsende", "Eintritte", "Austritte"])
    rows += [[m.month.strftime("%m/%Y"), m.active, m.entries, m.exits] for m in st.months]
    rows.append([])
    rows += [[n] for n in st.notes]
    pre: list[list[Any]] = [["Mitgliederstatistik"], *[[x] for x in st.filter_lines], [f"Erstellt am {st.created}"], []]
    return headers, rows, pre


def member_statistics_file(st: MemberStatistics, fmt: str) -> bytes:
    headers, rows, pre = member_statistics_table(st)
    return rp.table_file(fmt, headers, rows, pre, sheet="Mitgliederstatistik")


# ---------------------------------------------------------------------------------------------- Beitrags-Soll/Ist


@dataclass
class Amounts:
    count: int = 0
    base: Decimal = ZERO
    additional: Decimal = ZERO
    target: Decimal = ZERO
    paid: Decimal = ZERO
    waived: Decimal = ZERO
    written_off: Decimal = ZERO

    @property
    def open(self) -> Decimal:
        return (self.target - self.paid - self.waived - self.written_off).quantize(rp.CENT)

    def add(self, other: Amounts) -> None:
        self.count += other.count
        self.base += other.base
        self.additional += other.additional
        self.target += other.target
        self.paid += other.paid
        self.waived += other.waived
        self.written_off += other.written_off


@dataclass
class TargetRow:
    key: str
    label: str
    current: Amounts
    previous: Amounts | None = None


@dataclass
class ContributionStatus:
    date_from: date
    date_to: date
    contribution_type: ContributionType | None
    compare: bool
    previous_from: date | None
    previous_to: date | None
    by_type: list[TargetRow]
    by_month: list[TargetRow]
    total: Amounts
    previous_total: Amounts | None
    pending_count: int
    pending_sum: Decimal
    cancelled_count: int
    cancelled_sum: Decimal
    created: str
    notes: list[str] = field(default_factory=list)

    @property
    def filter_lines(self) -> list[str]:
        out = [f"Abrechnungszeitraum beginnt: {rp.fmt_date(self.date_from)} bis {rp.fmt_date(self.date_to)}"]
        if self.contribution_type is not None:
            out.append(f"Beitrag: {self.contribution_type.name}")
        if self.compare and self.previous_from and self.previous_to:
            out.append(f"Vorjahr: {rp.fmt_date(self.previous_from)} bis {rp.fmt_date(self.previous_to)}")
        return out


def _invoice_amounts(
    db: Session, date_from: date, date_to: date, type_id: uuid.UUID | None
) -> tuple[list[tuple[Invoice, Amounts]], int, Decimal, int, Decimal]:
    conds = [
        Invoice.document_type == CONTRIBUTION_DOCUMENT,
        Invoice.period_start >= date_from,
        Invoice.period_start <= date_to,
    ]
    if type_id is not None:
        conds.append(Invoice.contribution_type_id == type_id)
    invoices = list(db.scalars(select(Invoice).where(*conds)))
    final = [i for i in invoices if i.status == "finalized"]
    ids = [i.id for i in final]
    paid: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    settled: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(lambda: ZERO)
    if ids:
        for inv_id, s in db.execute(
            select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount))
            .where(PaymentAllocation.invoice_id.in_(ids), PaymentAllocation.released_at.is_(None))
            .group_by(PaymentAllocation.invoice_id)
        ):
            paid[inv_id] = rp.money(s)
        for inv_id, kind, s in db.execute(
            select(ReceivableSettlement.invoice_id, ReceivableSettlement.kind, func.sum(ReceivableSettlement.amount))
            .where(ReceivableSettlement.invoice_id.in_(ids), ReceivableSettlement.revoked_at.is_(None))
            .group_by(ReceivableSettlement.invoice_id, ReceivableSettlement.kind)
        ):
            settled[(inv_id, kind)] = rp.money(s)
    out = [
        (
            i,
            Amounts(
                1,
                rp.money(i.base_amount),
                rp.money(i.additional_amount),
                rp.money(i.total),
                paid[i.id] + settled[(i.id, "external_payment")],
                settled[(i.id, "waiver")],
                settled[(i.id, "write_off")],
            ),
        )
        for i in final
    ]
    pending = [i for i in invoices if i.status in ("draft", "approved")]
    cancelled = [i for i in invoices if i.status == "cancelled"]
    return (
        out,
        len(pending),
        sum((rp.money(i.total) for i in pending), ZERO),
        len(cancelled),
        sum((rp.money(i.total) for i in cancelled), ZERO),
    )


def contribution_status(
    db: Session,
    date_from: date,
    date_to: date,
    contribution_type_id: uuid.UUID | None = None,
    compare: bool = False,
) -> ContributionStatus:
    rp._check_range(date_from, date_to)
    ctype = db.get(ContributionType, contribution_type_id) if contribution_type_id else None
    if contribution_type_id and ctype is None:
        from app.core.errors import bad_request

        raise bad_request("Den Beitrag gibt es nicht.", {"contribution_type_id": "Unbekannt"})
    cur, pending_count, pending_sum, cancelled_count, cancelled_sum = _invoice_amounts(
        db, date_from, date_to, contribution_type_id
    )
    p_from = prev_year(date_from) if compare else None
    p_to = prev_year(date_to) if compare else None
    prev = _invoice_amounts(db, p_from, p_to, contribution_type_id)[0] if p_from and p_to else None

    def by_type(items: list[tuple[Invoice, Amounts]]) -> dict[str, Amounts]:
        out: dict[str, Amounts] = defaultdict(Amounts)
        for inv, a in items:
            out[str(inv.contribution_type_id or "")].add(a)
        return out

    names = {str(t.id): t.name for t in db.scalars(select(ContributionType))}
    cur_t, prev_t = by_type(cur), (by_type(prev) if prev is not None else None)
    keys = sorted(set(cur_t) | set(prev_t or {}), key=lambda k: names.get(k, "").lower())
    type_rows = [
        TargetRow(
            k,
            names.get(k, "ohne Beitrag"),
            cur_t.get(k, Amounts()),
            (prev_t.get(k, Amounts()) if prev_t is not None else None),
        )
        for k in keys
    ]
    month_rows: list[TargetRow] = []
    for a, _b in _months(date_from, date_to):
        m = Amounts()
        for inv, x in cur:
            if (inv.period_start.year, inv.period_start.month) == (a.year, a.month):
                m.add(x)
        month_rows.append(TargetRow(a.strftime("%Y-%m"), a.strftime("%m/%Y"), m))
    total = Amounts()
    for _i, x in cur:
        total.add(x)
    prev_total: Amounts | None = None
    if prev is not None:
        prev_total = Amounts()
        for _i, x in prev:
            prev_total.add(x)
    return ContributionStatus(
        date_from=date_from,
        date_to=date_to,
        contribution_type=ctype,
        compare=compare,
        previous_from=p_from,
        previous_to=p_to,
        by_type=type_rows,
        by_month=month_rows,
        total=total,
        previous_total=prev_total,
        pending_count=pending_count,
        pending_sum=pending_sum,
        cancelled_count=cancelled_count,
        cancelled_sum=cancelled_sum,
        created=rp.created_label(),
        notes=[
            f"Grundlage: {TARGET_BASIS}.",
            "Bezahlt enthält zugeordnete Zahlungen und „Zahlung ohne erfassten Umsatz“. Rechnungen über Erlöse sind "
            "nicht enthalten.",
            f"Noch nicht festgeschrieben (Entwurf oder freigegeben, nicht im Soll): {pending_count} Rechnungen, "
            f"{rp.fmt_money(pending_sum)} EUR.",
            f"Storniert (nicht im Soll): {cancelled_count} Rechnungen, {rp.fmt_money(cancelled_sum)} EUR.",
        ],
    )


AMOUNT_HEADERS = ["Rechnungen", "Grundbetrag", "zzgl. Betrag", "Soll", "bezahlt", "erlassen", "ausgebucht", "offen"]
PREVIOUS_HEADERS = ["Vorjahr Soll", "Vorjahr bezahlt", "Vorjahr offen"]


def amount_cells(a: Amounts) -> list[Any]:
    m = rp.fmt_money
    return [a.count, m(a.base), m(a.additional), m(a.target), m(a.paid), m(a.waived), m(a.written_off), m(a.open)]


def previous_cells(a: Amounts | None) -> list[Any]:
    if a is None:
        return ["", "", ""]
    return [rp.fmt_money(a.target), rp.fmt_money(a.paid), rp.fmt_money(a.open)]


def contribution_status_table(cs: ContributionStatus) -> tuple[list[str], list[list[Any]], list[list[Any]]]:
    c = cs.compare
    headers = ["Bereich", "Eintrag", *AMOUNT_HEADERS, *(PREVIOUS_HEADERS if c else [])]
    rows: list[list[Any]] = []
    for r in cs.by_type:
        rows.append(["Beitrag", r.label, *amount_cells(r.current), *(previous_cells(r.previous) if c else [])])
    rows.append(["Summe", "alle Beiträge", *amount_cells(cs.total), *(previous_cells(cs.previous_total) if c else [])])
    rows += [["Monat", r.label, *amount_cells(r.current), *([""] * 3 if c else [])] for r in cs.by_month]
    rows.append([])
    rows += [[n] for n in cs.notes]
    pre: list[list[Any]] = [["Beitrags-Soll/Ist"], *[[x] for x in cs.filter_lines], [f"Erstellt am {cs.created}"], []]
    return headers, rows, pre


def contribution_status_file(cs: ContributionStatus, fmt: str) -> bytes:
    headers, rows, pre = contribution_status_table(cs)
    return rp.table_file(fmt, headers, rows, pre, sheet="Beitrags-Soll-Ist")
