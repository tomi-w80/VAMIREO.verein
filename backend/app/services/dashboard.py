"""Übersicht (Dashboard, V-UI-03, ab 0.7.2): Kennzahlen je Recht mit Sprung in die gefilterte Liste.

Jede Kachel erscheint nur mit dem Recht, das auch die Zielliste verlangt; ein Verweis entsteht nur, wenn die
Person die Zielseite öffnen darf. Verweise sind Pfade der Oberfläche ohne den Präfix „/app“.
Alle Zahlen werden bei jedem Aufruf neu berechnet (kein Zwischenspeicher).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlencode

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authz.principal import Principal
from app.core.time import berlin_today, format_berlin
from app.models import (
    BankSyncRun,
    Contact,
    ContributionChangeRequest,
    DirectDebitBatch,
    DirectDebitItem,
    FinanceAccount,
    MembershipApplication,
    StatementImport,
)
from app.models.portal import OPEN_APPLICATION_STATUSES, OPEN_CHANGE_STATUSES
from app.services import accounting, budgets, finance, periods, reports
from app.services import dunning as dunning_svc
from app.services import members as members_svc

#: Zeitraum für anstehende Ein- und Austritte: heute und die folgenden 30 Tage (DB-1)
UPCOMING_DAYS = 30
#: Höchstzahl der Zahlungseingänge, die für die Kachel gezählt werden (mehr wird als „mehr als …“ gezeigt)
INCOMING_LIMIT = 1000

MEMBERS_PERMS = ("members.read",)
RECEIVABLE_PERMS = ("receivables.read", "receivables.manage")
DEBIT_PERMS = ("finance.read", "finance.debits.prepare", "finance.debits.approve")
ACCOUNT_PERMS = ("finance.read",)
RESULT_PERMS = ("accounting.read", "accounting.write", "accounting.finalize", "accounting.close", "accounting.export")
BOOKING_PERMS = ("accounting.read", "accounting.write", "accounting.master_data", "accounting.finalize")
APPLICATION_PERMS = ("portal.applications",)
BUDGET_PERMS = (
    "accounting.read",
    "accounting.write",
    "accounting.master_data",
    "accounting.finalize",
    "accounting.close",
    "accounting.export",
)
ALL_PERMS = tuple(
    dict.fromkeys(
        MEMBERS_PERMS
        + RECEIVABLE_PERMS
        + DEBIT_PERMS
        + ACCOUNT_PERMS
        + RESULT_PERMS
        + BOOKING_PERMS
        + APPLICATION_PERMS
        + BUDGET_PERMS
    )
)


@dataclass
class Metric:
    label: str
    count: int | None = None
    amount: Decimal | None = None
    day: date | None = None
    link: str | None = None
    note: str | None = None
    #: hervorheben, weil Handlungsbedarf besteht (z. B. überfällige Rechnungen)
    attention: bool = False


@dataclass
class Tile:
    key: str
    title: str
    metrics: list[Metric] = field(default_factory=list)
    link: str | None = None
    note: str | None = None


@dataclass
class Dashboard:
    today: date
    tiles: list[Tile]


def _any(principal: Principal, perms: tuple[str, ...]) -> bool:
    return any(principal.holds(p) for p in perms)


def _url(path: str, **params: str) -> str:
    return f"{path}?{urlencode(params)}" if params else path


def _de(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def _members(db: Session, principal: Principal, today: date) -> list[Tile]:
    status = members_svc.status_expr(today)
    active = db.scalar(select(func.count()).select_from(Contact).where(status == "active")) or 0
    until = today + timedelta(days=UPCOMING_DAYS)
    base = select(func.count()).select_from(Contact).where(Contact.is_member.is_(True), Contact.archived_at.is_(None))
    entries = db.scalar(base.where(Contact.entry_date > today, Contact.entry_date <= until)) or 0
    exits = db.scalar(base.where(Contact.exit_date >= today, Contact.exit_date <= until)) or 0
    tomorrow = today + timedelta(days=1)
    return [
        Tile(
            "members",
            "Aktive Mitglieder",
            [Metric("aktiv", count=active, link=_url("/mitglieder", status="active"))],
            note=f"Stichtag {_de(today)}",
        ),
        Tile(
            "member_changes",
            "Anstehende Ein- und Austritte",
            [
                Metric(
                    "Eintritte",
                    count=entries,
                    link=_url("/mitglieder", entry_from=tomorrow.isoformat(), entry_to=until.isoformat()),
                ),
                Metric(
                    "Austritte",
                    count=exits,
                    link=_url("/mitglieder", exit_from=today.isoformat(), exit_to=until.isoformat()),
                ),
            ],
            note=f"bis {_de(until)}; das Austrittsdatum ist der letzte Tag der Mitgliedschaft",
        ),
    ]


def _receivables(db: Session, principal: Principal) -> Tile:
    path = "/finanzen/offene-posten"
    _, open_n, open_sum, _ = finance.list_receivables(db, state="open", page_size=1)
    _, due_n, due_sum, _ = finance.list_receivables(db, state="overdue", page_size=1)
    metrics = [
        Metric("offen", count=open_n, amount=open_sum, link=_url(path, state="open")),
        Metric("davon überfällig", count=due_n, amount=due_sum, link=_url(path, state="overdue"), attention=due_n > 0),
    ]
    incoming = finance.open_incoming(db, limit=INCOMING_LIMIT + 1)
    more = len(incoming) > INCOMING_LIMIT
    incoming = incoming[:INCOMING_LIMIT]
    metrics.append(
        Metric(
            "Zahlungseingänge ohne Rechnung",
            count=len(incoming),
            amount=sum((rest for _, rest in incoming), Decimal("0.00")),
            link="/finanzen/zuordnung" if principal.holds("receivables.manage") else None,
            note=f"mehr als {INCOMING_LIMIT}" if more else "nicht zugeordneter Rest",
            attention=bool(incoming),
        )
    )
    return Tile("receivables", "Offene Forderungen", metrics, note="festgeschriebene Rechnungen, Stand heute")


def _debits(db: Session, principal: Principal) -> Tile:
    pending = (
        select(
            DirectDebitBatch.status, func.count(func.distinct(DirectDebitBatch.id)), func.sum(DirectDebitItem.amount)
        )
        .join(DirectDebitItem, DirectDebitItem.batch_id == DirectDebitBatch.id)
        .where(DirectDebitBatch.status.in_(("prepared", "approved", "exported")), DirectDebitItem.status == "pending")
        .group_by(DirectDebitBatch.status)
    )
    rows = {st: (int(n), Decimal(total or 0).quantize(Decimal("0.01"))) for st, n, total in db.execute(pending)}
    nxt = db.scalar(
        select(func.min(DirectDebitBatch.collection_date)).where(
            DirectDebitBatch.status.in_(("prepared", "approved", "exported"))
        )
    )
    link = "/finanzen/lastschriften" if principal.holds("finance.read") else None
    labels = {
        "prepared": "vorbereitet, Freigabe offen",
        "approved": "freigegeben, Datei noch nicht erzeugt",
        "exported": "an die Bank übergeben, Einzug offen",
    }
    metrics = [
        Metric(
            label, count=rows.get(st, (0, Decimal("0.00")))[0], amount=rows.get(st, (0, Decimal("0.00")))[1], link=link
        )
        for st, label in labels.items()
    ]
    metrics.append(Metric("nächster Einzugstermin", day=nxt, link=link))
    return Tile("debits", "Geplante Lastschriften", metrics, note="Stapel mit noch offenen Einzügen")


def _updated(db: Session) -> dict[uuid.UUID, datetime]:
    out: dict[uuid.UUID, datetime] = {}
    imports = select(StatementImport.account_id, func.max(StatementImport.applied_at)).where(
        StatementImport.status == "applied"
    )
    runs = select(BankSyncRun.finance_account_id, func.max(BankSyncRun.finished_at)).where(
        BankSyncRun.state == "completed", BankSyncRun.finance_account_id.is_not(None)
    )
    for q, col in ((imports, StatementImport.account_id), (runs, BankSyncRun.finance_account_id)):
        for acc_id, at in db.execute(q.group_by(col)):
            if acc_id is not None and at is not None and (acc_id not in out or at > out[acc_id]):
                out[acc_id] = at
    return out


def _eur(value: Decimal) -> str:
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} €"


def _accounts(db: Session) -> Tile:
    accs = list(
        db.scalars(
            select(FinanceAccount).where(FinanceAccount.active).order_by(FinanceAccount.kind, FinanceAccount.name)
        )
    )
    bal = finance.balances(db, [a.id for a in accs])
    updated = _updated(db)
    fresh = dunning_svc.freshness(db)
    metrics = []
    for a in accs:
        amount, last = bal.get(a.id, (a.opening_balance, None))
        parts = [f"letzte Buchung {_de(last)}" if last else "noch keine Buchung"]
        if a.kind == "bank":
            at = updated.get(a.id)
            parts.append(f"Umsätze übernommen {format_berlin(at)}" if at else "noch kein Kontoauszug übernommen")
            if a.bank_balance is not None and a.bank_balance_date is not None:  # FT-4
                parts.append(f"laut Bank {_eur(a.bank_balance)} am {_de(a.bank_balance_date)}")
                diff = finance.bank_balance_difference(db, a)
                if diff:
                    parts.append(f"Abweichung {_eur(diff)}")
        metrics.append(Metric(a.name, amount=amount, day=last, link=f"/finanzen/konten/{a.id}", note="; ".join(parts)))
    note = None if accs else "Noch keine aktiven Konten angelegt."
    if fresh.stale:
        note = f"Die Bankumsätze sind älter als {dunning_svc.dom.STALE_DAYS} Tage. Bitte Kontoauszug importieren."
    return Tile("accounts", "Kontostände", metrics, note=note)


def _result(db: Session, today: date) -> Tile:
    start_month = periods.fiscal_year_start_month(db)
    year = periods.fiscal_year_of(today, start_month)
    ov = reports.year_overview(db, year)
    income = sum(ov.income_total, Decimal("0.00"))
    expense = sum(ov.expense_total, Decimal("0.00"))
    link = "/finanzen/auswertungen"
    return Tile(
        "result",
        "Einnahmen und Ausgaben",
        [
            Metric("Einnahmen", amount=income, link=link),
            Metric("Ausgaben", amount=expense, link=link),
            Metric("Ergebnis", amount=income - expense, link=link),
        ],
        note=f"Geschäftsjahr {_de(ov.date_from)} bis {_de(ov.date_to)}; ohne Umbuchungen und Stornos",
    )


def _bookings(db: Session) -> Tile:
    _, _, counts = accounting.list_bookings(db, accounting.BookingFilter(), limit=1)
    _, missing, _ = accounting.list_bookings(db, accounting.BookingFilter(receipt="missing"), limit=1)
    path = "/finanzen/buchungen"
    open_n, partial_n = counts.get("open", 0), counts.get("partial", 0)
    return Tile(
        "bookings",
        "Buchhaltung",
        [
            Metric("Umsätze ohne Zuordnung", count=open_n, link=_url(path, status="open"), attention=open_n > 0),
            Metric("teilweise zugeordnet", count=partial_n, link=_url(path, status="partial"), attention=partial_n > 0),
            Metric("fehlende Belege", count=missing, link=_url(path, receipt="missing"), attention=missing > 0),
        ],
        note="alle Zeiträume",
    )


def _applications(db: Session) -> Tile:
    apps = (
        db.scalar(
            select(func.count())
            .select_from(MembershipApplication)
            .where(MembershipApplication.status.in_(OPEN_APPLICATION_STATUSES))
        )
        or 0
    )
    changes = (
        db.scalar(
            select(func.count())
            .select_from(ContributionChangeRequest)
            .where(ContributionChangeRequest.status.in_(OPEN_CHANGE_STATUSES))
        )
        or 0
    )
    return Tile(
        "applications",
        "Offene Anträge",
        [
            Metric("Aufnahmeanträge", count=apps, link="/mitglieder/antraege", attention=apps > 0),
            Metric("Beitragsänderungen", count=changes, link="/mitglieder/beitragsaenderungen", attention=changes > 0),
        ],
        note="eingegangen, in Prüfung oder mit Rückfrage",
    )


def _budgets(db: Session, today: date) -> Tile | None:
    """Ausgabenbudgets an der Warnschwelle oder überschritten (0.7.6, BU-3); nur wenn Budgets geplant sind."""
    year = periods.fiscal_year_of(today, periods.fiscal_year_start_month(db))
    warn_n, over_n, total = budgets.attention_count(db, year)
    if total == 0:
        return None
    link = _url("/finanzen/budgets", year=str(year))
    return Tile(
        "budgets",
        "Budgets",
        [
            Metric("überschritten", count=over_n, link=link, attention=over_n > 0),
            Metric(
                f"ab {budgets.get_settings(db).warn_percent} % ausgeschöpft",
                count=warn_n,
                link=link,
                attention=warn_n > 0,
            ),
            Metric("Budgets im Geschäftsjahr", count=total, link=link),
        ],
        note=f"Ausgaben, Geschäftsjahr {year}",
    )


def build(db: Session, principal: Principal, today: date | None = None) -> Dashboard:
    today = today or berlin_today()
    tiles: list[Tile] = []
    if _any(principal, MEMBERS_PERMS):
        tiles += _members(db, principal, today)
    if _any(principal, RECEIVABLE_PERMS):
        tiles.append(_receivables(db, principal))
    if _any(principal, DEBIT_PERMS):
        tiles.append(_debits(db, principal))
    if _any(principal, ACCOUNT_PERMS):
        tiles.append(_accounts(db))
    if _any(principal, RESULT_PERMS):
        tiles.append(_result(db, today))
    if _any(principal, BOOKING_PERMS):
        tiles.append(_bookings(db))
    if _any(principal, APPLICATION_PERMS):
        tiles.append(_applications(db))
    if _any(principal, BUDGET_PERMS) and (tile := _budgets(db, today)) is not None:
        tiles.append(tile)
    return Dashboard(today, tiles)
