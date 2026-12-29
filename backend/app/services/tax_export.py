"""Kontenzuordnung und Export für die Steuerberatung (Phase 0.7.6, V-A-03, Entscheidungen BU-6 bis BU-8).

- Kontonummern (nur Ziffern, 1 bis 8 Stellen) an den Kosten-/Erlösarten (Konto) und an den Vereinskonten und Kassen
  (Gegenkonto). Keine Vorbelegung mit einem Kontenrahmen: Die Nummern stimmt der Verein mit seiner Steuerberatung ab.
- Der Export enthält nur festgeschriebene Teilpositionen im gewählten Zeitraum (Buchungstag) und die aktiven
  Umbuchungen als Geldtransit zwischen den Vereinskonten. Stornos und stornierte Umsätze fehlen.
- Ist der Zeitraum nicht lückenlos abgeschlossen oder sind Umsätze darin nicht festgeschrieben, steht „vorläufig“ im
  Kopf mit der Anzahl. Fehlende Kontonummern werden genannt. Kein DATEV-Format (V-A-03).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, aliased

from app.core.errors import bad_request, conflict
from app.models import (
    AccountTransaction,
    AccountTransfer,
    Booking,
    BookingSplit,
    ClassCategory,
    ClassPurpose,
    ClassType,
    FinanceAccount,
    PeriodLock,
    Project,
)
from app.services import accounting, audit, reports
from app.services.audit import Actor

_NUMBER = re.compile(r"^[0-9]{1,8}$")
#: höchstens so viele Zeilen je Export (ein Geschäftsjahr eines Vereins liegt weit darunter)
MAX_ROWS = 50_000


# ------------------------------------------------------------------------------------------ Kontenzuordnung


@dataclass
class MappingType:
    obj: ClassType
    category: ClassCategory


@dataclass
class Mapping:
    types: list[MappingType]
    accounts: list[FinanceAccount]


def mapping(db: Session) -> Mapping:
    types = [
        MappingType(t, c)
        for t, c in db.execute(
            select(ClassType, ClassCategory)
            .join(ClassCategory, ClassCategory.id == ClassType.category_id)
            .order_by(ClassCategory.sort_order, ClassCategory.code, ClassType.sort_order, ClassType.code)
        ).all()
    ]
    accounts = list(db.scalars(select(FinanceAccount).order_by(FinanceAccount.short_code)))
    return Mapping(types, accounts)


class MappingChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["type", "account"]
    id: uuid.UUID
    tax_account: str | None = Field(default=None, max_length=20)
    version: int

    @field_validator("tax_account")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class MappingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: list[MappingChange] = Field(max_length=2000)


def save_mapping(db: Session, body: MappingIn, actor: Actor) -> int:
    errors: dict[str, str] = {}
    for ch in body.changes:
        if ch.tax_account is not None and not _NUMBER.match(ch.tax_account):
            errors[f"{ch.kind}:{ch.id}"] = "Nur Ziffern, 1 bis 8 Stellen"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Kontonummern.", errors)
    n = 0
    for ch in body.changes:
        obj: ClassType | FinanceAccount | None = (
            db.get(ClassType, ch.id) if ch.kind == "type" else db.get(FinanceAccount, ch.id)
        )
        if obj is None:
            raise bad_request("Eine Kosten-/Erlösart oder ein Konto gibt es nicht mehr. Bitte neu laden.")
        if obj.version != ch.version:
            raise conflict()
        if obj.tax_account == ch.tax_account:
            continue
        old, obj.tax_account = obj.tax_account, ch.tax_account
        n += 1
        audit.record(
            db,
            "accounting.tax_account_changed",
            actor,
            object_type="class_type" if ch.kind == "type" else "finance_account",
            object_id=str(obj.id),
            details={"old": old, "new": ch.tax_account},
        )
    db.flush()
    return n


# --------------------------------------------------------------------------------------------------- Export


@dataclass
class ExportLine:
    booking_date: date
    receipt_number: str | None
    account: str
    contra_number: str | None
    number: str | None
    direction: str
    amount: Decimal
    type: str
    purpose: str | None
    project: str | None
    sphere: str | None
    text: str
    position: int | None = None


@dataclass
class TaxExport:
    date_from: date
    date_to: date
    lines: list[ExportLine]
    open_count: int
    closed: bool
    missing_types: list[str]
    missing_accounts: list[str]
    created: str
    split_count: int = 0
    transfer_count: int = 0
    totals: dict[str, Decimal] = field(default_factory=dict)

    @property
    def provisional(self) -> bool:
        return not self.closed or self.open_count > 0


def _closed(db: Session, date_from: date, date_to: date) -> bool:
    locks = db.scalars(select(PeriodLock).where(PeriodLock.reopened_at.is_(None))).all()
    return not reports._gaps([(lk.date_from, lk.date_to) for lk in locks], date_from, date_to)


def _text(tx: AccountTransaction) -> str:
    return " – ".join(x for x in (tx.counterparty_name, tx.purpose or tx.booking_text) if x)


def build(db: Session, date_from: date, date_to: date) -> TaxExport:
    reports._check_range(date_from, date_to)
    in_range = and_(AccountTransaction.booking_date >= date_from, AccountTransaction.booking_date <= date_to)
    rows = db.execute(
        select(BookingSplit, Booking, AccountTransaction, FinanceAccount, ClassType, ClassPurpose, Project)
        .join(Booking, and_(Booking.id == BookingSplit.booking_id, Booking.superseded_at.is_(None)))
        .join(AccountTransaction, AccountTransaction.id == Booking.transaction_id)
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .join(ClassType, ClassType.id == BookingSplit.type_id)
        .join(ClassPurpose, ClassPurpose.id == BookingSplit.purpose_id)
        .outerjoin(Project, Project.id == BookingSplit.project_id)
        .where(in_range, ~accounting.neutral_expr(), Booking.finalized_at.is_not(None))
        .order_by(AccountTransaction.booking_date, Booking.receipt_number, BookingSplit.position)
        .limit(MAX_ROWS + 1)
    ).all()
    if len(rows) > MAX_ROWS:
        raise bad_request(f"Mehr als {MAX_ROWS} Teilpositionen. Bitte einen kürzeren Zeitraum wählen.")
    lines: list[ExportLine] = []
    missing_types: dict[str, None] = {}
    missing_accounts: dict[str, None] = {}
    totals = {"income": reports.ZERO, "expense": reports.ZERO, "transfer": reports.ZERO}
    for s, bk, tx, acc, t, p, prj in rows:
        amount = reports.money(s.amount)
        direction = "income" if amount > 0 else "expense"
        totals[direction] += abs(amount)
        if t.tax_account is None:
            missing_types[f"{t.code} {t.name}"] = None
        if acc.tax_account is None:
            missing_accounts[f"{acc.short_code} {acc.name}"] = None
        lines.append(
            ExportLine(
                booking_date=tx.booking_date,
                receipt_number=bk.receipt_number,
                account=acc.short_code,
                contra_number=acc.tax_account,
                number=t.tax_account,
                direction="Einnahme" if direction == "income" else "Ausgabe",
                amount=abs(amount),
                type=f"{t.code} {t.name}",
                purpose=f"{p.code} {p.name}",
                project=f"{prj.code} {prj.name}" if prj else None,
                sphere=accounting.SPHERE_LABELS.get(s.sphere, s.sphere) if s.sphere else None,
                text=_text(tx),
                position=s.position,
            )
        )
    split_count = len(lines)
    # Umbuchungen als Geldtransit (BU-7): Ausgang im Zeitraum, beide Umsätze nicht storniert
    out_tx, in_tx = aliased(AccountTransaction), aliased(AccountTransaction)
    out_acc, in_acc = aliased(FinanceAccount), aliased(FinanceAccount)
    transfers = db.execute(
        select(AccountTransfer, out_tx, in_tx, out_acc, in_acc)
        .join(out_tx, out_tx.id == AccountTransfer.out_transaction_id)
        .join(in_tx, in_tx.id == AccountTransfer.in_transaction_id)
        .join(out_acc, out_acc.id == out_tx.account_id)
        .join(in_acc, in_acc.id == in_tx.account_id)
        .where(
            AccountTransfer.released_at.is_(None),
            out_tx.booking_date >= date_from,
            out_tx.booking_date <= date_to,
        )
        .order_by(out_tx.booking_date, AccountTransfer.created_at)
    ).all()
    for _tr, o, _i, oa, ia in transfers:
        amount = abs(reports.money(o.amount))
        totals["transfer"] += amount
        for a in (oa, ia):
            if a.tax_account is None:
                missing_accounts[f"{a.short_code} {a.name}"] = None
        lines.append(
            ExportLine(
                booking_date=o.booking_date,
                receipt_number=None,
                account=f"{oa.short_code} → {ia.short_code}",
                contra_number=oa.tax_account,
                number=ia.tax_account,
                direction="Geldtransit",
                amount=amount,
                type="Umbuchung zwischen Vereinskonten",
                purpose=None,
                project=None,
                sphere=None,
                text=_text(o),
            )
        )
    lines.sort(key=lambda x: (x.booking_date, x.receipt_number or "~", x.position or 0))
    # nicht festgeschriebene Umsätze im Zeitraum (offen, teilweise, vollständig, aber nicht festgeschrieben)
    open_count = len(
        db.execute(
            select(AccountTransaction.id)
            .outerjoin(Booking, accounting.active_join())
            .where(in_range, ~accounting.neutral_expr(), Booking.finalized_at.is_(None))
        ).all()
    )
    return TaxExport(
        date_from=date_from,
        date_to=date_to,
        lines=lines,
        open_count=open_count,
        closed=_closed(db, date_from, date_to),
        missing_types=sorted(missing_types),
        missing_accounts=sorted(missing_accounts),
        created=reports.created_label(),
        split_count=split_count,
        transfer_count=len(transfers),
        totals=totals,
    )


def hint_lines(ex: TaxExport) -> list[str]:
    out = [f"Zeitraum: {reports.fmt_date(ex.date_from)} bis {reports.fmt_date(ex.date_to)} (Buchungstag)"]
    if ex.provisional:
        reasons = []
        if not ex.closed:
            reasons.append("Zeitraum nicht abgeschlossen")
        if ex.open_count:
            reasons.append(f"{ex.open_count} Umsätze nicht festgeschrieben und nicht enthalten")
        out.append("VORLÄUFIG: " + "; ".join(reasons))
    if ex.missing_types:
        out.append("Ohne Kontonummer (Kosten-/Erlösart): " + ", ".join(ex.missing_types))
    if ex.missing_accounts:
        out.append("Ohne Kontonummer (Vereinskonto): " + ", ".join(ex.missing_accounts))
    out.append(
        "Enthalten: festgeschriebene Teilpositionen und Umbuchungen als Geldtransit; ohne Stornos. Kein DATEV-Format."
    )
    return out


HEADERS = [
    "Datum",
    "Belegnummer",
    "Vereinskonto",
    "Gegenkonto",
    "Konto",
    "Art",
    "Betrag",
    "Kosten-/Erlösart",
    "Verwendung",
    "Projekt",
    "Bereich",
    "Position",
    "Buchungstext",
]


def to_file(ex: TaxExport, fmt: str = "csv") -> bytes:
    m = reports.fmt_money
    rows = [
        [
            reports.fmt_date(x.booking_date),
            x.receipt_number or "",
            x.account,
            x.contra_number or "",
            x.number or "",
            x.direction,
            m(x.amount),
            x.type,
            x.purpose or "",
            x.project or "",
            x.sphere or "",
            "" if x.position is None else str(x.position),
            x.text,
        ]
        for x in ex.lines
    ]
    rows += [
        [],
        ["Summe Einnahmen", "", "", "", "", "", m(ex.totals["income"])],
        ["Summe Ausgaben", "", "", "", "", "", m(ex.totals["expense"])],
        ["Summe Geldtransit", "", "", "", "", "", m(ex.totals["transfer"])],
    ]
    preamble = reports._meta_rows("Export für die Steuerberatung", hint_lines(ex), ex.created)
    return reports.table_file(fmt, HEADERS, rows, preamble, sheet="Steuerberatung")
