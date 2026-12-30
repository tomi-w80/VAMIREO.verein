"""Datenübernahme: Stichtag und Abstimmungsprotokolle (Phase 0.9.0, V-I-06, AT-15, Entscheidungen M-1 bis M-8).

Ein Abstimmungsprotokoll stellt Vergleichswerte aus WISO (von Hand eingetragen) den Werten der Anwendung zum Stichtag
gegenüber (M-2). Anzahlen müssen genau, Beträge auf den Cent übereinstimmen; jede Abweichung und jede Zeile ohne
Vergleichswert braucht eine Begründung (M-3). Beim Vorlegen werden die Werte der Anwendung festgehalten; zwei
verschiedene Personen bestätigen, die vorlegende darf eine davon sein; mit der zweiten Bestätigung entsteht das PDF und
das Protokoll ist unveränderlich (M-4, Trigger in Migration 0033). Zurückweisen mit Grund macht wieder einen Entwurf
daraus. Der Stichtag ist eine eigene Einstellung (M-1) und muss ein Geschäftsjahresbeginn sein (M-8).

Die Werte der Anwendung beruhen auf den aktuellen Daten, ausgewertet zum Stichtag:
- Kontakte und Mitglieder ohne archivierte; aktiv ist, wer am Stichtag eingetreten und nicht ausgetreten ist
  (Austrittsdatum ist der letzte Tag, wie in der Mitgliederstatistik), ausgetreten, wessen Austritt vor dem Stichtag
  liegt.
- Je Beitrag (Pooleinträge der Art Beitrag) die am Stichtag gültigen Zuordnungen und deren Jahressumme: Betrag des
  Pooleintrags am Stichtag zuzüglich persönlichem Betrag, hochgerechnet auf zwölf Monate; einmalige mit ihrem Betrag.
- Kontakte mit am Stichtag gültiger Bankverbindung, am Stichtag gültige SEPA-Mandate.
- Je Vereinskonto und Kasse der Anfangsbestand am Stichtag: Anfangssaldo zuzüglich aller Buchungen vor dem Stichtag.
"""

from __future__ import annotations

import hashlib
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import utcnow
from app.domain.contributions import INTERVAL_MONTHS, Interval, rate_at
from app.models import (
    AccountTransaction,
    Contact,
    ContributionType,
    FinanceAccount,
    MemberBankAccount,
    MemberContribution,
    Reconciliation,
    SepaMandate,
    Setting,
    User,
)
from app.services import audit, billing, contributions, mandates, notifications, organization
from app.services import report_pdf as rpdf
from app.services import reports as rp
from app.services.audit import Actor

PERMISSION = "migration.reconcile"
MIN_REASON = 10
MAX_FREE_ROWS = 50
MAX_VALUE = Decimal("9999999999.99")
CENT = Decimal("0.01")

Unit = Literal["count", "amount"]
GROUPS = ("Kontakte und Mitglieder", "Beiträge", "Bankverbindungen und Mandate", "Vereinskonten und Kassen")
FREE_GROUP = "Weitere Vergleiche"
STATUS_LABELS = {"draft": "Entwurf", "submitted": "Vorgelegt", "confirmed": "Bestätigt"}
ROW_STATUS_LABELS = {"match": "stimmt überein", "deviation": "weicht ab", "missing": "nicht verglichen"}


# ------------------------------------------------------------------------------------------------ Einstellung

_SETTINGS_KEY = "migration"


class MigrationSettings(BaseModel):
    #: Stichtag der Übernahme (M-1, M-8): ein Geschäftsjahresbeginn
    cutoff_date: date | None = None


class MigrationSettingsIn(MigrationSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_settings(db: Session) -> MigrationSettings:
    row = db.get(Setting, _SETTINGS_KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return MigrationSettings.model_validate({k: v for k, v in data.items() if k in MigrationSettings.model_fields})


def settings_version(db: Session) -> int:
    row = db.get(Setting, _SETTINGS_KEY)
    return row.version if row else 0


def fiscal_start_problem(db: Session, d: date) -> str | None:
    month = organization.get_organization(db).fiscal_year_start_month
    if d.day != 1 or d.month != month:
        return f"Der Stichtag muss ein Geschäftsjahresbeginn sein (der 01.{month:02d}. eines Jahres)."
    return None


def save_settings(db: Session, body: MigrationSettingsIn, actor: Actor) -> None:
    row = db.get(Setting, _SETTINGS_KEY)
    if (row.version if row else 0) != body.version:
        raise conflict()
    if body.cutoff_date is not None:
        problem = fiscal_start_problem(db, body.cutoff_date)
        if problem:
            raise bad_request(problem, {"cutoff_date": "Einen Geschäftsjahresbeginn wählen"})
    old = get_settings(db)
    new = MigrationSettings(cutoff_date=body.cutoff_date)
    if row is None:
        db.add(Setting(key=_SETTINGS_KEY, value=new.model_dump(mode="json"), updated_by=actor.user_id))
    else:
        row.value, row.updated_by = new.model_dump(mode="json"), actor.user_id
    db.flush()
    if old != new:
        audit.record(
            db,
            "migration.settings_changed",
            actor,
            details={"cutoff_date": new.cutoff_date.isoformat() if new.cutoff_date else None},
        )


def hints(db: Session, cutoff: date) -> list[str]:
    """Hinweise zum Stichtag (M-8): Abrechnungsbeginn fehlt oder weicht ab, Stichtag kein Geschäftsjahresbeginn."""
    out: list[str] = []
    problem = fiscal_start_problem(db, cutoff)
    if problem:
        out.append(f"Der Stichtag {rp.fmt_date(cutoff)} ist kein Geschäftsjahresbeginn.")
    start = billing.get_settings(db).billing_start
    if start is None:
        out.append(
            "Der Abrechnungsbeginn (Beiträge → Einstellungen) ist nicht gesetzt: Die Anwendung würde auch Zeiträume "
            "vor dem Stichtag abrechnen."
        )
    elif start != cutoff:
        out.append(f"Der Abrechnungsbeginn ({rp.fmt_date(start)}) weicht vom Stichtag ({rp.fmt_date(cutoff)}) ab.")
    return out


# ------------------------------------------------------------------------------------------------ Werte


@dataclass
class AppRow:
    key: str
    group: str
    label: str
    unit: Unit
    app: Decimal | None


def _count(n: int) -> Decimal:
    return Decimal(n)


def app_rows(db: Session, cutoff: date) -> tuple[list[AppRow], list[str]]:
    """Feste Zeilen mit den Werten der Anwendung zum Stichtag (M-2) und Hinweise zur Berechnung."""
    notes: list[str] = []
    rows: list[AppRow] = []
    g_members, g_contrib, g_bank, g_accounts = GROUPS
    not_archived = Contact.archived_at.is_(None)

    contacts = db.execute(select(func.count()).select_from(Contact).where(not_archived)).scalar_one()
    members = list(
        db.execute(select(Contact.entry_date, Contact.exit_date).where(Contact.is_member.is_(True), not_archived)).all()
    )
    active = sum(1 for e, x in members if e is not None and e <= cutoff and (x is None or x >= cutoff))
    left = sum(1 for _e, x in members if x is not None and x < cutoff)
    rows += [
        AppRow("contacts", g_members, "Kontakte insgesamt (ohne archivierte)", "count", _count(contacts)),
        AppRow("members_total", g_members, "Mitglieder insgesamt (ohne archivierte)", "count", _count(len(members))),
        AppRow("members_active", g_members, "Mitglieder aktiv am Stichtag", "count", _count(active)),
        AppRow("members_left", g_members, "Mitglieder ausgetreten vor dem Stichtag", "count", _count(left)),
    ]

    types = list(
        db.scalars(
            select(ContributionType).where(ContributionType.kind == "contribution").order_by(ContributionType.name)
        )
    )
    assignments: dict[uuid.UUID, list[MemberContribution]] = defaultdict(list)
    for a in db.scalars(
        select(MemberContribution)
        .join(Contact, Contact.id == MemberContribution.contact_id)
        .where(
            not_archived,
            MemberContribution.valid_from <= cutoff,
            (MemberContribution.valid_to.is_(None)) | (MemberContribution.valid_to >= cutoff),
        )
    ):
        assignments[a.contribution_type_id].append(a)
    for t in types:
        items = assignments.get(t.id, [])
        if not items and not t.active:
            continue
        base = rate_at(contributions.rates_of(t), cutoff)
        if base is None and items:
            notes.append(f"Der Beitrag „{t.name}“ hat am Stichtag keinen Betrag; gerechnet wird nur der persönliche.")
        total = Decimal("0")
        for a in items:
            per_period = (base or Decimal("0")) + a.additional_amount
            months = INTERVAL_MONTHS.get(Interval(a.interval)) if a.interval != Interval.ONCE else None
            total += per_period if months is None else per_period * 12 / months
        rows += [
            AppRow(
                f"contribution:{t.id}:count",
                g_contrib,
                f"„{t.name}“: Zuordnungen am Stichtag",
                "count",
                _count(len(items)),
            ),  # fmt: skip
            AppRow(
                f"contribution:{t.id}:sum",
                g_contrib,
                f"„{t.name}“: Jahressumme am Stichtag",
                "amount",
                total.quantize(CENT),
            ),  # fmt: skip
        ]

    bank = db.execute(
        select(func.count(func.distinct(MemberBankAccount.contact_id)))
        .join(Contact, Contact.id == MemberBankAccount.contact_id)
        .where(
            not_archived,
            MemberBankAccount.erased_at.is_(None),
            (MemberBankAccount.valid_from.is_(None)) | (MemberBankAccount.valid_from <= cutoff),
            (MemberBankAccount.valid_to.is_(None)) | (MemberBankAccount.valid_to >= cutoff),
        )
    ).scalar_one()
    valid_mandates = 0
    for m in db.scalars(
        select(SepaMandate)
        .join(Contact, Contact.id == SepaMandate.contact_id)
        .where(not_archived, SepaMandate.erased_at.is_(None), SepaMandate.signed_on <= cutoff)
    ):
        if m.revoked_at is not None and (m.revoked_on is None or m.revoked_on <= cutoff):
            continue
        if m.mandate_type == "one_off" and m.use_count > 0:
            continue
        if cutoff > mandates.expires_on(m):
            continue
        valid_mandates += 1
    rows += [
        AppRow("bank_contacts", g_bank, "Kontakte mit gültiger Bankverbindung am Stichtag", "count", _count(bank)),
        AppRow("mandates_valid", g_bank, "Gültige SEPA-Mandate am Stichtag", "count", _count(valid_mandates)),
    ]

    sums = dict(
        db.execute(
            select(AccountTransaction.account_id, func.sum(AccountTransaction.amount))
            .where(AccountTransaction.booking_date < cutoff)
            .group_by(AccountTransaction.account_id)
        ).all()
    )
    for acc in db.scalars(
        select(FinanceAccount).where(FinanceAccount.opening_date <= cutoff).order_by(FinanceAccount.name)
    ):
        balance = (acc.opening_balance + (sums.get(acc.id) or Decimal("0"))).quantize(CENT)
        rows.append(
            AppRow(
                f"account:{acc.id}", g_accounts, f"{acc.name} ({acc.short_code}): Anfangsbestand", "amount", balance
            )  # fmt: skip
        )
    return rows, notes


# ------------------------------------------------------------------------------------------------ Eingaben


class EntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wiso: Decimal | None = None
    reason: str | None = Field(default=None, max_length=500)


class FreeRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=120)
    unit: Unit = "count"
    wiso: Decimal | None = None
    app: Decimal | None = None
    reason: str | None = Field(default=None, max_length=500)


class ReconciliationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=120)


class ReconciliationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=120)
    entries: dict[str, EntryIn] = Field(default_factory=dict)
    free_rows: list[FreeRowIn] = Field(default_factory=list, max_length=MAX_FREE_ROWS)
    version: int


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
    version: int


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _value(v: Decimal | None, unit: Unit, field: str) -> str | None:
    if v is None:
        return None
    try:
        if unit == "count":
            if v != v.to_integral_value() or v < 0 or v > MAX_VALUE:
                raise bad_request("Anzahlen sind ganze Zahlen ab 0.", {field: "Ganze Zahl ab 0 eingeben"})
            return str(int(v))
        if v != v.quantize(CENT) or abs(v) > MAX_VALUE:
            raise bad_request("Beträge haben höchstens zwei Nachkommastellen.", {field: "Betrag auf den Cent"})
        return f"{v.quantize(CENT)}"
    except InvalidOperation:
        raise bad_request("Ungültige Zahl.", {field: "Zahl eingeben"}) from None


def _dec(v: object) -> Decimal | None:
    return None if v is None or v == "" else Decimal(str(v))


def get(db: Session, rec_id: uuid.UUID) -> Reconciliation | None:
    return db.get(Reconciliation, rec_id)


def list_all(db: Session) -> list[Reconciliation]:
    return list(db.scalars(select(Reconciliation).order_by(Reconciliation.created_at.desc())))


def create(db: Session, body: ReconciliationCreate, actor: Actor) -> Reconciliation:
    cutoff = get_settings(db).cutoff_date
    if cutoff is None:
        raise bad_request("Legen Sie zuerst den Stichtag der Übernahme fest.", {"cutoff_date": "Stichtag festlegen"})
    title = body.title.strip()
    if not title:
        raise bad_request("Bitte eine Bezeichnung angeben.", {"title": "Bezeichnung angeben"})
    rec = Reconciliation(
        title=title, cutoff_date=cutoff, status="draft", entries={}, free_rows=[], created_by=actor.user_id
    )
    db.add(rec)
    db.flush()
    audit.record(db, "migration.reconciliation_created", actor, object_type="reconciliation", object_id=rec.id,
                 details={"cutoff_date": cutoff.isoformat()})  # fmt: skip
    return rec


def _require(rec: Reconciliation, status: str, version: int) -> None:
    if rec.version != version:
        raise conflict()
    if rec.status != status:
        raise conflict(f"Das Protokoll ist {STATUS_LABELS[rec.status].lower()}; diese Aktion ist nicht möglich.")


def update(db: Session, rec: Reconciliation, body: ReconciliationUpdate, actor: Actor) -> None:
    _require(rec, "draft", body.version)
    title = body.title.strip()
    if not title:
        raise bad_request("Bitte eine Bezeichnung angeben.", {"title": "Bezeichnung angeben"})
    units = {r.key: r.unit for r in app_rows(db, rec.cutoff_date)[0]}
    entries: dict[str, dict[str, str | None]] = {}
    for key, e in body.entries.items():
        if key not in units:
            raise bad_request(
                "Eine Zeile gibt es zum Stichtag nicht mehr. Bitte laden Sie die Ansicht neu.", {f"entries.{key}": ""}
            )
        wiso, reason = _value(e.wiso, units[key], f"entries.{key}.wiso"), _clean(e.reason)
        if wiso is not None or reason is not None:
            entries[key] = {"wiso": wiso, "reason": reason}
    free: list[dict[str, str | None]] = []
    for i, f in enumerate(body.free_rows):
        label = f.label.strip()
        if not label:
            raise bad_request("Freie Zeilen brauchen eine Bezeichnung.", {f"free_rows.{i}.label": "Bezeichnung"})
        free.append(
            {
                "label": label,
                "unit": f.unit,
                "wiso": _value(f.wiso, f.unit, f"free_rows.{i}.wiso"),
                "app": _value(f.app, f.unit, f"free_rows.{i}.app"),
                "reason": _clean(f.reason),
            }
        )
    rec.title, rec.entries, rec.free_rows, rec.updated_by = title, entries, free, actor.user_id
    db.flush()


# ------------------------------------------------------------------------------------------------ Ansicht


@dataclass
class ViewRow:
    key: str
    group: str
    label: str
    unit: Unit
    app: Decimal | None
    wiso: Decimal | None
    reason: str | None
    free: bool

    @property
    def difference(self) -> Decimal | None:
        if self.app is None or self.wiso is None:
            return None
        return self.wiso - self.app

    @property
    def status(self) -> str:
        if self.app is None or self.wiso is None:
            return "missing"
        return "match" if self.app == self.wiso else "deviation"

    @property
    def needs_reason(self) -> bool:
        return self.status != "match" and len((self.reason or "").strip()) < MIN_REASON


def _snapshot_rows(snapshot: dict) -> list[ViewRow]:
    return [
        ViewRow(
            r["key"],
            r["group"],
            r["label"],
            r["unit"],
            _dec(r["app"]),
            _dec(r["wiso"]),
            r.get("reason"),
            bool(r.get("free")),
        )  # fmt: skip
        for r in snapshot.get("rows", [])
    ]


def view_rows(db: Session, rec: Reconciliation) -> tuple[list[ViewRow], list[str]]:
    """Zeilen und Hinweise: vor dem Vorlegen live berechnet, danach aus den festgehaltenen Werten (M-4)."""
    if rec.snapshot is not None:
        return _snapshot_rows(rec.snapshot), list(rec.snapshot.get("hints", []))
    computed, notes = app_rows(db, rec.cutoff_date)
    out = [
        ViewRow(
            r.key,
            r.group,
            r.label,
            r.unit,
            r.app,
            _dec((rec.entries.get(r.key) or {}).get("wiso")),
            (rec.entries.get(r.key) or {}).get("reason"),
            False,
        )  # fmt: skip
        for r in computed
    ]
    for i, f in enumerate(rec.free_rows):
        out.append(
            ViewRow(
                f"free:{i}",
                FREE_GROUP,
                f["label"],
                f["unit"],
                _dec(f.get("app")),
                _dec(f.get("wiso")),
                f.get("reason"),
                True,
            )  # fmt: skip
        )
    return out, hints(db, rec.cutoff_date) + notes


def counts(rows: list[ViewRow]) -> dict[str, int]:
    out = {"match": 0, "deviation": 0, "missing": 0}
    for r in rows:
        out[r.status] += 1
    return out


# ------------------------------------------------------------------------------------------------ Ablauf


def _notify(db: Session, rec: Reconciliation, text: str, key: str) -> None:
    users = [u.id for u in notifications.users_with_permission(db, PERMISSION)]
    if users:
        notifications.notify(
            db, users, type="migration.reconciliation", text=text, dedup_key=key, link="/datenuebernahme"
        )


def submit(db: Session, rec: Reconciliation, version: int, actor: Actor) -> None:
    """Vorlegen: Begründungen prüfen, Werte der Anwendung festhalten (M-3, M-4)."""
    _require(rec, "draft", version)
    rows, notes = view_rows(db, rec)
    missing = [r.label for r in rows if r.needs_reason]
    if missing:
        raise bad_request(
            f"Für {len(missing)} Zeilen fehlt eine Begründung (mindestens {MIN_REASON} Zeichen): Bei jeder Abweichung "
            "und jeder Zeile ohne Vergleichswert ist sie Pflicht.",
            {"rows": "; ".join(missing[:10])},
            code="reasons_missing",
        )
    now = utcnow()
    billing_start = billing.get_settings(db).billing_start
    rec.snapshot = {
        "rows": [
            {
                "key": r.key,
                "group": r.group,
                "label": r.label,
                "unit": r.unit,
                "app": None if r.app is None else str(r.app),
                "wiso": None if r.wiso is None else str(r.wiso),
                "reason": r.reason,
                "free": r.free,
            }
            for r in rows
        ],
        "hints": notes,
        "billing_start": billing_start.isoformat() if billing_start else None,
    }
    rec.status, rec.submitted_at, rec.submitted_by, rec.updated_by = "submitted", now, actor.user_id, actor.user_id
    rec.first_confirmed_at = rec.first_confirmed_by = rec.second_confirmed_at = rec.second_confirmed_by = None
    db.flush()
    c = counts(rows)
    audit.record(
        db, "migration.reconciliation_submitted", actor, object_type="reconciliation", object_id=rec.id, details=c
    )
    _notify(
        db,
        rec,
        f"Abstimmungsprotokoll „{rec.title}“ (Stichtag {rp.fmt_date(rec.cutoff_date)}) liegt zur Bestätigung vor.",
        f"migration.submitted:{rec.id}:{now.isoformat()}",
    )


def _name(db: Session, user_id: uuid.UUID | None) -> str:
    u = db.get(User, user_id) if user_id else None
    return u.display_name if u else "unbekannt"


def confirm(db: Session, rec: Reconciliation, version: int, actor: Actor) -> None:
    """Bestätigen: zwei verschiedene Personen; mit der zweiten entsteht das PDF (M-4)."""
    _require(rec, "submitted", version)
    now = utcnow()
    if rec.first_confirmed_by is None:
        rec.first_confirmed_at, rec.first_confirmed_by = now, actor.user_id
        rec.updated_by = actor.user_id
        db.flush()
        audit.record(
            db,
            "migration.reconciliation_confirmed",
            actor,
            object_type="reconciliation",
            object_id=rec.id,
            details={"step": 1},
        )
        return
    if rec.first_confirmed_by == actor.user_id:
        raise conflict(
            "Sie haben dieses Protokoll bereits bestätigt. Die zweite Bestätigung muss eine andere Person erteilen."
        )
    rec.second_confirmed_at, rec.second_confirmed_by = now, actor.user_id
    rec.confirmed_names = [
        {"name": _name(db, rec.first_confirmed_by), "at": (rec.first_confirmed_at or now).isoformat()},
        {"name": _name(db, actor.user_id), "at": now.isoformat()},
    ]
    data = pdf_bytes(db, rec, _name(db, rec.submitted_by))
    rec.pdf, rec.pdf_sha256 = data, hashlib.sha256(data).hexdigest()
    rec.status, rec.updated_by = "confirmed", actor.user_id
    db.flush()
    audit.record(db, "migration.reconciliation_confirmed", actor, object_type="reconciliation", object_id=rec.id,
                 details={"step": 2, "pdf_sha256": rec.pdf_sha256})  # fmt: skip
    _notify(
        db,
        rec,
        f"Abstimmungsprotokoll „{rec.title}“ (Stichtag {rp.fmt_date(rec.cutoff_date)}) ist bestätigt.",
        f"migration.confirmed:{rec.id}",
    )


def reject(db: Session, rec: Reconciliation, body: ReasonIn, actor: Actor) -> None:
    """Zurückweisen mit Grund: wieder ein Entwurf, festgehaltene Werte und Bestätigungen entfallen (M-4)."""
    _require(rec, "submitted", body.version)
    reason = body.reason.strip()
    if len(reason) < MIN_REASON:
        raise bad_request(
            f"Bitte begründen Sie die Zurückweisung (mindestens {MIN_REASON} Zeichen).", {"reason": "Grund angeben"}
        )
    rec.status, rec.snapshot = "draft", None
    rec.submitted_at = rec.submitted_by = None
    rec.first_confirmed_at = rec.first_confirmed_by = None
    rec.rejected_at, rec.rejected_by, rec.reject_reason = utcnow(), actor.user_id, reason
    rec.updated_by = actor.user_id
    db.flush()
    audit.record(db, "migration.reconciliation_rejected", actor, object_type="reconciliation", object_id=rec.id)


def delete(db: Session, rec: Reconciliation, version: int, actor: Actor) -> None:
    _require(rec, "draft", version)
    rec_id = rec.id
    db.delete(rec)
    db.flush()
    audit.record(db, "migration.reconciliation_deleted", actor, object_type="reconciliation", object_id=rec_id)


# ------------------------------------------------------------------------------------------------ PDF


def fmt_value(v: Decimal | None, unit: Unit) -> str:
    if v is None:
        return "–"
    if unit == "count":
        return str(int(v))
    return rp.fmt_money(v)


def _fmt_diff(v: Decimal | None, unit: Unit) -> str:
    if v is None or v == 0:
        return ""
    s = fmt_value(abs(v), unit)
    return f"+{s}" if v > 0 else f"−{s}"


def pdf_bytes(db: Session, rec: Reconciliation, submitted_name: str) -> bytes:
    rows, notes = view_rows(db, rec)
    c = counts(rows)
    snap = rec.snapshot or {}
    billing_start = snap.get("billing_start")
    subtitle = [
        f"Bezeichnung: {rec.title}",
        f"Stichtag der Übernahme: {rp.fmt_date(rec.cutoff_date)}",
        "Abrechnungsbeginn: " + (rp.fmt_date(date.fromisoformat(billing_start)) if billing_start else "nicht gesetzt"),
        f"Vorgelegt von {submitted_name} am {rp.created_label(rec.submitted_at)}",
        f"{len(rows)} Zeilen: {c['match']} stimmen überein, {c['deviation']} weichen ab, "
        f"{c['missing']} nicht verglichen",
    ]
    sections: list[rpdf.Section] = []
    if notes:
        sections.append(rpdf.Section(heading="Hinweise", notes=notes))
    for group in (*GROUPS, FREE_GROUP):
        items = [r for r in rows if r.group == group]
        if not items:
            continue
        body = [
            [
                r.label,
                fmt_value(r.wiso, r.unit),
                fmt_value(r.app, r.unit),
                _fmt_diff(r.difference, r.unit),
                ROW_STATUS_LABELS[r.status],
                r.reason or "",
            ]  # fmt: skip
            for r in items
        ]
        table = rpdf.Table(
            ["Bezeichnung", "WISO", "VAMIREO.verein", "Abweichung", "Ergebnis", "Begründung"],
            body,
            "lrrrll",
            widths=["27%", "11%", "11%", "10%", "11%", "30%"],
        )
        sections.append(rpdf.Section(heading=group, table=table))
    names = rec.confirmed_names or []
    sections.append(
        rpdf.Section(
            heading="Bestätigung",
            paragraphs=[
                "Die Unterzeichnenden bestätigen, dass die Vergleichswerte aus WISO zum Stichtag eingetragen und die "
                "Abweichungen geprüft und begründet sind.",
                *[
                    f"{i}. Bestätigung: {n['name']} am {rp.created_label(datetime.fromisoformat(n['at']))}"
                    for i, n in enumerate(names, start=1)
                ],
            ],
            notes=[
                "Die Werte der Anwendung wurden beim Vorlegen festgehalten. Das Protokoll ist nach der zweiten "
                "Bestätigung unveränderlich gespeichert."
            ],
        )
    )
    return rpdf.render(
        org_name=rpdf.org_header(db),
        title="Abstimmungsprotokoll Datenübernahme",
        subtitle_lines=subtitle,
        created=rp.created_label(),
        sections=sections,
        landscape=True,
    )
