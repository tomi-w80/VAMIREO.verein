"""Beitragsänderung aus dem Mitgliederportal (V-P-03, 0.6.2, docs/KONZEPT_PHASE_0.6.md §5).

Ablauf: Das Mitglied gibt Mitgliedsnummer und E-Mail-Adresse ein. Nur wenn beide zu einem aktiven Mitglied mit dieser
hinterlegten Adresse passen, geht an diese Adresse ein Einmallink (30 Minuten, W-9); das Portal antwortet in jedem Fall
gleich. Über den Link wählt das Mitglied einen anderen Beitrag oder zusätzlichen Betrag und den gewünschten Termin,
frühestens den Beginn des nächsten Abrechnungszeitraums (W-10). Eine Person mit ``portal.applications`` prüft den
Antrag, stellt bei Bedarf eine Rückfrage, genehmigt ihn („Ändern ab“: neue zeitliche Beitragszuordnung, die bisherige
endet am Vortag) oder lehnt ihn ab. Festgeschriebene Rechnungen werden nie geändert.
"""

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import contributions as cdom
from app.models import ChangeRequestEvent, Contact, ContributionChangeRequest, ContributionType, Invoice
from app.models.contributions import MemberContribution
from app.models.portal import CHANGE_STATUS_LABELS, OPEN_CHANGE_STATUSES
from app.services import applications, audit, contributions, notifications, outbox, portal
from app.services.audit import Actor
from app.services.delivery import valid_email
from app.services.documents import format_date

PERMISSION = applications.PERMISSION
LINK_VALID = timedelta(minutes=30)
QUESTION_VALID = applications.QUESTION_VALID
MAX_DESIRED_MONTHS = 12
_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def contact_name(c: Contact) -> str:
    return " ".join(p for p in (c.title, c.first_name, c.last_name) if p) or (c.last_name or "")


def _euro(v: Decimal) -> str:
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------------------------- Identifizierung


def _normalize_number(v: str) -> str:
    return re.sub(r"[\s.]", "", v or "").upper()


def eligible(c: Contact, today: date) -> bool:
    """Aktives Mitglied mit verwendbarer E-Mail-Adresse."""
    return (
        c.is_member
        and c.archived_at is None
        and c.anonymized_at is None
        and (c.exit_date is None or c.exit_date >= today)
        and valid_email(c.email) is not None
    )


def find_member(db: Session, number: str, email: str, today: date) -> Contact | None:
    """Mitglied zu Mitgliedsnummer und hinterlegter E-Mail-Adresse (beide müssen passen, W-9)."""
    norm, mail = _normalize_number(number), (email or "").strip().lower()
    if not norm or not mail:
        return None
    rows = db.execute(
        select(Contact).where(
            Contact.number.is_not(None),
            func.upper(func.replace(func.replace(Contact.number, ".", ""), " ", "")) == norm,
        )
    ).scalars()
    for c in rows:
        address = valid_email(c.email)
        if eligible(c, today) and address is not None and address.lower() == mail:
            return c
    return None


class IdentifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    member_number: str = Field(max_length=50)
    email: str = Field(max_length=320)
    form_token: str | None = Field(default=None, max_length=200)
    #: Verstecktes Feld; Menschen füllen es nicht aus
    website: str | None = Field(default=None, max_length=200)


def request_link(db: Session, body: IdentifyIn, ip: str | None, today: date | None = None) -> str:
    """Einmallink an die hinterlegte Adresse senden. Rückgabe nur für Protokoll und Tests; das Portal antwortet immer
    gleich: ``sent``, ``no_match``, ``rate_mail`` oder der Grund der Formularprüfung (z. B. ``rate_ip``)."""
    today = today or berlin_today()
    check = portal.check_submission(db, body.form_token, body.website, ip)
    if not check.accepted:
        return check.reason or "rejected"
    contact = find_member(db, body.member_number, body.email, today)
    if contact is None:
        return "no_match"
    address = valid_email(contact.email)
    assert address is not None
    savepoint = db.begin_nested()
    try:
        token = portal.issue_verification(db, "change", address, contact.id, LINK_VALID)
    except portal.RateLimited:
        savepoint.rollback()
        return "rate_mail"
    outbox.queue_mail(
        db,
        "portal_aenderung_link",
        address,
        {
            "name": contact_name(contact),
            "mitgliedsnummer": contact.number,
            "portallink": portal.link(db, "aenderung", token),
        },
        ("contact", str(contact.id)),
        idempotency_key=f"change-link:{uuid7()}",
    )
    audit.record(db, "portal.change.link_sent", audit.SYSTEM, object_type="contact", object_id=contact.id)
    db.flush()
    return "sent"


# ---------------------------------------------------------------------------------- Aktueller Beitrag


def current_assignment(db: Session, contact_id: uuid.UUID, today: date) -> MemberContribution | None:
    """Beitragszuordnung, auf die sich eine Änderung bezieht: die zuletzt beginnende, heute oder künftig gültige
    Zuordnung eines Beitrags (keine Spende)."""
    return db.execute(
        select(MemberContribution)
        .join(ContributionType, ContributionType.id == MemberContribution.contribution_type_id)
        .where(
            MemberContribution.contact_id == contact_id,
            ContributionType.kind == "contribution",
            (MemberContribution.valid_to.is_(None)) | (MemberContribution.valid_to >= today),
        )
        .order_by(MemberContribution.valid_from.desc(), MemberContribution.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def earliest_from(db: Session, a: MemberContribution | None, today: date) -> date:
    """Frühester Termin einer Änderung (W-10): Beginn des nächsten Abrechnungszeitraums, nie rückwirkend."""
    if a is None:
        return today + timedelta(days=1)
    floor = max(today, a.valid_from)
    start = a.next_invoice_date
    if start is None:
        # Bis zum Ende ist alles abgerechnet: frühestens nach dem abgerechneten Zeitraum
        covered = contributions.covered_until(
            db,
            a,
            a.contribution_type,
            interval=a.interval,
            anchor_day=a.anchor_day,
            valid_to=a.valid_to,
            next_invoice_date=None,
        )
        return max(floor, covered or floor) + timedelta(days=1)
    schedule = contributions.schedule_of(a.contribution_type, contributions.fiscal_year_start(db))
    while start <= floor:
        start = cdom.period_end(start, a.interval, a.anchor_day, schedule) + timedelta(days=1)
    return start


@dataclass(frozen=True)
class CurrentContribution:
    assignment: MemberContribution | None
    name: str | None
    amount: Decimal | None
    additional_amount: Decimal
    interval_label: str | None


def describe(a: MemberContribution | None, today: date) -> CurrentContribution:
    if a is None:
        return CurrentContribution(None, None, None, Decimal("0.00"), None)
    on = max(today, a.valid_from)
    return CurrentContribution(
        a,
        a.contribution_type.name,
        cdom.rate_at(contributions.rates_of(a.contribution_type), on),
        a.additional_amount,
        cdom.INTERVAL_LABELS.get(a.interval, a.interval),
    )


def open_request(db: Session, contact_id: uuid.UUID) -> ContributionChangeRequest | None:
    return db.execute(
        select(ContributionChangeRequest).where(
            ContributionChangeRequest.contact_id == contact_id,
            ContributionChangeRequest.status.in_(OPEN_CHANGE_STATUSES),
        )
    ).scalar_one_or_none()


# ----------------------------------------------------------------------------------- Antrag im Portal


@dataclass(frozen=True)
class ChangeForm:
    contact: Contact
    current: CurrentContribution
    earliest: date
    latest: date
    offers: list[applications.Offer]
    open_reference: str | None


def _member_for(db: Session, contact_id: uuid.UUID | None, today: date) -> Contact | None:
    if contact_id is None:
        return None
    c = db.get(Contact, contact_id)
    return c if c is not None and eligible(c, today) else None


def form_for(db: Session, token: str, today: date | None = None) -> ChangeForm | None:
    """Angaben zum Einmallink, ohne ihn einzulösen. Ungültig, abgelaufen oder kein aktives Mitglied mehr: None."""
    today = today or berlin_today()
    v = portal.peek_verification(db, "change", token)
    contact = _member_for(db, v.subject_id if v else None, today)
    if contact is None:
        return None
    a = current_assignment(db, contact.id, today)
    earliest = earliest_from(db, a, today)
    offers = applications.offers(db, today)
    cur = describe(a, today)
    if a is not None and all(o.id != a.contribution_type_id for o in offers):
        # Den bisherigen Beitrag beibehalten und nur den zusätzlichen Betrag ändern geht immer
        t = a.contribution_type
        if t.active and cur.amount is not None:
            label = cdom.INTERVAL_LABELS.get(a.interval, a.interval)
            offers = [applications.Offer(t.id, t.name, t.description, cur.amount, a.interval, label, False), *offers]
    pending = open_request(db, contact.id)
    return ChangeForm(
        contact,
        cur,
        earliest,
        cdom.add_months(earliest, MAX_DESIRED_MONTHS),
        offers,
        pending.reference if pending else None,
    )


class ChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=200)
    contribution_type_id: uuid.UUID | None = None
    #: In ganzen Euro je Beitragszeitraum (wie im Aufnahmeantrag, U-5)
    additional_amount: int = Field(default=0, ge=0, le=1_000_000)
    desired_from: date | None = None
    remark: str | None = Field(default=None, max_length=2000)


def _reference(db: Session) -> str:
    for _ in range(20):
        ref = "B-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(8))
        if db.scalar(select(ContributionChangeRequest.id).where(ContributionChangeRequest.reference == ref)) is None:
            return ref
    raise RuntimeError("Keine freie Antragsreferenz gefunden")  # pragma: no cover


def _event(
    db: Session, req: ContributionChangeRequest, kind: str, text: str | None = None, user_id: uuid.UUID | None = None
) -> None:
    db.add(ChangeRequestEvent(id=uuid7(), change_request_id=req.id, kind=kind, text=text, created_by=user_id))


def _internal_link(db: Session, req: ContributionChangeRequest) -> str:
    from app.services.settings import get_system_settings

    return f"{get_system_settings(db).app_base_url}/app/mitglieder/beitragsaenderungen/{req.id}"


def _notify_staff(db: Session, req: ContributionChangeRequest, text: str, dedup: str) -> None:
    users = notifications.users_with_permission(db, PERMISSION)
    notifications.notify(
        db,
        [u.id for u in users],
        type="portal_antrag",
        text=text,
        dedup_key=dedup,
        link=f"/mitglieder/beitragsaenderungen/{req.id}",
    )


def submit(db: Session, body: ChangeIn, today: date | None = None) -> ContributionChangeRequest | None:
    """Antrag stellen. Eingabefehler: 400 mit Feldern (der Link bleibt gültig). Ungültiger Link: None."""
    today = today or berlin_today()
    form = form_for(db, body.token, today)
    if form is None:
        return None
    if form.open_reference:
        raise bad_request(
            f"Zu Ihrer Mitgliedschaft liegt bereits ein offener Antrag vor (Referenz {form.open_reference}). Bitte "
            "warten Sie, bis wir ihn bearbeitet haben.",
            code="change_open",
        )
    errors: dict[str, str] = portal.control_char_errors({"remark": body.remark}, {"remark"})
    offer = next((o for o in form.offers if o.id == body.contribution_type_id), None)
    if offer is None:
        errors["contribution_type_id"] = "Bitte einen Beitrag auswählen"
    if body.desired_from is None:
        errors["desired_from"] = "Pflichtfeld"
    elif body.desired_from < form.earliest:
        errors["desired_from"] = f"Frühestens zum {form.earliest:%d.%m.%Y}"
    elif body.desired_from > form.latest:
        errors["desired_from"] = f"Höchstens bis {form.latest:%d.%m.%Y}"
    additional = Decimal(body.additional_amount).quantize(Decimal("0.01"))
    cur = form.current
    if (
        offer is not None
        and cur.assignment is not None
        and offer.id == cur.assignment.contribution_type_id
        and additional == cur.additional_amount
    ):
        errors["contribution_type_id"] = "Bitte ändern Sie den Beitrag oder den zusätzlichen Betrag"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert offer is not None and body.desired_from is not None
    v = portal.consume_verification(db, "change", body.token)
    if v is None or v.subject_id != form.contact.id:
        return None
    contact = form.contact
    req = ContributionChangeRequest(
        id=uuid7(),
        reference=_reference(db),
        status="received",
        contact_id=contact.id,
        assignment_id=cur.assignment.id if cur.assignment else None,
        contribution_type_id=offer.id,
        additional_amount=additional,
        earliest_from=form.earliest,
        desired_from=body.desired_from,
        remark=_clean(body.remark),
    )
    db.add(req)
    db.flush()
    _event(db, req, "submitted")
    _notify_staff(
        db, req, f"Neuer Antrag auf Beitragsänderung {req.reference} aus dem Mitgliederportal.", f"change:{req.id}"
    )
    address = valid_email(contact.email)
    assert address is not None
    outbox.queue_mail(
        db,
        "portal_aenderung_eingang",
        address,
        {"name": contact_name(contact), "referenz": req.reference, "mitgliedsnummer": contact.number},
        ("contribution_change_request", str(req.id)),
        idempotency_key=f"change-received:{req.id}",
    )
    box = portal.get_settings(db).notification_address
    if box:
        outbox.queue_mail(
            db,
            "portal_aenderung_intern",
            str(box),
            {"referenz": req.reference, "link": _internal_link(db, req)},
            ("contribution_change_request", str(req.id)),
            idempotency_key=f"change-box:{req.id}",
        )
    audit.record(db, "portal.change.submitted", audit.SYSTEM, object_type="contact", object_id=contact.id,
                 details={"change_request": str(req.id)})  # fmt: skip
    db.flush()
    return req


# ------------------------------------------------------------------------------------- Rückfragen


def _get(db: Session, req_id: uuid.UUID | None, *, for_update: bool = False) -> ContributionChangeRequest | None:
    if req_id is None:
        return None
    stmt = select(ContributionChangeRequest).where(ContributionChangeRequest.id == req_id)
    return db.execute(stmt.with_for_update() if for_update else stmt).scalar_one_or_none()


def _last_question(db: Session, req: ContributionChangeRequest) -> str | None:
    return db.scalar(
        select(ChangeRequestEvent.text)
        .where(ChangeRequestEvent.change_request_id == req.id, ChangeRequestEvent.kind == "question")
        .order_by(ChangeRequestEvent.created_at.desc())
        .limit(1)
    )


def question_for(db: Session, token: str) -> tuple[ContributionChangeRequest, str] | None:
    """Offene Rückfrage zu einem Antwortlink, ohne ihn einzulösen (Zweck ``question`` wie beim Aufnahmeantrag)."""
    v = portal.peek_verification(db, "question", token)
    req = _get(db, v.subject_id if v else None)
    if req is None or req.status != "question":
        return None
    return req, _last_question(db, req) or ""


def answer(db: Session, body: applications.AnswerIn) -> ContributionChangeRequest | None:
    """Antwort auf eine Rückfrage oder Rückzug durch das Mitglied (Link einmal nutzbar)."""
    text = _clean(body.text)
    if not body.withdraw and text is None:
        raise bad_request("Bitte geben Sie eine Antwort ein.", {"text": "Pflichtfeld"})
    if portal.has_control_chars(text, multiline=True):
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"text": portal.CONTROL_CHAR_MESSAGE})
    if not question_for(db, body.token):
        return None
    v = portal.consume_verification(db, "question", body.token)
    req = _get(db, v.subject_id if v else None, for_update=True)
    if req is None or req.status != "question":
        return None
    if body.withdraw:
        req.status, req.decided_at, req.decided_by = "withdrawn", utcnow(), None
        req.decision_note = "Vom Mitglied im Portal zurückgezogen."
        _event(db, req, "withdrawn", text)
        message = f"Antrag auf Beitragsänderung {req.reference} wurde vom Mitglied zurückgezogen."
    else:
        req.status = "in_review"
        _event(db, req, "answer", text)
        message = f"Antwort auf die Rückfrage zum Antrag auf Beitragsänderung {req.reference}."
    _notify_staff(db, req, message, f"change-answer:{req.id}:{utcnow().isoformat()}")
    audit.record(
        db,
        "portal.change.withdrawn" if body.withdraw else "portal.change.answered",
        audit.SYSTEM,
        object_type="contact",
        object_id=req.contact_id,
        details={"change_request": str(req.id)},
    )
    db.flush()
    return req


# ------------------------------------------------------------------------------- Interne Bearbeitung


def get_request(db: Session, req_id: uuid.UUID, *, for_update: bool = False) -> ContributionChangeRequest:
    req = _get(db, req_id, for_update=for_update)
    if req is None:
        raise not_found("Antrag nicht gefunden.")
    return req


def list_requests(db: Session, status: str | None = None) -> list[ContributionChangeRequest]:
    stmt = select(ContributionChangeRequest)
    if status == "open":
        stmt = stmt.where(ContributionChangeRequest.status.in_(OPEN_CHANGE_STATUSES))
    elif status:
        stmt = stmt.where(ContributionChangeRequest.status == status)
    return list(db.execute(stmt.order_by(ContributionChangeRequest.created_at.desc())).scalars())


def open_count(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(ContributionChangeRequest)
            .where(ContributionChangeRequest.status.in_(OPEN_CHANGE_STATUSES))
        )
        or 0
    )


def events(db: Session, req: ContributionChangeRequest) -> list[ChangeRequestEvent]:
    return list(
        db.execute(
            select(ChangeRequestEvent)
            .where(ChangeRequestEvent.change_request_id == req.id)
            .order_by(ChangeRequestEvent.created_at, ChangeRequestEvent.id)
        ).scalars()
    )


def drafts_from(db: Session, a: MemberContribution | None, on: date) -> int:
    """Rechnungsentwürfe der bisherigen Zuordnung für Zeiträume ab dem Termin (vor der Genehmigung zu verwerfen)."""
    if a is None:
        return 0
    return int(
        db.scalar(
            select(func.count())
            .select_from(Invoice)
            .where(Invoice.member_contribution_id == a.id, Invoice.status == "draft", Invoice.period_end >= on)
        )
        or 0
    )


def _check(req: ContributionChangeRequest, version: int, allowed: tuple[str, ...]) -> None:
    if req.version != version:
        raise conflict()
    if req.status not in allowed:
        raise bad_request(
            f"Im Status „{CHANGE_STATUS_LABELS[req.status]}“ ist das nicht möglich.", code="application_state"
        )


def _contact(db: Session, req: ContributionChangeRequest) -> Contact:
    c = db.get(Contact, req.contact_id)
    assert c is not None
    return c


def _audit(db: Session, action: str, actor: Actor, req: ContributionChangeRequest, **extra: str) -> None:
    audit.record(db, action, actor, object_type="contact", object_id=req.contact_id,
                 details={"change_request": str(req.id), **extra})  # fmt: skip


def start_review(db: Session, req: ContributionChangeRequest, version: int, actor: Actor) -> None:
    _check(req, version, ("received",))
    req.status = "in_review"
    _event(db, req, "review", None, actor.user_id)
    _audit(db, "portal.change.review", actor, req)
    db.flush()


def ask(db: Session, req: ContributionChangeRequest, version: int, text: str, actor: Actor) -> None:
    """Rückfrage per E-Mail an die hinterlegte Adresse mit Antwortlink (14 Tage)."""
    text = text.strip()
    if not text:
        raise bad_request("Bitte geben Sie die Rückfrage ein.", {"text": "Pflichtfeld"})
    _check(req, version, ("received", "in_review"))
    contact = _contact(db, req)
    address = valid_email(contact.email)
    if address is None:
        raise bad_request("Beim Mitglied ist keine verwendbare E-Mail-Adresse hinterlegt.")
    token = portal.issue_verification(db, "question", address, req.id, QUESTION_VALID, limited=False)
    req.status = "question"
    _event(db, req, "question", text, actor.user_id)
    outbox.queue_mail(
        db,
        "portal_aenderung_rueckfrage",
        address,
        {
            "name": contact_name(contact),
            "referenz": req.reference,
            "nachricht": text,
            "portallink": portal.link(db, "rueckfrage", token),
        },
        ("contribution_change_request", str(req.id)),
        idempotency_key=f"change-question:{req.id}:{uuid7()}",
        created_by_user_id=actor.user_id,
    )
    _audit(db, "portal.change.question", actor, req)
    db.flush()


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    #: Leer: Wunschtermin, frühestens der Beginn des nächsten Abrechnungszeitraums
    effective_from: date | None = None


def approve(
    db: Session, req: ContributionChangeRequest, body: ApproveIn, actor: Actor, today: date | None = None
) -> MemberContribution:
    """Genehmigen: neue Beitragszuordnung ab dem Termin („Ändern ab“), die bisherige endet am Vortag."""
    today = today or berlin_today()
    _check(req, body.version, ("received", "in_review"))
    contact = _contact(db, req)
    if not contact.is_member or contact.archived_at is not None or contact.anonymized_at is not None:
        raise bad_request("Der Kontakt ist kein aktives Mitglied mehr. Bitte den Antrag ablehnen.")
    a = current_assignment(db, contact.id, today)
    earliest = earliest_from(db, a, today)
    effective = body.effective_from or max(req.desired_from, earliest)
    if effective < earliest:
        raise bad_request(
            "Eine Änderung wirkt frühestens zum Beginn des nächsten Abrechnungszeitraums (W-10).",
            {"effective_from": f"Frühestens {earliest:%d.%m.%Y}"},
        )
    if contact.exit_date is not None and effective > contact.exit_date:
        raise bad_request(
            "Das Mitglied tritt vor diesem Termin aus.", {"effective_from": f"Spätestens {contact.exit_date:%d.%m.%Y}"}
        )
    if a is None or (a.valid_to is not None and effective > a.valid_to):
        new = contributions.create_assignment(
            db,
            contact,
            contributions.AssignmentIn(
                contribution_type_id=req.contribution_type_id,
                additional_amount=req.additional_amount,
                valid_from=effective,
                payer_contact_id=a.payer_contact_id if a else None,
                payment_term_id=a.payment_term_id if a else None,
                note=f"Beitragsänderung {req.reference} aus dem Mitgliederportal",
            ),
            actor,
        )
    else:
        same = a.contribution_type_id == req.contribution_type_id
        new = contributions.change_assignment(
            db,
            a,
            contributions.AssignmentChange(
                version=a.version,
                contribution_type_id=req.contribution_type_id,
                additional_amount=req.additional_amount,
                interval=a.interval if same else None,
                valid_from=effective,
                payer_contact_id=a.payer_contact_id,
                payment_term_id=a.payment_term_id,
                text_template_id=a.text_template_id if same else None,
                note=f"Beitragsänderung {req.reference} aus dem Mitgliederportal",
            ),
            actor,
        )
    req.status, req.decided_at, req.decided_by = "approved", utcnow(), actor.user_id
    req.effective_from, req.new_assignment_id = effective, new.id
    _event(db, req, "approved", None, actor.user_id)
    address = valid_email(contact.email)
    if address is not None:
        t = new.contribution_type
        amount = cdom.rate_at(contributions.rates_of(t), effective)
        label = cdom.INTERVAL_LABELS.get(new.interval, new.interval)
        beitrag = f"{t.name} ({_euro(amount)} {label})" if amount is not None else t.name
        if new.additional_amount > 0:
            beitrag += f" zuzüglich {_euro(new.additional_amount)}"
        outbox.queue_mail(
            db,
            "portal_aenderung_genehmigt",
            address,
            {
                "name": contact_name(contact),
                "referenz": req.reference,
                "beitrag": beitrag,
                "wirksam": format_date(effective),
            },
            ("contribution_change_request", str(req.id)),
            idempotency_key=f"change-approved:{req.id}",
            created_by_user_id=actor.user_id,
        )
    _audit(db, "portal.change.approved", actor, req, assignment=str(new.id), effective_from=effective.isoformat())
    db.flush()
    return new


def reject(db: Session, req: ContributionChangeRequest, body: applications.RejectIn, actor: Actor) -> None:
    reason = body.reason.strip()
    if not reason:
        raise bad_request("Bitte geben Sie eine Begründung an.", {"reason": "Pflichtfeld"})
    _check(req, body.version, OPEN_CHANGE_STATUSES)
    message = _clean(body.message)
    req.status, req.decided_at, req.decided_by, req.decision_note = "rejected", utcnow(), actor.user_id, reason
    _event(db, req, "rejected", message, actor.user_id)
    contact = _contact(db, req)
    address = valid_email(contact.email)
    if address is not None:
        outbox.queue_mail(
            db,
            "portal_aenderung_ablehnung",
            address,
            {"name": contact_name(contact), "referenz": req.reference, "nachricht": message},
            ("contribution_change_request", str(req.id)),
            idempotency_key=f"change-rejected:{req.id}",
            created_by_user_id=actor.user_id,
        )
    _audit(db, "portal.change.rejected", actor, req)
    db.flush()


def mark_withdrawn(db: Session, req: ContributionChangeRequest, body: applications.WithdrawIn, actor: Actor) -> None:
    """Rückzug, den das Mitglied dem Verein auf anderem Weg mitgeteilt hat (keine E-Mail)."""
    note = body.note.strip()
    if not note:
        raise bad_request("Bitte geben Sie an, wie der Rückzug mitgeteilt wurde.", {"note": "Pflichtfeld"})
    _check(req, body.version, OPEN_CHANGE_STATUSES)
    req.status, req.decided_at, req.decided_by, req.decision_note = "withdrawn", utcnow(), actor.user_id, note
    _event(db, req, "withdrawn", None, actor.user_id)
    _audit(db, "portal.change.withdrawn", actor, req)
    db.flush()
