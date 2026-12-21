"""Rechnungsentwürfe (Phase 0.3.1, V-B-04): „Die nächste Rechnung erzeugt sich selbst“.

Festlegung des Vereins vom 21.12.2026 (B-12): Die fällige Rechnung entsteht automatisch als **Entwurf**. Sie wird
geprüft und freigegeben; erst danach folgen Festschreibung mit Nummer, PDF und Versand (0.3.3).

Ablauf je Zuordnung mit „Nächste Rechnung“ ≤ heute (Europe/Berlin):

1. Für jeden fälligen Zeitraum entsteht ein Entwurf über Betrag des Pooleintrags am Rechnungsdatum plus
   zzgl. Betrag (AT-02); danach rückt „Nächste Rechnung“ um ein Intervall weiter. Bei Abrechnung nach
   Geschäftsjahr (B-4) folgen die Zeiträume dem Raster des Geschäftsjahres; ein unterjährig beginnender
   Zeitraum wird nach der Regel des Pooleintrags anteilig berechnet.
2. Je Zuordnung und Zeitraumbeginn höchstens eine nicht verworfene Rechnung: Zeilensperre mit SKIP LOCKED und ein
   partieller Unique-Index verhindern Doppelabrechnung, auch wenn der tägliche Lauf und „Fällige jetzt erzeugen“
   gleichzeitig laufen (AT-03).
3. **Keine Rechnung über 0,00 €** (Festlegung B-10 vom 21.12.2026): Beitragsfreie Zeiträume, z. B. bei
   Ehrenmitgliedern, werden ohne Rechnung übersprungen; „Nächste Rechnung“ rückt trotzdem weiter.
4. **Vier-Augen-Prinzip** (Festlegung B-11 vom 21.12.2026): einschaltbar mit dem Recht ``billing.settings``,
   zunächst aus. Eingeschaltet darf nicht freigeben, wer den Entwurf von Hand erzeugt oder neu berechnet hat oder
   die zugrunde liegende Zuordnung zuletzt geändert hat (``preparers``).
5. **Abrechnungsbeginn** (Festlegung B-15 vom 21.12.2026: Neubeginn ab Stichtag): Zeiträume, die vor dem
   eingestellten Stichtag beginnen, gehören zum Altbestand aus WISO. Sie werden nicht abgerechnet; „Nächste
   Rechnung“ rückt über sie hinweg, und der Lauf zählt sie. Ohne Stichtag gilt das nicht.
6. Es wird **nichts stillschweigend entschieden**. Ohne Betrag am Rechnungsdatum, bei
   archiviertem Mitglied oder Zahler und bei mehr als ``MAX_BACKLOG`` nachzuholenden Zeiträumen ab dem
   Abrechnungsbeginn entsteht kein Entwurf; „Nächste Rechnung“ bleibt stehen und der Fall erscheint als Hinweis.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today, utcnow
from app.domain import contributions as dom
from app.models import Contact, Invoice, MemberContribution, Setting
from app.services import audit, notifications
from app.services.audit import Actor
from app.services.contributions import fiscal_year_start, rates_of, schedule_of

STATUS_LABELS = {"draft": "Entwurf", "approved": "freigegeben", "discarded": "verworfen"}
ORIGIN_LABELS = {"automatic": "automatisch", "manual": "von Hand angestoßen"}

ISSUE_LABELS = {
    "missing_rate": "Kein Betrag am Rechnungsdatum",
    "archived": "Kontakt archiviert",
    "payer_archived": "Zahler archiviert",
    "backlog": "Zu viele offene Zeiträume",
}


@dataclass(frozen=True)
class Planned:
    period_start: date
    period_end: date
    base_amount: Decimal
    additional_amount: Decimal
    total: Decimal
    share: dom.Share | None = None

    @property
    def free(self) -> bool:
        """Beitragsfreier Zeitraum: keine Rechnung über 0,00 € (B-10)."""
        return self.total == 0


@dataclass(frozen=True)
class Issue:
    assignment_id: uuid.UUID
    contact_id: uuid.UUID
    contribution_type_name: str
    period_start: date
    code: str
    message: str


@dataclass
class Plan:
    planned: list[Planned] = field(default_factory=list)
    issue: Issue | None = None
    schedule: dom.Schedule = dom.INDIVIDUAL
    #: Zeiträume vor dem Abrechnungsbeginn: nicht abrechnen, nur überspringen (B-15)
    before_start: list[date] = field(default_factory=list)


def _issue(a: MemberContribution, start: date, code: str, message: str) -> Issue:
    return Issue(a.id, a.contact_id, a.contribution_type.name, start, code, message)


def _plan_period(a: MemberContribution, start: date, base: Decimal, schedule: dom.Schedule) -> Planned:
    part = dom.share(start, a.interval, schedule)
    amounts = dom.period_amounts(base, a.additional_amount, part, schedule)
    return Planned(
        start,
        dom.period_end(start, a.interval, a.anchor_day, schedule),
        amounts.base,
        amounts.additional,
        amounts.total,
        part,
    )


def plan_assignment(
    db: Session,
    a: MemberContribution,
    today: date,
    fy_start: int | None = None,
    billing_start: date | None = None,
) -> Plan:
    """Fällige Zeiträume einer Zuordnung mit Beträgen; ändert nichts. ``billing_start``: Abrechnungsbeginn (B-15)."""
    if a.next_invoice_date is None:
        return Plan()
    schedule = schedule_of(a.contribution_type, fiscal_year_start(db) if fy_start is None else fy_start)
    due = dom.due_periods(
        a.next_invoice_date, a.interval, a.anchor_day, a.valid_to, today, schedule=schedule, not_before=billing_start
    )
    result = Plan(schedule=schedule, before_start=list(due.before_start))
    if due.backlog_exceeded:
        result.issue = _issue(
            a,
            due.before_start[-1] if due.before_start else a.next_invoice_date,
            "backlog",
            f"Mehr als {dom.MAX_BACKLOG} Zeiträume wären nachzuholen. Bitte „Nächste Rechnung“ der Zuordnung "
            "oder den Abrechnungsbeginn prüfen; es wurde nichts erzeugt.",
        )
        return result
    if not due.starts:
        return result
    contact = db.get(Contact, a.contact_id)
    if contact is None or contact.archived_at is not None:
        result.issue = _issue(a, due.starts[0], "archived", "Das Mitglied ist archiviert.")
        return result
    if a.payer_contact_id is not None:
        payer = db.get(Contact, a.payer_contact_id)
        if payer is None or payer.archived_at is not None:
            result.issue = _issue(a, due.starts[0], "payer_archived", "Der abweichende Zahler ist archiviert.")
            return result
    rates = rates_of(a.contribution_type)
    for start in due.starts:
        base = dom.rate_at(rates, start)
        if base is None:
            result.issue = _issue(
                a, start, "missing_rate", f"„{a.contribution_type.name}“ hat am {start:%d.%m.%Y} keinen Betrag."
            )
            break
        result.planned.append(_plan_period(a, start, base, schedule))
    return result


def _due_query(today: date) -> Select[Any]:
    return (
        select(MemberContribution)
        .where(MemberContribution.next_invoice_date.is_not(None), MemberContribution.next_invoice_date <= today)
        .order_by(MemberContribution.next_invoice_date, MemberContribution.id)
    )


@dataclass
class Preview:
    planned: list[tuple[MemberContribution, Planned]]
    issues: list[Issue]
    #: Zeiträume vor dem Abrechnungsbeginn, die der Lauf überspringt (B-15)
    before_start: int = 0


def preview(db: Session, today: date | None = None) -> Preview:
    """Was der nächste Lauf erzeugen würde, und welche Fälle er auslassen würde (ohne Änderung)."""
    today = today or berlin_today()
    out = Preview([], [])
    fy_start = fiscal_year_start(db)
    billing_start = get_settings(db).billing_start
    for a in db.execute(_due_query(today)).unique().scalars():
        p = plan_assignment(db, a, today, fy_start, billing_start)
        out.planned.extend((a, x) for x in p.planned)
        out.before_start += len(p.before_start)
        if p.issue:
            out.issues.append(p.issue)
    return out


@dataclass
class GenerationResult:
    created: int = 0
    already_billed: int = 0
    issues: list[Issue] = field(default_factory=list)
    skipped_locked: int = 0
    #: beitragsfreie Zeiträume, für die keine Rechnung entstand (B-10)
    free_periods: int = 0
    #: Zeiträume vor dem Abrechnungsbeginn, ohne Rechnung übersprungen (B-15)
    before_start: int = 0


def _exists_for_period(db: Session, assignment_id: uuid.UUID, start: date) -> bool:
    return bool(
        db.execute(
            select(
                exists().where(
                    Invoice.member_contribution_id == assignment_id,
                    Invoice.period_start == start,
                    Invoice.status != "discarded",
                )
            )
        ).scalar()
    )


def generate(db: Session, actor: Actor, *, origin: str, today: date | None = None) -> GenerationResult:
    """Erzeugt die fälligen Entwürfe in der laufenden Transaktion (Commit durch den Aufrufer)."""
    today = today or berlin_today()
    result = GenerationResult()
    fy_start = fiscal_year_start(db)
    billing_start = get_settings(db).billing_start
    candidates = db.execute(_due_query(today).with_only_columns(MemberContribution.id)).scalars().all()
    for assignment_id in candidates:
        # Einzeln sperren: Was ein paralleler Lauf gerade bearbeitet, wird übersprungen statt doppelt abgerechnet.
        a = (
            db.execute(
                select(MemberContribution)
                .where(MemberContribution.id == assignment_id)
                .with_for_update(of=MemberContribution, skip_locked=True)
                .execution_options(populate_existing=True)
            )
            .unique()
            .scalar_one_or_none()
        )
        if a is None:
            result.skipped_locked += 1
            continue
        # populate_existing: Stand nach der Sperre (ein paralleler Lauf kann das Datum weitergesetzt haben)
        p = plan_assignment(db, a, today, fy_start, billing_start)
        if p.issue:
            result.issues.append(p.issue)
        for start in p.before_start:  # Altbestand (B-15): nicht abrechnen, nur weiterrücken
            result.before_start += 1
            a.next_invoice_date = dom.following(start, a.interval, a.anchor_day, a.valid_to, p.schedule)
        for x in p.planned:
            if x.free:
                result.free_periods += 1
            elif _exists_for_period(db, a.id, x.period_start):
                result.already_billed += 1
            else:
                db.add(_new_invoice(db, a, x, actor, origin))
                result.created += 1
            a.next_invoice_date = dom.following(x.period_start, a.interval, a.anchor_day, a.valid_to, p.schedule)
        if p.planned or p.before_start:
            db.flush()
    if result.created or result.free_periods or result.before_start:
        audit.record(
            db,
            "billing.drafts_generated",
            actor,
            details={
                "created": result.created,
                "free_periods": result.free_periods,
                "before_start": result.before_start,
                "origin": origin,
                "issues": len(result.issues),
            },
            system=actor.user_id is None,
        )
    if result.created:
        _notify(db, result.created, today)
    return result


def _new_invoice(db: Session, a: MemberContribution, x: Planned, actor: Actor, origin: str) -> Invoice:
    inv = Invoice(
        member_contribution_id=a.id,
        contact_id=a.contact_id,
        created_by=actor.user_id,
        origin=origin,
        status="draft",
        period_start=x.period_start,
        invoice_date=x.period_start,
    )
    _apply_amounts(inv, a, x)
    return inv


def _apply_amounts(inv: Invoice, a: MemberContribution, x: Planned) -> None:
    inv.recipient_contact_id = a.payer_contact_id or a.contact_id
    inv.contribution_type_id = a.contribution_type_id
    inv.interval = a.interval
    inv.period_end = x.period_end
    inv.base_amount = x.base_amount
    inv.additional_amount = x.additional_amount
    inv.total = x.total
    inv.share_numerator = x.share.numerator if x.share else None
    inv.share_denominator = x.share.denominator if x.share else None
    inv.share_unit = x.share.unit if x.share else None
    inv.payment_term_id = a.payment_term_id
    inv.text_template_id = a.text_template_id
    inv.due_date = inv.invoice_date + timedelta(days=a.payment_term.due_days) if a.payment_term else None


def _notify(db: Session, created: int, today: date) -> None:
    users = {
        u.id for perm in ("billing.prepare", "billing.approve") for u in notifications.users_with_permission(db, perm)
    }
    if not users:
        return
    open_drafts = db.execute(select(func.count()).where(Invoice.status == "draft")).scalar_one()
    notifications.notify(
        db,
        sorted(users),
        type="billing.drafts",
        text=f"{created} neue Rechnungsentwürfe, insgesamt {open_drafts} warten auf Prüfung und Freigabe.",
        dedup_key=f"billing.drafts:{today.isoformat()}:{open_drafts}",
        link="/abrechnung",
    )


# ------------------------------------------------------------------------------------------ Bearbeitung


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


class DiscardIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)
    #: „Nächste Rechnung“ der Zuordnung auf diesen Zeitraum zurücksetzen, damit er neu abgerechnet wird
    rebill: bool = False


def _check_version(inv: Invoice, version: int) -> None:
    if inv.version != version:
        raise conflict()


def recalculate(db: Session, inv: Invoice, version: int, actor: Actor) -> bool:
    """Entwurf mit dem aktuellen Stand von Pool und Zuordnung neu berechnen. Gibt zurück, ob sich etwas änderte."""
    _check_version(inv, version)
    if inv.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich neu berechnen. Bitte zuerst die Freigabe zurücknehmen.")
    a = inv.assignment
    base = dom.rate_at(rates_of(a.contribution_type), inv.invoice_date)
    if base is None:
        raise bad_request(f"„{a.contribution_type.name}“ hat am {inv.invoice_date:%d.%m.%Y} keinen Betrag.")
    x = _plan_period(a, inv.period_start, base, schedule_of(a.contribution_type, fiscal_year_start(db)))
    if x.free:
        raise bad_request("Der Betrag wäre 0,00 €; dafür entsteht keine Rechnung (B-10). Bitte den Entwurf verwerfen.")
    tracked = (
        "recipient_contact_id",
        "base_amount",
        "additional_amount",
        "total",
        "payment_term_id",
        "due_date",
        "text_template_id",
        "period_end",
        "interval",
        "share_numerator",
        "share_denominator",
        "share_unit",
    )
    before = {c: getattr(inv, c) for c in tracked}
    _apply_amounts(inv, a, x)
    changed = [c for c in tracked if getattr(inv, c) != before[c]]
    if not changed:
        return False
    inv.updated_by = inv.recalculated_by = actor.user_id
    db.flush()
    audit.record(
        db, "invoice.recalculated", actor, object_type="invoice", object_id=inv.id, details={"fields": changed}
    )
    return True


def approve(db: Session, inv: Invoice, version: int, actor: Actor) -> None:
    _check_version(inv, version)
    if inv.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich freigeben.")
    if approval_blocked(db, inv, actor.user_id):
        raise bad_request(FOUR_EYES_MESSAGE, code="four_eyes")
    inv.status, inv.approved_at, inv.approved_by, inv.updated_by = "approved", utcnow(), actor.user_id, actor.user_id
    db.flush()
    audit.record(db, "invoice.approved", actor, object_type="invoice", object_id=inv.id)


def revoke(db: Session, inv: Invoice, version: int, actor: Actor) -> None:
    """Freigabe zurücknehmen (bis zur Festschreibung in 0.3.3 möglich)."""
    _check_version(inv, version)
    if inv.status != "approved":
        raise bad_request("Die Rechnung ist nicht freigegeben.")
    inv.status, inv.approved_at, inv.approved_by, inv.updated_by = "draft", None, None, actor.user_id
    db.flush()
    audit.record(db, "invoice.approval_revoked", actor, object_type="invoice", object_id=inv.id)


def discard(db: Session, inv: Invoice, body: DiscardIn, actor: Actor) -> None:
    """Entwurf oder freigegebene Rechnung verwerfen. Mit ``rebill`` wird der Zeitraum wieder fällig."""
    _check_version(inv, body.version)
    reason = body.reason.strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    if inv.status == "discarded":
        raise bad_request("Die Rechnung ist bereits verworfen.")
    if body.rebill:
        a = (
            db.execute(
                select(MemberContribution)
                .where(MemberContribution.id == inv.member_contribution_id)
                .with_for_update(of=MemberContribution)
            )
            .unique()
            .scalar_one()
        )
        later = db.execute(
            select(
                exists().where(
                    Invoice.member_contribution_id == a.id,
                    Invoice.period_start > inv.period_start,
                    Invoice.status != "discarded",
                )
            )
        ).scalar()
        if later:
            raise bad_request(
                "Für spätere Zeiträume dieser Zuordnung bestehen bereits Rechnungen. Nur die jeweils letzte Rechnung "
                "lässt sich zur erneuten Abrechnung verwerfen.",
                {"rebill": "Nicht möglich"},
            )
        if a.valid_to is not None and inv.period_start > a.valid_to:
            raise bad_request("Die Zuordnung endet vor diesem Zeitraum.", {"rebill": "Nicht möglich"})
        a.next_invoice_date = inv.period_start
        a.updated_by = actor.user_id
    inv.status, inv.discarded_at, inv.discarded_by = "discarded", utcnow(), actor.user_id
    inv.discard_reason, inv.updated_by = reason, actor.user_id
    db.flush()
    audit.record(
        db,
        "invoice.discarded",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"rebill": body.rebill},
    )


# ------------------------------------------------------------------------- Einstellungen, Vier-Augen-Prinzip (B-11)

_SETTINGS_KEY = "billing"
FOUR_EYES_MESSAGE = (
    "Vier-Augen-Prinzip: Sie haben diesen Entwurf erzeugt oder neu berechnet oder die zugehörige Zuordnung zuletzt "
    "geändert. Die Freigabe muss eine andere Person erteilen."
)


class BillingSettings(BaseModel):
    #: Freigabe nur durch eine andere Person als die vorbereitende (B-11: einschaltbar, zunächst aus)
    four_eyes: bool = False
    #: Abrechnungsbeginn (B-15: Neubeginn ab Stichtag); früher beginnende Zeiträume bleiben bei WISO
    billing_start: date | None = None


class BillingSettingsIn(BillingSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_settings(db: Session) -> BillingSettings:
    row = db.get(Setting, _SETTINGS_KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return BillingSettings.model_validate({k: v for k, v in data.items() if k in BillingSettings.model_fields})


def settings_version(db: Session) -> int:
    row = db.get(Setting, _SETTINGS_KEY)
    return row.version if row else 0


def save_settings(db: Session, body: BillingSettingsIn, actor: Actor) -> None:
    row = db.get(Setting, _SETTINGS_KEY)
    if (row.version if row else 0) != body.version:
        raise conflict()
    old = get_settings(db)
    new = BillingSettings(four_eyes=body.four_eyes, billing_start=body.billing_start)
    if row is None:
        db.add(Setting(key=_SETTINGS_KEY, value=new.model_dump(mode="json"), updated_by=actor.user_id))
    else:
        row.value, row.updated_by = new.model_dump(mode="json"), actor.user_id
    db.flush()
    if old != new:
        audit.record(
            db,
            "billing.settings_changed",
            actor,
            details={
                "four_eyes": new.four_eyes,
                "billing_start": new.billing_start.isoformat() if new.billing_start else None,
            },
        )


def preparers(inv: Invoice) -> set[uuid.UUID]:
    """Wer an diesem Entwurf mitgewirkt hat: von Hand erzeugt, neu berechnet, Zuordnung zuletzt geändert (B-11).
    Ein unberührter automatischer Entwurf hat keine vorbereitende Person."""
    ids = {inv.created_by, inv.recalculated_by, inv.assignment.updated_by if inv.assignment else None}
    return {i for i in ids if i is not None}


def approval_blocked(db: Session, inv: Invoice, user_id: uuid.UUID | None, four_eyes: bool | None = None) -> bool:
    """Ob ``user_id`` diesen Entwurf wegen des Vier-Augen-Prinzips nicht freigeben darf."""
    if four_eyes is None:
        four_eyes = get_settings(db).four_eyes
    return four_eyes and user_id is not None and user_id in preparers(inv)
