"""Rundschreiben, Verteiler und Kommunikationsangaben am Kontakt (Phase 0.7.4, V-M-05, G-1 bis G-8).

Ablauf: Entwurf mit Art (Vereinsmitteilung oder Newsletter), Betreff, Text mit Platzhaltern und Auswahl der Empfänger
(Filter der Mitgliederliste oder gespeicherter Verteiler, dazu einzeln hinzugefügte oder entfernte Kontakte). Vor dem
Versand zeigt die Vorschau Empfänger, Weg und den Text für den ersten Empfänger; eine Testmail geht an die eigene
Adresse. Beim Versand wird die Empfängerzahl bestätigt, die Empfängerliste festgehalten, je E-Mail-Empfänger eine
Nachricht in die Outbox gestellt und für alle anderen ein Serienbrief bereitgestellt.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader, PdfWriter
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today, to_berlin, utcnow
from app.domain import circulars as dom
from app.domain import contributions as cdom
from app.domain import receipt_files
from app.models import (
    Circular,
    CircularAttachment,
    CircularRecipient,
    Contact,
    DistributionList,
    EmailMessage,
    HouseholdMember,
    MemberContribution,
    MemberStatusHistory,
    User,
)
from app.services import audit, billing, clamav, delivery, document_pdf, organization, outbox
from app.services import households as hhsvc
from app.services import members as msvc
from app.services.audit import Actor
from app.services.documents import format_date, format_euro
from app.services.letterhead import layout_snapshot
from app.services.templates import Rendered

KIND_LABELS = {"notice": "Vereinsmitteilung", "newsletter": "Newsletter/Werbung"}
PREFERENCE_LABELS = {
    "auto": "E-Mail, sonst Brief",
    "post": "immer per Brief",
    "none": "keine Rundschreiben (Widerspruch)",
}
CHANNEL_LABELS = {"email": "E-Mail", "post": "Brief", "skipped": "nicht versendet"}
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_RECIPIENTS = 5000
MAX_BODY = 20000
HISTORY_FIELD = "circular"

#: Filterschlüssel der Mitgliederliste, die ein Verteiler bzw. Rundschreiben speichern darf
FILTER_KEYS = (
    "q",
    "scope",
    "status",
    "missing",
    "birthday_month",
    "entry_from",
    "entry_to",
    "exit_from",
    "exit_to",
    "active_on",
    "active_dates",
    "function_id",
    "group_id",
    "household",
    "minor_without_guardian",
    "honor_type_id",
    "include_archived",
)
_MULTI = ("status", "missing")


# ---------------------------------------------------------------------------------------------------- Filter


def clean_filter(raw: dict[str, Any] | None) -> dict[str, list[str]]:
    """Filter als Schlüssel → Werteliste; prüft alle Werte (wie die Mitgliederliste)."""
    out: dict[str, list[str]] = {}
    for key, value in (raw or {}).items():
        if key not in FILTER_KEYS:
            raise bad_request(f"Unbekannter Filter „{key}“", {"filter": "Unzulässiger Filter"})
        values = [str(v) for v in (value if isinstance(value, list) else [value]) if str(v).strip()]
        if not values:
            continue
        if key not in _MULTI and len(values) > 1:
            raise bad_request(f"Filter „{key}“ hat nur einen Wert", {"filter": "Unzulässiger Filter"})
        out[key] = values
    to_list_filter(out)
    return out


def _one(f: dict[str, list[str]], key: str) -> str | None:
    v = f.get(key)
    return v[0] if v else None


def _date(f: dict[str, list[str]], key: str) -> date | None:
    v = _one(f, key)
    if v is None:
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise bad_request(f"Ungültiges Datum im Filter „{key}“", {"filter": "Unzulässiger Filter"}) from None


def to_list_filter(f: dict[str, list[str]]) -> msvc.ListFilter:
    scope = _one(f, "scope") or "members"
    statuses = f.get("status", [])
    missing = f.get("missing", [])
    month = _one(f, "birthday_month")
    function_id = _one(f, "function_id")
    group_id = _one(f, "group_id")
    honor_type_id = _one(f, "honor_type_id")
    household = _one(f, "household")
    active_dates = _one(f, "active_dates")
    bad = (
        scope not in msvc.SCOPES
        or any(s not in msvc.STATUSES for s in statuses)
        or any(m not in msvc.MISSING for m in missing)
        or (month is not None and (not month.isdigit() or not 1 <= int(month) <= 12))
        or (active_dates is not None and active_dates not in ("any", "none"))
        or (household is not None and household not in ("any", "none"))
    )
    if bad:
        raise bad_request("Unzulässiger Filter", {"filter": "Unzulässiger Filter"})
    try:
        fid = uuid.UUID(function_id) if function_id else None
        gid = uuid.UUID(group_id) if group_id else None
        hid = uuid.UUID(honor_type_id) if honor_type_id else None
    except ValueError:
        raise bad_request("Unzulässiger Filter", {"filter": "Unzulässiger Filter"}) from None
    return msvc.ListFilter(
        q=(_one(f, "q") or "")[:100] or None,
        scope=scope,
        statuses=statuses,
        missing=missing,
        birthday_month=int(month) if month else None,
        entry_from=_date(f, "entry_from"),
        entry_to=_date(f, "entry_to"),
        exit_from=_date(f, "exit_from"),
        exit_to=_date(f, "exit_to"),
        include_archived=_one(f, "include_archived") == "true",
        active_on=_date(f, "active_on"),
        active_dates=active_dates,
        function_id=fid,
        group_id=gid,
        household=household,
        minor_without_guardian=_one(f, "minor_without_guardian") == "true",
        honor_type_id=hid,
    )


# ------------------------------------------------------------------------------------- Kommunikationsangaben


class CommunicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    circular_preference: str = Field(pattern="^(auto|post|none)$")
    newsletter_consent_on: date | None = None
    newsletter_consent_source: str | None = Field(default=None, max_length=300)
    newsletter_withdrawn_on: date | None = None


COMM_FIELDS = ("circular_preference", "newsletter_consent_on", "newsletter_consent_source", "newsletter_withdrawn_on")


def update_communication(db: Session, contact: Contact, body: CommunicationIn, actor: Actor) -> list[str]:
    if contact.version != body.version:
        raise conflict()
    if contact.anonymized_at is not None or contact.archived_at is not None:
        raise bad_request("Archivierte Kontakte können nicht geändert werden. Bitte zuerst wiederherstellen.")
    today = berlin_today()
    source = (body.newsletter_consent_source or "").strip() or None
    errors: dict[str, str] = {}
    if body.newsletter_consent_on is not None:
        if body.newsletter_consent_on > today:
            errors["newsletter_consent_on"] = "Darf nicht in der Zukunft liegen"
        if source is None:
            errors["newsletter_consent_source"] = "Bitte angeben, wie die Einwilligung erteilt wurde"
    elif source is not None:
        errors["newsletter_consent_on"] = "Bitte das Datum der Einwilligung angeben"
    if body.newsletter_withdrawn_on is not None:
        if body.newsletter_consent_on is None:
            errors["newsletter_withdrawn_on"] = "Ein Widerruf setzt eine Einwilligung voraus"
        elif body.newsletter_withdrawn_on < body.newsletter_consent_on:
            errors["newsletter_withdrawn_on"] = "Darf nicht vor der Einwilligung liegen"
        elif body.newsletter_withdrawn_on > today:
            errors["newsletter_withdrawn_on"] = "Darf nicht in der Zukunft liegen"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    new = {
        "circular_preference": body.circular_preference,
        "newsletter_consent_on": body.newsletter_consent_on,
        "newsletter_consent_source": source,
        "newsletter_withdrawn_on": body.newsletter_withdrawn_on,
    }
    changed = [k for k in COMM_FIELDS if getattr(contact, k) != new[k]]
    for k in changed:
        old = getattr(contact, k)
        db.add(
            MemberStatusHistory(
                contact_id=contact.id,
                changed_by=actor.user_id,
                field=k,
                old_value=msvc._fmt(old),
                new_value=msvc._fmt(new[k]),
            )
        )
        setattr(contact, k, new[k])
    if changed:
        contact.updated_by = actor.user_id
        db.flush()
        audit.record(
            db, "contact.communication.updated", actor, object_type="contact", object_id=contact.id,
            details={"fields": changed},
        )  # fmt: skip
    return changed


# ----------------------------------------------------------------------------------------------- Verteiler


class DistributionListIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    filter: dict[str, Any] = Field(default_factory=dict)
    version: int | None = None


def _check_name(db: Session, name: str, own: uuid.UUID | None) -> None:
    other = db.scalar(select(DistributionList.id).where(func.lower(DistributionList.name) == name.lower()))
    if other is not None and other != own:
        raise bad_request("Es gibt bereits einen Verteiler mit diesem Namen.", {"name": "Name bereits vergeben"})


def save_list(db: Session, dl: DistributionList | None, body: DistributionListIn, actor: Actor) -> DistributionList:
    name = body.name.strip()
    if not name:
        raise bad_request("Bitte einen Namen angeben.", {"name": "Pflichtangabe"})
    _check_name(db, name, dl.id if dl else None)
    flt = clean_filter(body.filter)
    if dl is None:
        dl = DistributionList(name=name, created_by=actor.user_id)
        db.add(dl)
        event = "distribution_list.created"
    else:
        if body.version != dl.version:
            raise conflict()
        event = "distribution_list.updated"
    dl.name, dl.description, dl.filter, dl.updated_by = (
        name,
        (body.description or "").strip() or None,
        flt,
        actor.user_id,
    )
    db.flush()
    audit.record(db, event, actor, object_type="distribution_list", object_id=dl.id, details={"name": name})
    return dl


def delete_list(db: Session, dl: DistributionList, actor: Actor) -> None:
    """Rundschreiben behalten den Namen des Verteilers; offene Entwürfe verlieren den Verweis und übernehmen dessen
    Filter."""
    for c in db.scalars(select(Circular).where(Circular.distribution_list_id == dl.id, Circular.status == "draft")):
        c.filter, c.distribution_list_id = dict(dl.filter), None
    audit.record(db, "distribution_list.deleted", actor, object_type="distribution_list", object_id=dl.id,
                 details={"name": dl.name})  # fmt: skip
    db.delete(dl)
    db.flush()


def get_list(db: Session, list_id: uuid.UUID) -> DistributionList:
    dl = db.get(DistributionList, list_id)
    if dl is None:
        raise not_found()
    return dl


# --------------------------------------------------------------------------------------------- Rundschreiben


class CircularIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(notice|newsletter)$")
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=MAX_BODY)
    greeting: str = Field(default="formal", pattern="^(formal|personal)$")
    #: nur ein Brief je Haushalt (0.7.5, I-2)
    one_letter_per_household: bool = False
    distribution_list_id: uuid.UUID | None = None
    filter: dict[str, Any] = Field(default_factory=dict)
    added_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_RECIPIENTS)
    removed_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_RECIPIENTS)
    version: int | None = None


def get_circular(db: Session, circular_id: uuid.UUID, *, for_update: bool = False) -> Circular:
    stmt = select(Circular).where(Circular.id == circular_id)
    if for_update:
        stmt = stmt.with_for_update()
    c = db.scalar(stmt)
    if c is None:
        raise not_found()
    return c


def _draft(c: Circular) -> None:
    if c.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich ändern.", code="not_draft")


def save_circular(db: Session, c: Circular | None, body: CircularIn, actor: Actor) -> Circular:
    subject = body.subject.strip()
    if body.distribution_list_id is not None:
        dl = get_list(db, body.distribution_list_id)
        flt: dict[str, list[str]] = {}
        list_name: str | None = dl.name
    else:
        flt, list_name = clean_filter(body.filter), None
    if c is None:
        c = Circular(created_by=actor.user_id, status="draft")
        db.add(c)
        event = "circular.created"
    else:
        _draft(c)
        if body.version != c.version:
            raise conflict()
        event = "circular.updated"
    c.kind, c.subject, c.body, c.greeting = body.kind, subject, body.body.replace("\r\n", "\n"), body.greeting
    c.one_letter_per_household = body.one_letter_per_household
    c.distribution_list_id, c.distribution_list_name, c.filter = body.distribution_list_id, list_name, flt
    removed = set(body.removed_ids)
    c.added_ids = [i for i in dict.fromkeys(body.added_ids) if i not in removed]
    c.removed_ids = list(dict.fromkeys(body.removed_ids))
    c.updated_by = actor.user_id
    db.flush()
    audit.record(db, event, actor, object_type="circular", object_id=c.id, details={"kind": c.kind})
    return c


def discard(db: Session, c: Circular, version: int, reason: str, actor: Actor) -> None:
    _draft(c)
    if c.version != version:
        raise conflict()
    reason = reason.strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtangabe"})
    c.status, c.discarded_at, c.discarded_by, c.discard_reason = "discarded", utcnow(), actor.user_id, reason[:500]
    db.execute(delete(CircularAttachment).where(CircularAttachment.circular_id == c.id))
    db.flush()
    audit.record(db, "circular.discarded", actor, object_type="circular", object_id=c.id, details={"reason": reason})


def problems(c: Circular) -> list[str]:
    """Hinderungsgründe für Testmail und Versand (ohne Empfänger)."""
    out = [] if c.subject.strip() else ["Der Betreff ist leer."]
    out += [f"Betreff: {p.message}" for p in dom.check(c.subject)]
    out += [f"Text: {p.message}" for p in dom.check(c.body)]
    if not c.body.strip():
        out.append("Der Text ist leer.")
    return out


# --------------------------------------------------------------------------------------------- Empfänger


@dataclass
class Planned:
    contact: Contact
    channel: str
    reason: str | None
    email: str | None


def selection(db: Session, c: Circular) -> list[Contact]:
    """Kontakte aus Filter bzw. Verteiler, ergänzt um einzeln hinzugefügte und ohne einzeln entfernte."""
    raw = c.filter
    if c.distribution_list_id is not None:
        dl = db.get(DistributionList, c.distribution_list_id)
        raw = dl.filter if dl else {}
    f = to_list_filter(raw or {})
    contacts, total = msvc.list_contacts(db, f, sort="name", limit=MAX_RECIPIENTS + 1)
    if total > MAX_RECIPIENTS:
        raise bad_request(
            f"Die Auswahl enthält {total} Kontakte; ein Rundschreiben geht an höchstens {MAX_RECIPIENTS}.",
            code="too_many",
        )
    seen = {x.id for x in contacts}
    extra = [i for i in c.added_ids if i not in seen]
    if extra:
        contacts += list(db.scalars(select(Contact).where(Contact.id.in_(extra))))
    removed = set(c.removed_ids)
    out = [x for x in contacts if x.id not in removed and x.anonymized_at is None]
    out.sort(key=lambda x: (x.last_name.lower(), (x.first_name or "").lower(), str(x.id)))
    return out


def postal_complete(x: Contact) -> bool:
    return bool(x.street and x.postal_code and x.city)


def plan(db: Session, c: Circular, today: date | None = None) -> list[Planned]:
    today = today or berlin_today()
    out: list[Planned] = []
    for x in selection(db, c):
        email = delivery.valid_email(x.email)
        ch = dom.choose(
            kind=c.kind,
            is_member=x.is_member,
            exited=x.exit_date is not None and x.exit_date < today,
            archived=x.archived_at is not None,
            preference=x.circular_preference,
            consent=dom.consent_valid(x.newsletter_consent_on, x.newsletter_withdrawn_on),
            email=email,
            postal_complete=postal_complete(x),
        )
        out.append(Planned(x, ch.channel, ch.reason, email if ch.channel == "email" else None))
    if c.one_letter_per_household:
        _one_letter_per_household(db, out)
    return out


def _one_letter_per_household(db: Session, planned: list[Planned]) -> None:
    """Je Haushalt bekommt nur eine Person einen Brief: zuerst Elternteil, dann Partner/in, sonstige und Kinder,
    bei gleicher Rolle in der Reihenfolge der Auswahl. E-Mails gehen weiter an jede Person (I-2)."""
    post = [p for p in planned if p.channel == "post"]
    if len(post) < 2:
        return
    rows = db.execute(
        select(HouseholdMember.contact_id, HouseholdMember.role, HouseholdMember.household_id).where(
            HouseholdMember.contact_id.in_([p.contact.id for p in post])
        )
    ).all()
    info = {cid: (role, hid) for cid, role, hid in rows}
    by_household: dict[uuid.UUID, list[Planned]] = {}
    for p in post:
        if p.contact.id in info:
            by_household.setdefault(info[p.contact.id][1], []).append(p)
    for members in by_household.values():
        members.sort(key=lambda p: hhsvc.ROLE_ORDER.get(info[p.contact.id][0], 9))
        receiver = members[0]
        for p in members[1:]:
            p.channel, p.email = "skipped", None
            p.reason = f"{dom.SKIP_HOUSEHOLD} {msvc_name(receiver.contact)}"


def _contributions(db: Session, contact_ids: Sequence[uuid.UUID], today: date) -> dict[uuid.UUID, tuple[str, str]]:
    rows = db.scalars(
        select(MemberContribution)
        .where(
            MemberContribution.contact_id.in_(list(contact_ids)),
            MemberContribution.valid_from <= today,
            (MemberContribution.valid_to.is_(None)) | (MemberContribution.valid_to >= today),
        )
        .order_by(MemberContribution.valid_from)
    )
    names: dict[uuid.UUID, list[str]] = {}
    amounts: dict[uuid.UUID, list[str]] = {}
    for a in rows:
        t = a.contribution_type
        if t.kind != "contribution":
            continue
        base = cdom.rate_at([cdom.Rate(r.valid_from, r.amount) for r in t.rates], today)
        total = cdom.total(base, a.additional_amount)
        names.setdefault(a.contact_id, []).append(t.name)
        if total is not None:
            label = cdom.INTERVAL_LABELS.get(a.interval, a.interval)
            amounts.setdefault(a.contact_id, []).append(f"{format_euro(total)} {label}")
    return {k: (", ".join(v), ", ".join(amounts.get(k, []))) for k, v in names.items()}


def values_for(x: Contact, greeting: str, org_name: str, contrib: tuple[str, str] | None) -> dict[str, str]:
    return {
        "briefanrede": dom.greeting(x.kind, x.salutation, x.title, x.first_name, x.last_name, greeting),
        "vorname": (x.first_name or "") if x.kind == "person" else "",
        "nachname": x.last_name,
        "mitgliedsnummer": x.number or "",
        "eintritt": format_date(x.entry_date) if x.entry_date else "",
        "vereinsname": org_name,
        "beitrag": contrib[0] if contrib else "",
        "beitragsbetrag": contrib[1] if contrib else "",
    }


def mail_text(c: Circular, values: dict[str, str]) -> tuple[str, str]:
    body = dom.render(c.body, values)
    if c.kind == "newsletter":
        body = f"{body.rstrip()}\n\n-- \n{dom.render(dom.NEWSLETTER_FOOTER, values)}"
    return dom.render(c.subject, values), body


@dataclass
class Preview:
    planned: list[Planned]
    subject: str
    body: str
    sample_name: str | None
    problems: list[str]

    def count(self, channel: str) -> int:
        return sum(1 for p in self.planned if p.channel == channel)


def preview(db: Session, c: Circular) -> Preview:
    planned = plan(db, c)
    org = organization.get_organization(db)
    first = next((p for p in planned if p.channel != "skipped"), None)
    if first is not None:
        contrib = _contributions(db, [first.contact.id], berlin_today()).get(first.contact.id)
        values = values_for(first.contact, c.greeting, org.name, contrib)
    else:
        values = {**dom.SAMPLE_VALUES, "vereinsname": org.name}
    issues = problems(c)
    subject, body = mail_text(c, values) if not issues else (c.subject, c.body)
    name = msvc_name(first.contact) if first else None
    return Preview(planned, subject, body, name, issues)


def msvc_name(x: Contact) -> str:
    if x.kind != "person":
        return x.last_name
    return f"{x.last_name}, {x.first_name}" if x.first_name else x.last_name


# ---------------------------------------------------------------------------------------------------- Anhänge


def add_attachment(db: Session, c: Circular, data: bytes, filename: str, actor: Actor) -> CircularAttachment:
    _draft(c)
    existing = list(db.scalars(select(CircularAttachment).where(CircularAttachment.circular_id == c.id)))
    if len(existing) >= MAX_ATTACHMENTS:
        raise bad_request(f"Höchstens {MAX_ATTACHMENTS} Anhänge je Rundschreiben.", code="attachment_rejected")
    if not data:
        raise bad_request("Die Datei ist leer.", code="attachment_rejected")
    if sum(a.size for a in existing) + len(data) > MAX_ATTACHMENT_BYTES:
        raise bad_request("Die Anhänge sind zusammen größer als 10 MB.", code="attachment_rejected")
    try:
        kind = receipt_files.detect(data)
    except receipt_files.DocumentFileError:
        kind = ""
    if kind != "pdf":
        raise bad_request("Als Anhang sind nur PDF-Dateien erlaubt.", code="attachment_rejected")
    try:
        scan = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Die Datei kann derzeit nicht auf Viren geprüft werden. Bitte später erneut versuchen.",
            code="scanner_unavailable",
        ) from None
    if not scan.clean:
        audit.record(db, "circular.attachment.rejected", actor, object_type="circular", object_id=c.id,
                     details={"reason": "virus"})  # fmt: skip
        db.commit()
        raise bad_request("Die Datei wurde nicht angenommen.", code="attachment_rejected")
    name = _safe_name(filename)
    att = CircularAttachment(
        circular_id=c.id,
        position=max((a.position for a in existing), default=-1) + 1,
        filename=name,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        content=data,
        created_by=actor.user_id,
    )
    db.add(att)
    db.flush()
    audit.record(db, "circular.attachment.added", actor, object_type="circular", object_id=c.id,
                 details={"filename": name, "size": len(data)})  # fmt: skip
    return att


def _safe_name(filename: str) -> str:
    base = re.sub(r"[^\w .()-]", "_", (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]).strip(" .") or "Anhang"
    if not base.lower().endswith(".pdf"):
        base += ".pdf"
    return base[-120:]


def remove_attachment(db: Session, c: Circular, attachment_id: uuid.UUID, actor: Actor) -> None:
    _draft(c)
    att = db.get(CircularAttachment, attachment_id)
    if att is None or att.circular_id != c.id:
        raise not_found()
    db.delete(att)
    db.flush()
    audit.record(db, "circular.attachment.removed", actor, object_type="circular", object_id=c.id,
                 details={"filename": att.filename})  # fmt: skip


def attachments(db: Session, circular_id: uuid.UUID) -> list[CircularAttachment]:
    return list(
        db.scalars(
            select(CircularAttachment)
            .where(CircularAttachment.circular_id == circular_id)
            .order_by(CircularAttachment.position)
        )
    )


# ---------------------------------------------------------------------------------------------- Testmail, Versand


def _rendered(c: Circular, subject: str, body: str) -> Rendered:
    return Rendered(subject=subject[:300], body=body, template_key="rundschreiben", template_version=c.version)


def send_test(db: Session, c: Circular, actor: Actor) -> str:
    _draft(c)
    if issues := problems(c):
        raise bad_request("Testmail nicht möglich: " + " ".join(issues), code="not_ready")
    user = db.get(User, actor.user_id) if actor.user_id else None
    address = delivery.valid_email(user.email if user else None)
    if address is None:
        raise bad_request("Für Ihr Benutzerkonto ist keine gültige E-Mail-Adresse hinterlegt.", code="no_email_address")
    if not delivery.smtp_ready(db):
        raise bad_request("Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail).", code="smtp_not_ready")
    pv = preview(db, c)
    subject, body = pv.subject, pv.body
    outbox.enqueue(
        db,
        idempotency_key=f"circular-test:{c.id}:{uuid.uuid4()}",
        to_address=address,
        rendered=_rendered(c, f"[Test] {subject}", body),
        audience="intern",
        related=("circular", str(c.id)),
        recipient_user_id=actor.user_id,
        created_by_user_id=actor.user_id,
        shared_attachments=tuple(a.id for a in attachments(db, c.id)),
    )
    c.test_sent_at = utcnow()
    db.flush()
    audit.record(db, "circular.test_sent", actor, object_type="circular", object_id=c.id)
    return address


#: Sperre für die Vergabe der Rundschreiben-Nummer (gleichzeitiger Versand)
CIRCULAR_NUMBER_LOCK = 740_7400


def _next_number(db: Session, year: int) -> str:
    prefix = f"RS-{year}-"
    db.execute(select(func.pg_advisory_xact_lock(CIRCULAR_NUMBER_LOCK)))
    last = db.scalar(select(func.max(Circular.number)).where(Circular.number.like(f"{prefix}%")))
    seq = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{seq:04d}"


def send(db: Session, c: Circular, version: int, confirm_count: int, actor: Actor) -> Circular:
    _draft(c)
    if c.version != version:
        raise conflict()
    if issues := problems(c):
        raise bad_request("Versand nicht möglich: " + " ".join(issues), code="not_ready")
    today = berlin_today()
    planned = plan(db, c, today)
    reached = [p for p in planned if p.channel != "skipped"]
    if not reached:
        raise bad_request("Das Rundschreiben erreicht niemanden.", code="no_recipients")
    if confirm_count != len(reached):
        raise bad_request(
            f"Die Empfängerzahl hat sich geändert: jetzt {len(reached)} statt {confirm_count}. Bitte die Vorschau "
            "erneut prüfen.",
            code="count_changed",
        )
    if any(p.channel == "email" for p in reached) and not delivery.smtp_ready(db):
        raise bad_request("Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail).", code="smtp_not_ready")
    org = organization.get_organization(db)
    contrib = _contributions(db, [p.contact.id for p in reached], today)
    shared = tuple(a.id for a in attachments(db, c.id))
    c.number = _next_number(db, today.year)
    c.status, c.sent_at, c.sent_by, c.updated_by = "sent", utcnow(), actor.user_id, actor.user_id
    c.email_count = sum(1 for p in planned if p.channel == "email")
    c.post_count = sum(1 for p in planned if p.channel == "post")
    c.skipped_count = sum(1 for p in planned if p.channel == "skipped")
    if c.distribution_list_id is not None:
        dl = db.get(DistributionList, c.distribution_list_id)
        c.filter = dict(dl.filter) if dl else c.filter
    for pos, p in enumerate(planned):
        x = p.contact
        values = values_for(x, c.greeting, org.name, contrib.get(x.id)) if p.channel != "skipped" else {}
        rec = CircularRecipient(
            circular_id=c.id,
            contact_id=x.id,
            position=pos,
            channel=p.channel,
            skip_reason=p.reason,
            name=msvc_name(x),
            number=x.number,
            to_address=p.email,
            address=billing._address(x) if p.channel == "post" else {},
            values=values,
        )
        db.add(rec)
        if p.channel == "email":
            assert p.email is not None
            subject, body = mail_text(c, values)
            rec.email_message_id = outbox.enqueue(
                db,
                idempotency_key=f"circular:{c.id}:{x.id}",
                to_address=p.email,
                rendered=_rendered(c, subject, body),
                audience="extern",
                related=("circular", str(c.id)),
                created_by_user_id=actor.user_id,
                shared_attachments=shared,
            )
        if p.channel != "skipped":
            db.add(
                MemberStatusHistory(
                    contact_id=x.id,
                    changed_by=actor.user_id,
                    field=HISTORY_FIELD,
                    new_value=f"{c.number} {c.subject}"[:500],
                    reason=f"Rundschreiben per {CHANNEL_LABELS[p.channel]}",
                )
            )
    db.flush()
    audit.record(
        db, "circular.sent", actor, object_type="circular", object_id=c.id,
        details={"number": c.number, "kind": c.kind, "email": c.email_count, "post": c.post_count,
                 "skipped": c.skipped_count, "attachments": len(shared)},
    )  # fmt: skip
    return c


def recipients(db: Session, circular_id: uuid.UUID) -> list[tuple[CircularRecipient, str | None]]:
    rows = db.execute(
        select(CircularRecipient, EmailMessage.status)
        .outerjoin(EmailMessage, EmailMessage.id == CircularRecipient.email_message_id)
        .where(CircularRecipient.circular_id == circular_id)
        .order_by(CircularRecipient.position)
    ).all()
    return [(r, s) for r, s in rows]


DELIVERY_LABELS = {
    "ausstehend": "wird versendet",
    "wird_gesendet": "wird versendet",
    "an_smtp_uebergeben": "versendet",
    "fehlgeschlagen": "fehlgeschlagen",
    "abgebrochen": "abgebrochen",
}


def delivery_state(r: CircularRecipient, message_status: str | None, printed: bool) -> str:
    if r.channel == "skipped":
        return f"nicht versendet: {r.skip_reason}"
    if r.channel == "post":
        return "Brief gedruckt" if printed else "Brief zu drucken"
    return DELIVERY_LABELS.get(message_status or "", "E-Mail gelöscht" if message_status is None else message_status)


# --------------------------------------------------------------------------------------------- Serienbrief


def _letter(c: Circular, r: CircularRecipient, issuer: dict[str, Any], letter_date: date) -> document_pdf.DocumentData:
    layout, _ = document_pdf._layout_of(issuer.get("layout"))
    info = [("Datum", format_date(letter_date))]
    if r.number:
        info.append(("Mitgliedsnummer", r.number))
    return document_pdf.DocumentData(
        title="",
        number="",
        issue_date=letter_date,
        recipient=dict(r.address),
        issuer=issuer,
        layout=layout,
        info=info,
        subject=dom.render(c.subject, r.values),
        intro=dom.render(c.body, r.values),
        letter_only=True,
    )


def letters_pdf(db: Session, c: Circular) -> bytes:
    """Alle Briefe eines versendeten Rundschreibens auf dem Briefpapier, die Anhänge hinter jedem Brief; jeder Brief
    beginnt für den Duplexdruck auf einem neuen Blatt."""
    if c.status != "sent" or c.purged_at is not None:
        raise bad_request("Serienbriefe gibt es nur für versendete Rundschreiben.")
    posts = [r for r, _ in recipients(db, c.id) if r.channel == "post"]
    if not posts:
        raise bad_request("Dieses Rundschreiben hat keine Empfänger per Brief.")
    org = organization.get_organization(db)
    issuer = {**billing.issuer_snapshot(org), "layout": layout_snapshot(db)}
    _, letterhead_id = document_pdf._layout_of(issuer.get("layout"))
    letterhead = document_pdf._letterhead_bytes(db, letterhead_id)
    sent_on = to_berlin(c.sent_at).date() if c.sent_at else berlin_today()
    extra = [PdfReader(io.BytesIO(a.content)) for a in attachments(db, c.id)]
    writer = PdfWriter()
    for r in posts:
        reader = PdfReader(io.BytesIO(document_pdf.render(_letter(c, r, issuer, sent_on), letterhead)))
        pages = list(reader.pages) + [p for att in extra for p in att.pages]
        for page in pages:
            writer.add_page(page)
        if len(pages) % 2:
            writer.add_blank_page()
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def mark_printed(db: Session, c: Circular, actor: Actor) -> None:
    if c.status != "sent" or c.post_count == 0:
        raise bad_request("Dieses Rundschreiben hat keine Empfänger per Brief.")
    c.printed_at, c.printed_by = utcnow(), actor.user_id
    db.flush()
    audit.record(db, "circular.printed", actor, object_type="circular", object_id=c.id)


# ---------------------------------------------------------------------------------- Löschkonzept (G-8, OE-15)

#: Rundschreiben werden 3 Jahre nach Ende des Versandjahres zur Löschung vorgeschlagen
CIRCULAR_YEARS = 3


def due_on(c: Circular) -> date:
    assert c.sent_at is not None
    return date(to_berlin(c.sent_at).year + CIRCULAR_YEARS + 1, 1, 1)


def purge(db: Session, c: Circular) -> dict[str, int]:
    """Text, Anhänge, Empfänger, E-Mails und Einträge in der Kontakthistorie löschen; Betreff, Art, Nummer,
    Versanddatum und Anzahlen bleiben."""
    result = {
        "recipients": int(getattr(db.execute(delete(CircularRecipient).where(CircularRecipient.circular_id == c.id)),
                                  "rowcount", 0) or 0),
        "emails": int(getattr(db.execute(delete(EmailMessage).where(EmailMessage.related_type == "circular",
                                                                    EmailMessage.related_id == str(c.id))),
                              "rowcount", 0) or 0),
        "attachments": int(getattr(db.execute(delete(CircularAttachment).where(CircularAttachment.circular_id == c.id)),
                                   "rowcount", 0) or 0),
        "history": int(getattr(db.execute(delete(MemberStatusHistory).where(
            MemberStatusHistory.field == HISTORY_FIELD, MemberStatusHistory.new_value.like(f"{c.number} %"))),
            "rowcount", 0) or 0),
    }  # fmt: skip
    c.body, c.filter, c.added_ids, c.removed_ids, c.purged_at = "", {}, [], [], utcnow()
    db.flush()
    return {k: v for k, v in result.items() if v}


def anonymize_recipients(db: Session, contact_id: uuid.UUID) -> int:
    """Beim Anonymisieren eines Kontakts: Name, Adressen und Werte in den Empfängerlisten leeren."""
    res = db.execute(
        update(CircularRecipient)
        .where(CircularRecipient.contact_id == contact_id)
        .values(contact_id=None, name="Anonymisiert", to_address=None, address={}, values={})
    )
    return int(getattr(res, "rowcount", 0) or 0)
