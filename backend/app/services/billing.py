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
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today, utcnow
from app.domain import contributions as dom
from app.domain import pain008, placeholders, sepa
from app.models import (
    Contact,
    DirectDebitItem,
    Invoice,
    InvoiceCancellation,
    MemberBankAccount,
    MemberContribution,
    PaymentTerm,
    Setting,
    TextTemplate,
)
from app.models.invoices import INACTIVE_STATUSES
from app.services import audit, delivery, einvoice, finance, mandates, notifications, revenues
from app.services.audit import Actor
from app.services.contributions import (
    TEMPLATE_TEXT_FIELDS,
    fiscal_year_start,
    rates_of,
    schedule_of,
)
from app.services.documents import allocate_number, format_date, format_euro, get_document_numbers
from app.services.letterhead import layout_snapshot
from app.services.organization import Organization, get_organization

STATUS_LABELS = {
    "draft": "Entwurf",
    "approved": "freigegeben",
    "finalized": "festgeschrieben",
    "cancelled": "storniert",
    "discarded": "verworfen",
}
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
                    Invoice.status.not_in(INACTIVE_STATUSES),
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
        notifications.notify_approval(
            db,
            creator=actor.user_id,
            text=f"{result.created} neue Rechnungsentwürfe warten auf Ihre Freigabe.",
            dedup_key=f"approval.billing:{utcnow().isoformat()}",
            link="/abrechnung",
        )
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
    if inv.is_revenue or a is None or a.contribution_type is None:
        raise bad_request("Rechnungen über Erlöse werden bearbeitet, nicht neu berechnet.")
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


def _reset_for_rebill(db: Session, inv: Invoice, actor: Actor) -> None:
    """„Nächste Rechnung“ der Zuordnung auf den Zeitraum der Rechnung zurücksetzen, damit er neu abgerechnet wird.
    Nur für die jeweils letzte Rechnung einer Zuordnung, sonst entstünden Doppelabrechnungen."""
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
                Invoice.status.not_in(INACTIVE_STATUSES),
            )
        )
    ).scalar()
    if later:
        raise bad_request(
            "Für spätere Zeiträume dieser Zuordnung bestehen bereits Rechnungen. Nur die jeweils letzte Rechnung "
            "lässt sich zur erneuten Abrechnung zurücknehmen.",
            {"rebill": "Nicht möglich"},
        )
    if a.valid_to is not None and inv.period_start > a.valid_to:
        raise bad_request("Die Zuordnung endet vor diesem Zeitraum.", {"rebill": "Nicht möglich"})
    a.next_invoice_date = inv.period_start
    a.updated_by = actor.user_id


def discard(db: Session, inv: Invoice, body: DiscardIn, actor: Actor) -> None:
    """Entwurf oder freigegebene Rechnung verwerfen. Mit ``rebill`` wird der Zeitraum wieder fällig."""
    _check_version(inv, body.version)
    reason = body.reason.strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    if inv.status == "discarded":
        raise bad_request("Die Rechnung ist bereits verworfen.")
    if inv.status not in ("draft", "approved"):
        raise bad_request("Festgeschriebene Rechnungen lassen sich nicht verwerfen, nur stornieren.")
    if body.rebill:
        if inv.is_revenue:
            raise bad_request("Rechnungen über Erlöse haben keinen Abrechnungszeitraum.", {"rebill": "Nicht möglich"})
        _reset_for_rebill(db, inv, actor)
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


# ------------------------------------------------------------------------------------------ Festschreibung (0.3.3)

#: Ersatztexte, falls weder Zuordnung noch Pool einen Textbaustein haben und kein Standard besteht
FALLBACK_TEXTS = {
    "title": "Mitgliedsbeitrag",
    "line_label": "{tarif} für den Zeitraum {zeitraum_von} bis {zeitraum_bis}",
    "intro": "",
    "closing": "{vereinsname}",
    "payment_note": "",
}


def _person_name(c: Contact) -> str:
    return " ".join(p for p in (c.first_name, c.last_name) if p) if c.kind == "person" else c.last_name


def _address(c: Contact) -> dict[str, Any]:
    return {
        "kind": c.kind,
        "salutation": c.salutation,
        "title": c.title,
        "first_name": c.first_name,
        "last_name": c.last_name,
        "name_addition": c.name_addition,
        "street": c.street,
        "postal_code": c.postal_code,
        "city": c.city,
        "district": c.district,
        "country": c.country,
        "email": c.email,
        "number": c.number,
    }


def _template(db: Session, inv: Invoice) -> tuple[str | None, dict[str, str]]:
    if inv.is_revenue:
        return None, revenues.texts_for_snapshot(inv)
    tpl = db.get(TextTemplate, inv.text_template_id) if inv.text_template_id else None
    if tpl is None:
        tpl = db.execute(select(TextTemplate).where(TextTemplate.is_default.is_(True))).scalar_one_or_none()
    if tpl is None:
        return None, dict(FALLBACK_TEXTS)
    return tpl.name, {f: getattr(tpl, f) for f in TEMPLATE_TEXT_FIELDS}


TEMPLATE_FIELD_LABELS = {
    "title": "Titel",
    "line_label": "Positionsbezeichnung",
    "intro": "Einleitung",
    "closing": "Schluss",
    "payment_note": "Zahlungshinweis",
}


class FinalizeProblem(Exception):
    """Festschreiben nicht möglich; die Meldung richtet sich an die Bearbeitung."""


def finalize_requirements(db: Session) -> list[str]:
    """Voraussetzungen, die für alle Festschreibungen gelten (ohne Bezug auf eine einzelne Rechnung)."""
    org = get_organization(db)
    problems = []
    if not org.street or not org.postal_code or not org.city:
        problems.append("Die Anschrift des Vereins fehlt (sys → Organisation).")
    return problems


def _check_finalizable(db: Session, inv: Invoice, texts: dict[str, str]) -> PaymentTerm:
    if inv.status != "approved":
        raise FinalizeProblem("Nur freigegebene Rechnungen lassen sich festschreiben.")
    if problems := finalize_requirements(db):
        raise FinalizeProblem(" ".join(problems))
    term = db.get(PaymentTerm, inv.payment_term_id) if inv.payment_term_id else None
    if term is None:
        raise FinalizeProblem(
            "Für die Rechnung ist keine Zahlungsart hinterlegt. Bitte die Freigabe zurücknehmen, die Zahlungsart in "
            "der Zuordnung festlegen und den Entwurf neu berechnen."
        )
    if term.method == "transfer" and not get_organization(db).iban:
        raise FinalizeProblem("Für Überweisungen fehlt die Bankverbindung des Vereins (sys → Organisation, IBAN).")
    if term.method == "direct_debit":
        org = get_organization(db)
        if not org.iban or not org.creditor_id:
            raise FinalizeProblem(
                "Für Lastschriften fehlen die Bankverbindung oder die Gläubiger-Identifikationsnummer des Vereins "
                "(sys → Organisation)."
            )
        assert inv.recipient_contact_id is not None  # nur bereinigte Rechnungen sind ohne Empfänger
        _mandate, problem = mandates.usable_mandate(db, inv.recipient_contact_id, berlin_today())
        if problem:
            raise FinalizeProblem(
                f"Zahlungsart Lastschrift: {problem} Bitte in der Mitgliedsmaske ein gültiges Mandat erfassen."
            )
    # Fehler und Platzhalter ohne Wert (Warnung) blockieren gleichermaßen: Gedruckt würde sonst „{…}“
    for field_name, text in texts.items():
        if text_problems := placeholders.check(text):
            raise FinalizeProblem(
                f"Der Textbaustein ist nicht verwendbar ({TEMPLATE_FIELD_LABELS[field_name]}: "
                f"{text_problems[0].message})."
            )
    recipient = db.get(Contact, inv.recipient_contact_id)
    if recipient is None or recipient.archived_at is not None:
        raise FinalizeProblem("Der Rechnungsempfänger ist archiviert.")
    if inv.is_revenue and (problems := revenues.finalize_problems(db, inv, get_organization(db))):
        raise FinalizeProblem(" ".join(problems))
    return term


def finalize(db: Session, inv: Invoice, version: int, actor: Actor) -> None:
    """Freigegebene Rechnung festschreiben (V-B-06): Nummer aus dem Nummernkreis, Rechnungsdatum heute,
    Momentaufnahme von Empfänger, Verein und Texten, Verwendungszweck (B-14). Danach unveränderlich.

    Fälligkeit: das geplante Fälligkeitsdatum, frühestens aber Rechnungsdatum plus Zahlungsziel – eine verspätet
    festgeschriebene Rechnung erhält damit immer die volle Zahlungsfrist."""
    _check_version(inv, version)
    tpl_name, texts = _template(db, inv)
    try:
        term = _check_finalizable(db, inv, texts)
    except FinalizeProblem as exc:
        raise bad_request(str(exc), code="not_finalizable") from exc
    today = berlin_today()
    member = db.get(Contact, inv.contact_id)
    recipient = db.get(Contact, inv.recipient_contact_id)
    assert member is not None and recipient is not None
    org = get_organization(db)
    doc = get_document_numbers(db)[0].of(inv.document_type)
    number = allocate_number(db, inv.document_type, today)
    due = today + timedelta(days=term.due_days)
    if inv.due_date is not None and inv.due_date > due:
        due = inv.due_date
    reference = f"{number}, {member.number}" if member.number else number
    debit: dict[str, Any] = {}
    if term.method == "direct_debit":
        # Vorabinformation (F-3): Einzug frühestens nach der Frist, am Fälligkeitstag (F-4), an einem Geschäftstag
        due = pain008.next_business_day(max(due, today + timedelta(days=get_settings(db).prenotification_days)))
        assert inv.recipient_contact_id is not None  # nur bereinigte Rechnungen sind ohne Empfänger
        mandate, _problem = mandates.usable_mandate(db, inv.recipient_contact_id, due)
        if mandate is None:
            raise bad_request(f"Zahlungsart Lastschrift: {_problem}", code="not_finalizable")
        account = db.get(MemberBankAccount, mandate.bank_account_id)
        debit = {
            "mandate_reference": mandate.reference,
            "creditor_id": sepa.normalize(org.creditor_id or ""),
            "debit_iban_masked": account.iban_masked if account else "",
        }
    values = {
        "mitgliedsnummer": member.number or "",
        "anrede": recipient.salutation or "",
        "name": _person_name(recipient),
        "zeitraum_von": format_date(inv.period_start),
        "zeitraum_bis": format_date(inv.period_end),
        "tarif": inv.contribution_type.name if inv.contribution_type else "",
        "betrag": format_euro(inv.total),
        "rechnungsnummer": number,
        "faelligkeit": format_date(due),
        "vereinsname": org.name,
        "vereins_iban": sepa.format_iban(org.iban) if org.iban else "",
        "mandatsreferenz": debit.get("mandate_reference", ""),
        "glaeubiger_id": debit.get("creditor_id", ""),
        "einzugsdatum": format_date(due) if debit else "",
    }
    inv.number, inv.issue_date, inv.due_date = number, today, due
    inv.finalized_at, inv.finalized_by = utcnow(), actor.user_id
    inv.payment_reference = reference[:140]
    inv.recipient_snapshot = {
        **_address(recipient),
        "member": {"number": member.number, "name": _person_name(member)} if member.id != recipient.id else None,
    }
    inv.issuer_snapshot = {**issuer_snapshot(org), "layout": layout_snapshot(db)}
    inv.text_snapshot = {
        "document_title": doc.title,
        "template": tpl_name,
        "payment_method": term.method,
        "payment_term": term.name,
        "due_days": term.due_days,
        **debit,
        **{f: placeholders.render(texts[f], values) for f in TEMPLATE_TEXT_FIELDS},
    }
    inv.status, inv.updated_by = "finalized", actor.user_id
    db.flush()
    details: dict[str, Any] = {"number": number}
    if inv.is_revenue and inv.einvoice_format:
        # E-Rechnung (0.3.8): nur mit angenommener Prüfung; sonst Abbruch, die Transaktion wird zurückgerollt
        e_doc = einvoice.create(db, inv, actor)
        details |= {"einvoice": e_doc.format, "sha256": e_doc.sha256}
    audit.record(db, "invoice.finalized", actor, object_type="invoice", object_id=inv.id, details=details)


def issuer_snapshot(org: Organization) -> dict[str, Any]:
    return {
        "name": org.name,
        "street": org.street,
        "postal_code": org.postal_code,
        "city": org.city,
        "country": org.country,
        "email": org.email,
        "phone": org.phone,
        "website": org.website,
        "bank_account_holder": org.bank_account_holder or org.name,
        "iban": org.iban,
        "bic": org.bic,
        "bank_name": org.bank_name,
        # Steuerliche Angaben (0.3.5): auf Rechnungen über Erlöse Pflicht (§ 14 Abs. 4 Nr. 2 UStG)
        "tax_number": org.tax_number,
        "vat_id": org.vat_id,
        # Kennung und Ansprechpartner für die E-Rechnung (0.3.8)
        "register_court": org.register_court,
        "register_number": org.register_number,
        "contact_name": org.representatives[0].name if org.representatives else None,
    }


class CancelIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)
    #: Beitragsrechnung: Zeitraum erneut abrechnen (nur bei der jeweils letzten Rechnung einer Zuordnung);
    #: Rechnung über Erlöse: neuen Entwurf mit denselben Positionen zur Korrektur anlegen
    rebill: bool = False


def cancel(db: Session, inv: Invoice, body: CancelIn, actor: Actor) -> InvoiceCancellation:
    """Festgeschriebene Rechnung stornieren (S-1): Storno mit eigener Nummer und Verweis auf das Original.
    Das Original bleibt unverändert erhalten und wechselt nur in den Zustand „storniert“."""
    _check_version(inv, body.version)
    reason = " ".join(body.reason.split())
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    if inv.status == "cancelled":
        raise bad_request("Die Rechnung ist bereits storniert.")
    if inv.status != "finalized":
        raise bad_request("Nur festgeschriebene Rechnungen lassen sich stornieren; Entwürfe werden verworfen.")
    # K-5 (0.4.0): erst Zahlungszuordnungen lösen bzw. Ausgleiche zurücknehmen
    if finance.has_payments(db, inv.id):
        raise bad_request(
            "Der Rechnung sind Zahlungen oder Ausgleiche zugeordnet. Bitte diese unter Finanzen → Offene Posten "
            "zuerst lösen bzw. zurücknehmen."
        )
    if db.scalar(
        select(DirectDebitItem.id).where(DirectDebitItem.invoice_id == inv.id, DirectDebitItem.status == "pending")
    ):
        raise bad_request(
            "Die Rechnung steckt in einem Lastschriftstapel. Bitte die Position zuerst entfernen bzw. den Stapel "
            "verwerfen oder die Lastschrift als Rücklastschrift erfassen."
        )
    if body.rebill and not inv.is_revenue:
        _reset_for_rebill(db, inv, actor)
    today = berlin_today()
    c = InvoiceCancellation(
        invoice_id=inv.id,
        number=allocate_number(db, "cancellation", today),
        issue_date=today,
        reason=reason,
        total=inv.total,
        rebill=body.rebill,
        created_by=actor.user_id,
        # Absender, Überschrift, Briefpapier und Satzspiegel zum Zeitpunkt des Stornos (S-4)
        layout_snapshot={
            "title": get_document_numbers(db)[0].of("cancellation").title,
            "issuer": issuer_snapshot(get_organization(db)),
            "layout": layout_snapshot(db),
        },
    )
    db.add(c)
    inv.status, inv.updated_by = "cancelled", actor.user_id
    db.flush()
    # E-Rechnung (0.3.8): zum Storno eine geprüfte Gutschrift; ohne angenommene Prüfung kein Storno
    credit_note = einvoice.create(db, inv, actor, c) if einvoice.archived(db, inv.id, "invoice") else None
    # Noch nicht hinausgegangener Versand (in Vorbereitung oder auf der Druckliste) entfällt (B-13, 0.3.4)
    withdrawn = delivery.withdraw_open(db, inv, actor, "Rechnung storniert")
    # Rechnung über Erlöse: „erneut abrechnen“ legt einen Entwurf mit denselben Positionen zur Korrektur an
    copy = revenues.copy_as_draft(db, inv, actor) if body.rebill and inv.is_revenue else None
    audit.record(
        db,
        "invoice.cancelled",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={
            "number": inv.number,
            "cancellation": c.number,
            "rebill": body.rebill,
            "withdrawn": withdrawn,
            "copy": str(copy.id) if copy else None,
            "einvoice": credit_note.format if credit_note else None,
        },
    )
    return c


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
    #: Format der E-Rechnung für Kontakte mit „Vorgabe des Vereins“ (OE-22, 0.3.9); None = keine E-Rechnung
    einvoice_default_format: Literal["zugferd", "xrechnung"] | None = "zugferd"
    #: Lastschriftstapel nur durch eine andere Person freigeben als die vorbereitende (F-5: einschaltbar, zunächst aus)
    debit_four_eyes: bool = False
    #: Frist der Vorabinformation in Tagen (F-3: 5 Tage; ohne Vereinbarung im Mandat bzw. in der Satzung 14)
    prenotification_days: int = Field(default=5, ge=1, le=30)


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
    new = BillingSettings(
        four_eyes=body.four_eyes,
        billing_start=body.billing_start,
        einvoice_default_format=body.einvoice_default_format,
        debit_four_eyes=body.debit_four_eyes,
        prenotification_days=body.prenotification_days,
    )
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
                "einvoice_default_format": new.einvoice_default_format,
                "debit_four_eyes": new.debit_four_eyes,
                "prenotification_days": new.prenotification_days,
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
