"""Beiträge und Spenden (Phase 0.3.0): Pool, Betragsversionen, Zahlungsarten, Textbausteine, Zuordnungen.

Regeln (docs/KONZEPT_PHASE_0.3.md, Festlegung des Vereins vom 21.12.2026):

* Beträge eines Pooleintrags ändern sich nur **ab einem Datum** (neue Version). Neue Versionen beginnen frühestens
  heute und nach der letzten vorhandenen Version; nur künftige Versionen lassen sich löschen (AT-02). Die erste
  Version eines neuen Eintrags darf in der Vergangenheit beginnen, damit bestehende Tarife abgebildet werden können.
* Eine Zuordnung verbindet einen Kontakt mit einem Pooleintrag: zuzüglicher Betrag, Intervall, Datum der nächsten
  Rechnung, abweichender Zahler, Zahlungsart, Textbaustein. Derselbe Pooleintrag darf sich bei einem Kontakt
  zeitlich nicht überschneiden (zusätzlich durch einen Exclusion-Constraint gesichert). Einträge derselben
  Ausschlussgruppe (z. B. Normaltarif und ermäßigt) überschneiden sich nur mit Begründung (V-B-02).
* „Ändern ab“ beendet die Zuordnung am Vortag und legt eine neue an; der frühere Stand bleibt erhalten.
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.domain import contributions as dom
from app.domain import placeholders
from app.models import (
    Contact,
    ContributionRate,
    ContributionType,
    Invoice,
    MemberContribution,
    PaymentTerm,
    TextTemplate,
)
from app.models.contributions import BASES, CONTRIBUTION_KINDS, INTERVALS, PAYMENT_METHODS, PRORATIONS
from app.models.invoices import INACTIVE_STATUSES
from app.services import audit, organization
from app.services.audit import Actor

KIND_LABELS = {"contribution": "Beitrag", "donation": "Spende"}
METHOD_LABELS = {"transfer": "Überweisung", "cash": "Barzahlung", "direct_debit": "SEPA-Lastschrift"}


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip()
    return v or None


def _amount_error(value: Decimal) -> str | None:
    if not dom.valid_amount(value):
        return "Betrag zwischen 0,00 und 999.999,99 € mit höchstens zwei Nachkommastellen"
    return None


# ------------------------------------------------------------------------------------ Zahlungsarten


class PaymentTermIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    method: str = "transfer"
    due_days: int = Field(default=30, ge=0, le=365)
    is_default: bool = False
    active: bool = True


def _check_name_free(db: Session, model: type, name: str, own_id: uuid.UUID | None) -> None:
    stmt = select(model.id).where(func.lower(model.name) == name.lower())  # type: ignore[attr-defined]
    if own_id is not None:
        stmt = stmt.where(model.id != own_id)  # type: ignore[attr-defined]
    if db.execute(stmt).first():
        raise bad_request("Der Name ist bereits vergeben.", {"name": "Bereits vergeben"})


def _unset_default(db: Session, model: type, own_id: uuid.UUID) -> None:
    """Bisherigen Standard zurücksetzen, bevor der neue gespeichert wird (eindeutiger Teilindex)."""
    with db.no_autoflush:
        _run_unset(db, model, own_id)


def _run_unset(db: Session, model: type, own_id: uuid.UUID) -> None:
    db.execute(
        update(model)
        .where(model.is_default.is_(True), model.id != own_id)  # type: ignore[attr-defined]
        .values(is_default=False, version=model.version + 1)  # type: ignore[attr-defined]
        .execution_options(synchronize_session="fetch")
    )


def save_payment_term(
    db: Session, term: PaymentTerm | None, version: int | None, body: PaymentTermIn, actor: Actor
) -> PaymentTerm:
    name = body.name.strip()
    if body.method not in PAYMENT_METHODS:
        raise bad_request("Unbekannte Zahlungsweise", {"method": "Unzulässiger Wert"})
    if body.is_default and not body.active:
        raise bad_request("Die Standard-Zahlungsart muss aktiv sein.", {"active": "Standard muss aktiv sein"})
    _check_name_free(db, PaymentTerm, name, term.id if term else None)
    created = term is None
    if term is None:
        term = PaymentTerm(id=uuid7(), name=name)
        db.add(term)
    elif term.version != version:
        raise conflict()
    term.name, term.method, term.due_days = name, body.method, body.due_days
    term.is_default, term.active = body.is_default, body.active
    if body.is_default:  # vor dem Speichern, damit der eindeutige Standard-Index nicht verletzt wird
        _unset_default(db, PaymentTerm, term.id)
    db.flush()
    audit.record(
        db,
        "payment_term.created" if created else "payment_term.updated",
        actor,
        object_type="payment_term",
        object_id=term.id,
    )
    return term


def delete_payment_term(db: Session, term: PaymentTerm, actor: Actor) -> None:
    used = (
        db.execute(
            select(func.count()).select_from(MemberContribution).where(MemberContribution.payment_term_id == term.id)
        ).scalar_one()
        + db.execute(
            select(func.count())
            .select_from(ContributionType)
            .where(ContributionType.default_payment_term_id == term.id)
        ).scalar_one()
    )
    if used:
        raise bad_request("Die Zahlungsart wird verwendet und kann nur deaktiviert werden.")
    audit.record(db, "payment_term.deleted", actor, object_type="payment_term", object_id=term.id)
    db.delete(term)


# ------------------------------------------------------------------------------------ Textbausteine

TEMPLATE_TEXT_FIELDS = ("title", "line_label", "intro", "closing", "payment_note")


class TextTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    line_label: str = Field(min_length=1, max_length=300)
    intro: str = Field(default="", max_length=5000)
    closing: str = Field(default="", max_length=5000)
    payment_note: str = Field(default="", max_length=5000)
    is_default: bool = False
    active: bool = True


def template_problems(body: TextTemplateIn | TextTemplate) -> dict[str, list[placeholders.Problem]]:
    result: dict[str, list[placeholders.Problem]] = {}
    for f in TEMPLATE_TEXT_FIELDS:
        problems = placeholders.check(getattr(body, f))
        if problems:
            result[f] = problems
    return result


def render_template(t: TextTemplateIn | TextTemplate, values: dict[str, str]) -> dict[str, str]:
    return {f: placeholders.render(getattr(t, f), values) for f in TEMPLATE_TEXT_FIELDS}


def save_text_template(
    db: Session, tpl: TextTemplate | None, version: int | None, body: TextTemplateIn, actor: Actor
) -> TextTemplate:
    errors = {
        f: "; ".join(p.message for p in probs if p.severity == "error")
        for f, probs in template_problems(body).items()
        if any(p.severity == "error" for p in probs)
    }
    if errors:
        raise bad_request("Der Textbaustein enthält unzulässige Platzhalter.", errors)
    if body.is_default and not body.active:
        raise bad_request("Der Standard-Textbaustein muss aktiv sein.", {"active": "Standard muss aktiv sein"})
    name = body.name.strip()
    _check_name_free(db, TextTemplate, name, tpl.id if tpl else None)
    created = tpl is None
    if tpl is None:
        tpl = TextTemplate(id=uuid7(), name=name)
        db.add(tpl)
    elif tpl.version != version:
        raise conflict()
    tpl.name = name
    for f in TEMPLATE_TEXT_FIELDS:
        setattr(tpl, f, getattr(body, f).strip() if f in ("title", "line_label") else getattr(body, f))
    tpl.is_default, tpl.active, tpl.updated_by = body.is_default, body.active, actor.user_id
    if body.is_default:  # vor dem Speichern, damit der eindeutige Standard-Index nicht verletzt wird
        _unset_default(db, TextTemplate, tpl.id)
    db.flush()
    audit.record(
        db,
        "text_template.created" if created else "text_template.updated",
        actor,
        object_type="text_template",
        object_id=tpl.id,
    )
    return tpl


def delete_text_template(db: Session, tpl: TextTemplate, actor: Actor) -> None:
    used = (
        db.execute(
            select(func.count()).select_from(MemberContribution).where(MemberContribution.text_template_id == tpl.id)
        ).scalar_one()
        + db.execute(
            select(func.count())
            .select_from(ContributionType)
            .where(ContributionType.default_text_template_id == tpl.id)
        ).scalar_one()
    )
    if used:
        raise bad_request("Der Textbaustein wird verwendet und kann nur deaktiviert werden.")
    audit.record(db, "text_template.deleted", actor, object_type="text_template", object_id=tpl.id)
    db.delete(tpl)


# ------------------------------------------------------------------------------------ Pool


class ContributionTypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    kind: str = "contribution"
    description: str | None = Field(default=None, max_length=2000)
    default_interval: str = dom.Interval.YEARLY.value
    exclusive_group: str | None = Field(default=None, max_length=50)
    default_payment_term_id: uuid.UUID | None = None
    default_text_template_id: uuid.UUID | None = None
    active: bool = True
    billing_basis: str = dom.Basis.INDIVIDUAL.value
    proration: str = dom.Proration.NONE.value
    free_last_months: int | None = Field(default=None, ge=1, le=11)
    prorate_additional: bool = True
    #: Im Mitgliederportal wählbar (W-3) bzw. mit Nachweis-Upload (W-4), ab 0.6.1
    portal_offered: bool = False
    portal_proof: bool = False


class ContributionTypeCreate(ContributionTypeIn):
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    valid_from: date


class RateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    valid_from: date
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=500)


def _check_reference(
    db: Session, model: type, ref_id: uuid.UUID | None, field: str, *, allow_inactive: bool = False
) -> None:
    if ref_id is None:
        return
    obj = db.get(model, ref_id)
    if obj is None or (not allow_inactive and not obj.active):
        raise bad_request("Bitte prüfen Sie die Auswahl.", {field: "Nicht vorhanden oder deaktiviert"})


def _apply_type(db: Session, t: ContributionType, body: ContributionTypeIn, actor: Actor) -> None:
    errors: dict[str, str] = {}
    if body.kind not in CONTRIBUTION_KINDS:
        errors["kind"] = "Unzulässiger Wert"
    if body.default_interval not in INTERVALS:
        errors["default_interval"] = "Unzulässiger Wert"
    if body.billing_basis not in BASES:
        errors["billing_basis"] = "Unzulässiger Wert"
    if body.proration not in PRORATIONS:
        errors["proration"] = "Unzulässiger Wert"
    elif body.billing_basis != dom.Basis.FISCAL_YEAR:
        if body.proration != dom.Proration.NONE:
            errors["proration"] = "Anteilige Berechnung gibt es nur bei Abrechnung nach Geschäftsjahr"
        if body.free_last_months is not None:
            errors["free_last_months"] = "Nur bei Abrechnung nach Geschäftsjahr"
    if body.portal_proof and not body.portal_offered:
        errors["portal_proof"] = "Nur bei Beiträgen, die im Portal angeboten werden"
    if body.portal_offered and body.kind != "contribution":
        errors["portal_offered"] = "Im Portal sind nur Beiträge wählbar, keine Spenden"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Felder.", errors)
    name = body.name.strip()
    _check_name_free(db, ContributionType, name, t.id)
    _check_reference(db, PaymentTerm, body.default_payment_term_id, "default_payment_term_id")
    _check_reference(db, TextTemplate, body.default_text_template_id, "default_text_template_id")
    t.name, t.kind, t.description = name, body.kind, _clean(body.description)
    t.default_interval, t.exclusive_group = body.default_interval, _clean(body.exclusive_group)
    t.default_payment_term_id, t.default_text_template_id = body.default_payment_term_id, body.default_text_template_id
    t.active, t.updated_by = body.active, actor.user_id
    t.billing_basis, t.proration = body.billing_basis, body.proration
    t.free_last_months, t.prorate_additional = body.free_last_months, body.prorate_additional
    t.portal_offered, t.portal_proof = body.portal_offered, body.portal_proof


def create_type(db: Session, body: ContributionTypeCreate, actor: Actor) -> ContributionType:
    if err := _amount_error(body.amount):
        raise bad_request("Bitte prüfen Sie den Betrag.", {"amount": err})
    t = ContributionType()
    _apply_type(db, t, body, actor)
    t.rates.append(ContributionRate(valid_from=body.valid_from, amount=body.amount, created_by=actor.user_id))
    db.add(t)
    db.flush()
    audit.record(db, "contribution_type.created", actor, object_type="contribution_type", object_id=t.id)
    return t


def update_type(db: Session, t: ContributionType, version: int, body: ContributionTypeIn, actor: Actor) -> None:
    if t.version != version:
        raise conflict()
    _apply_type(db, t, body, actor)
    db.flush()
    audit.record(db, "contribution_type.updated", actor, object_type="contribution_type", object_id=t.id)


def add_rate(db: Session, t: ContributionType, body: RateIn, actor: Actor) -> ContributionRate:
    errors: dict[str, str] = {}
    if err := _amount_error(body.amount):
        errors["amount"] = err
    today = berlin_today()
    latest = max((r.valid_from for r in t.rates), default=None)
    if body.valid_from < today:
        errors["valid_from"] = "Beträge lassen sich nicht rückwirkend ändern (frühestens ab heute)"
    elif latest is not None and body.valid_from <= latest:
        errors["valid_from"] = f"Muss nach dem Beginn der letzten Version ({latest:%d.%m.%Y}) liegen"
    if errors:
        raise bad_request("Bitte prüfen Sie die neue Betragsversion.", errors)
    rate = ContributionRate(
        valid_from=body.valid_from, amount=body.amount, note=_clean(body.note), created_by=actor.user_id
    )
    t.rates.append(rate)
    db.flush()
    audit.record(
        db,
        "contribution_rate.created",
        actor,
        object_type="contribution_type",
        object_id=t.id,
        details={"valid_from": body.valid_from.isoformat()},
    )
    return rate


def delete_rate(db: Session, t: ContributionType, rate_id: uuid.UUID, actor: Actor) -> None:
    rate = next((r for r in t.rates if r.id == rate_id), None)
    if rate is None:
        raise not_found()
    if rate.valid_from <= berlin_today():
        raise bad_request("Bereits gültige Beträge bleiben erhalten; löschen lassen sich nur künftige Versionen.")
    if len(t.rates) == 1:
        raise bad_request("Die einzige Betragsversion kann nicht gelöscht werden.")
    t.rates.remove(rate)
    db.flush()
    audit.record(
        db,
        "contribution_rate.deleted",
        actor,
        object_type="contribution_type",
        object_id=t.id,
        details={"valid_from": rate.valid_from.isoformat()},
    )


def delete_type(db: Session, t: ContributionType, actor: Actor) -> None:
    used = db.execute(
        select(func.count()).select_from(MemberContribution).where(MemberContribution.contribution_type_id == t.id)
    ).scalar_one()
    if used:
        raise bad_request("Der Eintrag ist Mitgliedern zugeordnet und kann nur deaktiviert werden.")
    audit.record(db, "contribution_type.deleted", actor, object_type="contribution_type", object_id=t.id)
    db.delete(t)


def rates_of(t: ContributionType) -> list[dom.Rate]:
    return [dom.Rate(r.valid_from, r.amount) for r in t.rates]


def fiscal_year_start(db: Session) -> int:
    """Beginnmonat des Geschäftsjahres aus den Organisationsdaten (sys → Organisation)."""
    return organization.get_organization(db).fiscal_year_start_month


def schedule_of(t: ContributionType, fiscal_year_start_month: int) -> dom.Schedule:
    """Abrechnungsgrundlage des Pooleintrags (B-4)."""
    if t.billing_basis != dom.Basis.FISCAL_YEAR:
        return dom.INDIVIDUAL
    return dom.Schedule(
        fiscal_year_start_month=fiscal_year_start_month,
        proration=t.proration,
        free_last_months=t.free_last_months,
        prorate_additional=t.prorate_additional,
    )


def assignment_counts(db: Session, on: date) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(MemberContribution.contribution_type_id, func.count())
        .where(_active_on(on))
        .group_by(MemberContribution.contribution_type_id)
    ).all()
    return {r[0]: r[1] for r in rows}


# ------------------------------------------------------------------------------------ Zuordnungen


def _active_on(on: date) -> ColumnElement[bool]:
    return and_(
        MemberContribution.valid_from <= on,
        or_(MemberContribution.valid_to.is_(None), MemberContribution.valid_to >= on),
    )


class AssignmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contribution_type_id: uuid.UUID
    additional_amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    interval: str | None = None  # leer: Vorgabe des Pooleintrags
    valid_from: date
    valid_to: date | None = None
    next_invoice_date: date | None = None  # leer: Beginn der Zuordnung
    payer_contact_id: uuid.UUID | None = None
    payment_term_id: uuid.UUID | None = None  # leer: Vorgabe des Pooleintrags bzw. Standard
    text_template_id: uuid.UUID | None = None  # leer: Vorgabe des Pooleintrags bzw. Standard
    note: str | None = Field(default=None, max_length=500)
    overlap_reason: str | None = Field(default=None, max_length=500)


class AssignmentChange(AssignmentIn):
    """„Ändern ab“: ``valid_from`` ist das Datum, ab dem die neuen Angaben gelten."""

    version: int


def _default_id(db: Session, model: type) -> uuid.UUID | None:
    return db.execute(
        select(model.id).where(model.is_default.is_(True), model.active.is_(True))  # type: ignore[attr-defined]
    ).scalar_one_or_none()


def _range_overlaps(a_from: date, a_to: date | None, b_from: date, b_to: date | None) -> bool:
    return (b_to is None or a_from <= b_to) and (a_to is None or b_from <= a_to)


@dataclass
class _Resolved:
    ctype: ContributionType
    interval: str
    next_invoice_date: date | None
    payment_term_id: uuid.UUID | None
    text_template_id: uuid.UUID | None


def _resolve(
    db: Session,
    contact: Contact,
    body: AssignmentIn,
    *,
    own_ids: tuple[uuid.UUID, ...] = (),
    existing: MemberContribution | None = None,
) -> _Resolved:
    """Eingaben prüfen, Vorgaben einsetzen und Überschneidungen feststellen."""
    errors: dict[str, str] = {}
    ctype = db.get(ContributionType, body.contribution_type_id)
    unchanged_type = existing is not None and existing.contribution_type_id == body.contribution_type_id
    if ctype is None or (not ctype.active and not unchanged_type):
        raise bad_request(
            "Bitte wählen Sie einen aktiven Eintrag aus dem Pool.", {"contribution_type_id": "Pflichtfeld"}
        )
    interval = body.interval or ctype.default_interval
    if interval not in INTERVALS:
        errors["interval"] = "Unzulässiger Wert"
    if err := _amount_error(body.additional_amount):
        errors["additional_amount"] = err
    if body.valid_to is not None and body.valid_to < body.valid_from:
        errors["valid_to"] = "Ende liegt vor dem Beginn"
    nxt = body.next_invoice_date if body.next_invoice_date is not None else body.valid_from
    if nxt < body.valid_from:
        errors["next_invoice_date"] = "Liegt vor dem Beginn der Zuordnung"
    elif body.valid_to is not None and nxt > body.valid_to:
        errors["next_invoice_date"] = "Liegt nach dem Ende der Zuordnung"
    if body.payer_contact_id is not None:
        payer = db.get(Contact, body.payer_contact_id)
        if body.payer_contact_id == contact.id:
            errors["payer_contact_id"] = "Zahler ist das Mitglied selbst – bitte leer lassen"
        elif payer is None or (payer.archived_at is not None and existing is None):
            errors["payer_contact_id"] = "Kontakt nicht vorhanden oder archiviert"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Felder.", errors)
    for model, ref, field in (
        (PaymentTerm, body.payment_term_id, "payment_term_id"),
        (TextTemplate, body.text_template_id, "text_template_id"),
    ):
        keep = existing is not None and getattr(existing, field) == ref
        _check_reference(db, model, ref, field, allow_inactive=keep)

    others = [
        o
        for o in db.execute(select(MemberContribution).where(MemberContribution.contact_id == contact.id)).scalars()
        if o.id not in own_ids and _range_overlaps(body.valid_from, body.valid_to, o.valid_from, o.valid_to)
    ]
    same = [o for o in others if o.contribution_type_id == ctype.id]
    if same:
        o = same[0]
        until = f"{o.valid_to:%d.%m.%Y}" if o.valid_to else "offen"
        raise bad_request(
            f"„{ctype.name}“ ist diesem Kontakt im selben Zeitraum bereits zugeordnet "
            f"({o.valid_from:%d.%m.%Y} bis {until}). Bitte die bestehende Zuordnung ändern oder beenden.",
            {"valid_from": "Überschneidet sich mit einer bestehenden Zuordnung"},
        )
    if ctype.exclusive_group:
        group = [
            o
            for o in others
            if o.contribution_type.exclusive_group
            and o.contribution_type.exclusive_group.lower() == ctype.exclusive_group.lower()
        ]
        if group and not _clean(body.overlap_reason):
            names = ", ".join(sorted({o.contribution_type.name for o in group}))
            raise bad_request(
                f"Im selben Zeitraum besteht bereits „{names}“ aus der Gruppe „{ctype.exclusive_group}“. "
                "Bitte den Zeitraum anpassen oder die Überschneidung begründen.",
                {"overlap_reason": "Begründung für die Überschneidung erforderlich"},
                code="overlap_reason_required",
            )
    return _Resolved(
        ctype=ctype,
        interval=interval,
        next_invoice_date=nxt,
        payment_term_id=body.payment_term_id or ctype.default_payment_term_id or _default_id(db, PaymentTerm),
        text_template_id=body.text_template_id or ctype.default_text_template_id or _default_id(db, TextTemplate),
    )


def _apply_assignment(a: MemberContribution, body: AssignmentIn, r: _Resolved, actor: Actor) -> None:
    a.contribution_type_id = r.ctype.id
    a.additional_amount = body.additional_amount
    a.interval = r.interval
    a.valid_from, a.valid_to = body.valid_from, body.valid_to
    a.next_invoice_date = r.next_invoice_date
    a.anchor_day = r.next_invoice_date.day if r.next_invoice_date else body.valid_from.day
    a.payer_contact_id = body.payer_contact_id
    a.payment_term_id, a.text_template_id = r.payment_term_id, r.text_template_id
    a.note, a.overlap_reason = _clean(body.note), _clean(body.overlap_reason)
    a.updated_by = actor.user_id


def _lock_contact(db: Session, contact_id: uuid.UUID) -> Contact:
    contact = db.execute(select(Contact).where(Contact.id == contact_id).with_for_update()).scalar_one_or_none()
    if contact is None:
        raise not_found()
    return contact


def create_assignment(db: Session, contact: Contact, body: AssignmentIn, actor: Actor) -> MemberContribution:
    """Neue Zuordnung. ``contact`` muss mit Sperre geladen sein (gleichzeitige Zuordnungen, Gruppenprüfung)."""
    if contact.archived_at is not None:
        raise bad_request("Archivierten Kontakten können keine Beiträge zugeordnet werden.")
    r = _resolve(db, contact, body)
    a = MemberContribution(contact_id=contact.id, created_by=actor.user_id)
    _apply_assignment(a, body, r, actor)
    db.add(a)
    db.flush()
    audit.record(
        db,
        "member_contribution.created",
        actor,
        object_type="contact",
        object_id=contact.id,
        details={"assignment": str(a.id), "contribution_type": str(r.ctype.id)},
    )
    return a


def get_assignment(db: Session, assignment_id: uuid.UUID) -> MemberContribution:
    a = db.get(MemberContribution, assignment_id)
    if a is None:
        raise not_found()
    return a


def _billed(db: Session, assignment_id: uuid.UUID) -> tuple[bool, date | None]:
    """Ob Rechnungen zur Zuordnung bestehen und der früheste nicht verworfene oder stornierte abgerechnete Zeitraum."""
    any_invoice = db.execute(select(Invoice.id).where(Invoice.member_contribution_id == assignment_id).limit(1)).first()
    first = db.execute(
        select(func.min(Invoice.period_start)).where(
            Invoice.member_contribution_id == assignment_id, Invoice.status.not_in(INACTIVE_STATUSES)
        )
    ).scalar()
    return any_invoice is not None, first


def _check_end_after_billed(db: Session, assignment_id: uuid.UUID, end: date, field: str) -> None:
    """Das Ende darf nicht vor einem Zeitraum liegen, für den schon eine (nicht verworfene) Rechnung besteht."""
    last = db.execute(
        select(func.max(Invoice.period_start)).where(
            Invoice.member_contribution_id == assignment_id, Invoice.status.not_in(INACTIVE_STATUSES)
        )
    ).scalar()
    if last is not None and end < last:
        raise bad_request(
            f"Für den Zeitraum ab {last:%d.%m.%Y} besteht bereits eine Rechnung. Bitte die Rechnung zuerst verwerfen "
            "bzw. stornieren oder ein späteres Datum wählen.",
            {field: f"Frühestens {last:%d.%m.%Y}"},
        )


def covered_until(
    db: Session,
    a: MemberContribution,
    ctype: ContributionType,
    *,
    interval: str,
    anchor_day: int | None,
    valid_to: date | None,
    next_invoice_date: date | None,
) -> date | None:
    """Letzter Tag, den die Zuordnung abgerechnet hat oder bis ``valid_to`` noch abrechnen wird. Ein Zeitraum, der
    vor dem Ende beginnt, wird ganz abgerechnet (keine Erstattung, B-5). ``None``: nichts abgerechnet, nichts offen."""
    billed = db.execute(
        select(func.max(Invoice.period_end)).where(
            Invoice.member_contribution_id == a.id, Invoice.status.not_in(INACTIVE_STATUSES)
        )
    ).scalar()
    pending = dom.last_period_end(
        next_invoice_date, interval, anchor_day, valid_to, schedule_of(ctype, fiscal_year_start(db))
    )
    ends = [d for d in (billed, pending) if d is not None]
    return max(ends) if ends else None


def _first_billing_start(db: Session, a: MemberContribution) -> date | None:
    """Beginn des ersten Zeitraums, den die Zuordnung abgerechnet hat oder als nächsten abrechnet."""
    first = db.execute(
        select(func.min(Invoice.period_start)).where(
            Invoice.member_contribution_id == a.id, Invoice.status.not_in(INACTIVE_STATUSES)
        )
    ).scalar()
    starts = [d for d in (first, a.next_invoice_date) if d is not None]
    return min(starts) if starts else None


def _covered_label(end: date) -> str:
    return "ohne Ende" if end == date.max else f"bis {end:%d.%m.%Y}"


def _check_chain(db: Session, a: MemberContribution, body: AssignmentIn, r: "_Resolved") -> None:
    """Vorgänger und Nachfolger aus „Ändern ab“ dürfen keinen Zeitraum doppelt abrechnen."""
    if a.previous_id is not None and r.next_invoice_date is not None:
        prev = db.get(MemberContribution, a.previous_id)
        assert prev is not None
        end = covered_until(
            db,
            prev,
            prev.contribution_type,
            interval=prev.interval,
            anchor_day=prev.anchor_day,
            valid_to=prev.valid_to,
            next_invoice_date=prev.next_invoice_date,
        )
        if end is not None and r.next_invoice_date <= end:
            raise bad_request(
                f"Die vorherige Zuordnung rechnet {_covered_label(end)} ab. Die nächste Rechnung dieser Zuordnung "
                "muss danach liegen, sonst würde ein Zeitraum doppelt abgerechnet.",
                {"next_invoice_date": f"Frühestens {end + timedelta(days=1):%d.%m.%Y}"},
            )
    successor = db.execute(select(MemberContribution).where(MemberContribution.previous_id == a.id)).scalar()
    if successor is not None:
        start = _first_billing_start(db, successor)
        end = covered_until(
            db,
            a,
            r.ctype,
            interval=r.interval,
            anchor_day=r.next_invoice_date.day if r.next_invoice_date else body.valid_from.day,
            valid_to=body.valid_to,
            next_invoice_date=r.next_invoice_date,
        )
        if start is not None and end is not None and end >= start:
            raise bad_request(
                f"Diese Zuordnung würde {_covered_label(end)} abrechnen; die nachfolgende Zuordnung rechnet ab "
                f"{start:%d.%m.%Y} ab. Bitte „Nächste Rechnung“ oder das Ende anpassen, damit kein Zeitraum doppelt "
                "abgerechnet wird.",
                {"next_invoice_date": "Überschneidet sich mit der nachfolgenden Zuordnung"},
            )


def update_assignment(db: Session, a: MemberContribution, version: int, body: AssignmentIn, actor: Actor) -> list[str]:
    """Korrektur einer Zuordnung (Erfassungsfehler). Für Änderungen ab einem Datum: ``change_assignment``.

    Bestehen schon Rechnungen (0.3.1), bleiben Pooleintrag und Intervall fest und der Beginn darf nicht nach dem
    ersten abgerechneten Zeitraum liegen; solche Änderungen gehen über „Ändern ab“.
    """
    if a.version != version:
        raise conflict()
    _, first_billed = _billed(db, a.id)
    if first_billed is not None:
        errors: dict[str, str] = {}
        if body.contribution_type_id != a.contribution_type_id:
            errors["contribution_type_id"] = "Bereits abgerechnet – bitte „Ändern ab“ verwenden"
        if (body.interval or a.interval) != a.interval:
            errors["interval"] = "Bereits abgerechnet – bitte „Ändern ab“ verwenden"
        if body.valid_from > first_billed:
            errors["valid_from"] = f"Spätestens {first_billed:%d.%m.%Y} (erster abgerechneter Zeitraum)"
        if body.valid_to is not None and body.valid_to < first_billed:
            errors["valid_to"] = "Liegt vor bereits abgerechneten Zeiträumen"
        if errors:
            raise bad_request("Zu dieser Zuordnung bestehen bereits Rechnungen.", errors)
    contact = _lock_contact(db, a.contact_id)
    r = _resolve(db, contact, body, own_ids=(a.id,), existing=a)
    _check_chain(db, a, body, r)
    before = {c: getattr(a, c) for c in _TRACKED}
    _apply_assignment(a, body, r, actor)
    changed = [c for c in _TRACKED if getattr(a, c) != before[c]]
    if not changed:
        return []
    db.flush()
    audit.record(
        db,
        "member_contribution.updated",
        actor,
        object_type="contact",
        object_id=a.contact_id,
        details={"assignment": str(a.id), "fields": changed},
    )
    return changed


_TRACKED = (
    "contribution_type_id",
    "additional_amount",
    "interval",
    "valid_from",
    "valid_to",
    "next_invoice_date",
    "payer_contact_id",
    "payment_term_id",
    "text_template_id",
    "note",
    "overlap_reason",
)


def change_assignment(db: Session, a: MemberContribution, body: AssignmentChange, actor: Actor) -> MemberContribution:
    """Neue Angaben ab ``body.valid_from``: alte Zuordnung endet am Vortag, die neue beginnt am Datum."""
    if a.version != body.version:
        raise conflict()
    effective = body.valid_from
    if effective <= a.valid_from:
        raise bad_request(
            "Das Datum muss nach dem Beginn der bisherigen Zuordnung liegen. Für Erfassungsfehler „Korrigieren“ "
            "verwenden.",
            {"valid_from": f"Nach dem {a.valid_from:%d.%m.%Y}"},
        )
    if a.valid_to is not None and effective > a.valid_to:
        raise bad_request("Die Zuordnung ist zu diesem Datum bereits beendet.", {"valid_from": "Nach dem Ende"})
    _check_end_after_billed(db, a.id, effective - timedelta(days=1), "valid_from")
    contact = _lock_contact(db, a.contact_id)
    if contact.archived_at is not None:
        raise bad_request("Archivierte Kontakte können nicht geändert werden.")
    data = body.model_dump(exclude={"version"})
    if data["valid_to"] is None:
        data["valid_to"] = a.valid_to
    # Bis wann rechnet die bisherige Zuordnung nach dem Verkürzen ab? Ein noch nicht abgerechneter Zeitraum, der vor
    # dem Datum beginnt, wird ganz abgerechnet (B-5); die neue Zuordnung beginnt erst danach mit Rechnungen.
    covered = covered_until(
        db,
        a,
        a.contribution_type,
        interval=a.interval,
        anchor_day=a.anchor_day,
        valid_to=effective - timedelta(days=1),
        next_invoice_date=a.next_invoice_date if a.next_invoice_date and a.next_invoice_date < effective else None,
    )
    earliest = covered + timedelta(days=1) if covered is not None and covered >= effective else None
    if data["next_invoice_date"] is None:
        default = a.next_invoice_date if a.next_invoice_date and a.next_invoice_date >= effective else effective
        data["next_invoice_date"] = max(default, earliest) if earliest else default
    elif earliest is not None and data["next_invoice_date"] < earliest:
        raise bad_request(
            f"Die bisherige Zuordnung rechnet bis {covered:%d.%m.%Y} ab (keine Erstattung). Die erste Rechnung der "
            "neuen Zuordnung muss danach liegen, sonst würde ein Zeitraum doppelt abgerechnet.",
            {"next_invoice_date": f"Frühestens {earliest:%d.%m.%Y}"},
        )
    if earliest is not None and data["valid_to"] is not None and data["valid_to"] < earliest:
        raise bad_request(
            f"Die bisherige Zuordnung rechnet bis {covered:%d.%m.%Y} ab; die neue Zuordnung endet davor und hätte "
            "keinen eigenen Zeitraum. Bitte stattdessen „Korrigieren“ oder ein späteres Ende verwenden.",
            {"valid_to": f"Frühestens {earliest:%d.%m.%Y}"},
        )
    new_body = AssignmentIn.model_validate(data)
    # Alte Zuordnung zuerst verkürzen, damit Prüfung und Exclusion-Constraint den neuen Zeitraum frei sehen
    a.valid_to = effective - timedelta(days=1)
    if a.next_invoice_date is not None and a.next_invoice_date >= effective:
        a.next_invoice_date = None
    a.updated_by = actor.user_id
    db.flush()
    r = _resolve(db, contact, new_body, own_ids=(a.id,))
    successor = MemberContribution(contact_id=a.contact_id, created_by=actor.user_id, previous_id=a.id)
    _apply_assignment(successor, new_body, r, actor)
    db.add(successor)
    db.flush()
    audit.record(
        db,
        "member_contribution.changed",
        actor,
        object_type="contact",
        object_id=a.contact_id,
        details={"assignment": str(a.id), "successor": str(successor.id), "from": effective.isoformat()},
    )
    return successor


def end_assignment(db: Session, a: MemberContribution, version: int, end: date, actor: Actor) -> None:
    if a.version != version:
        raise conflict()
    if end < a.valid_from:
        raise bad_request("Das Ende liegt vor dem Beginn.", {"valid_to": "Ende liegt vor dem Beginn"})
    if a.valid_to is not None and end > a.valid_to:
        raise bad_request("Die Zuordnung endet bereits früher.", {"valid_to": "Bereits früher beendet"})
    _check_end_after_billed(db, a.id, end, "valid_to")
    a.valid_to = end
    if a.next_invoice_date is not None and a.next_invoice_date > end:
        a.next_invoice_date = None
    a.updated_by = actor.user_id
    db.flush()
    audit.record(
        db,
        "member_contribution.ended",
        actor,
        object_type="contact",
        object_id=a.contact_id,
        details={"assignment": str(a.id), "valid_to": end.isoformat()},
    )


def delete_assignment(db: Session, a: MemberContribution, actor: Actor) -> None:
    """Erfassungsfehler entfernen; nur, solange keine Rechnung dazu besteht (auch keine verworfene)."""
    if _billed(db, a.id)[0]:
        raise bad_request("Zu dieser Zuordnung bestehen Rechnungen. Bitte die Zuordnung beenden statt löschen.")
    successor = db.execute(select(MemberContribution.id).where(MemberContribution.previous_id == a.id)).first()
    if successor:
        raise bad_request("Die Zuordnung hat einen Nachfolger und bleibt als früherer Stand erhalten.")
    audit.record(
        db,
        "member_contribution.deleted",
        actor,
        object_type="contact",
        object_id=a.contact_id,
        details={"assignment": str(a.id)},
    )
    db.delete(a)


def assignments_of(db: Session, contact_id: uuid.UUID) -> list[MemberContribution]:
    return list(
        db.execute(
            select(MemberContribution)
            .where(MemberContribution.contact_id == contact_id)
            .order_by(MemberContribution.valid_from.desc(), MemberContribution.created_at.desc())
        ).scalars()
    )


# ------------------------------------------------------------------------------------ Vorschau


@dataclass(frozen=True)
class NextInvoice:
    invoice_date: date
    period_from: date
    period_to: date
    base_amount: Decimal | None
    additional_amount: Decimal
    total: Decimal | None
    due_date: date | None
    #: z. B. „anteilig 5 von 12 Monaten“; None bei vollem Betrag
    share_label: str | None = None


def next_invoice(a: MemberContribution, fiscal_year_start_month: int) -> NextInvoice | None:
    """Vorschau der nächsten Rechnung: Datum, Zeitraum und Betrag (Version des Pooleintrags am Rechnungsdatum,
    bei unterjährigem Beginn nach Geschäftsjahr anteilig)."""
    if a.next_invoice_date is None:
        return None
    start = a.next_invoice_date
    schedule = schedule_of(a.contribution_type, fiscal_year_start_month)
    base = dom.rate_at(rates_of(a.contribution_type), start)
    due = start + timedelta(days=a.payment_term.due_days) if a.payment_term else None
    part = dom.share(start, a.interval, schedule)
    amounts = dom.period_amounts(base, a.additional_amount, part, schedule) if base is not None else None
    return NextInvoice(
        invoice_date=start,
        period_from=start,
        period_to=dom.period_end(start, a.interval, a.anchor_day, schedule),
        base_amount=amounts.base if amounts else None,
        additional_amount=amounts.additional if amounts else a.additional_amount,
        total=amounts.total if amounts else None,
        due_date=due,
        share_label=part.label if part else None,
    )


def assignment_state(a: MemberContribution, today: date) -> str:
    if a.valid_from > today:
        return "future"
    if a.valid_to is not None and a.valid_to < today:
        return "ended"
    return "active"
