"""Rundschreiben und Verteiler (Phase 0.7.4, V-M-05, Entscheidungen G-1 bis G-8).

Recht ``members.communicate`` für alles auf dieser Seite (G-4). Die Kommunikationsangaben am Kontakt (Weg,
Einwilligung in Newsletter) ändert, wer ``members.write`` hat; der Endpunkt dafür liegt hier, damit die Regeln an
einer Stelle stehen.
"""

import uuid
from datetime import date, datetime
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.domain import circulars as dom
from app.models import Circular, CircularRecipient, Contact, DistributionList, User
from app.services import audit
from app.services import circulars as svc
from app.services import members as msvc

router = APIRouter(tags=["Rundschreiben"])
_PERM = "members.communicate"
_comm = require_object_permission(_PERM)
_write = require_object_permission("members.write")
_read = require_object_permission("members.read")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Die Angaben wurden inzwischen geändert. Bitte neu laden.") from exc


def _user(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


# ------------------------------------------------------------------------------------- Kommunikationsangaben


class CommunicationOut(BaseModel):
    version: int
    circular_preference: str
    newsletter_consent_on: date | None
    newsletter_consent_source: str | None
    newsletter_withdrawn_on: date | None
    newsletter_consent_valid: bool
    #: Rundschreiben an diesen Kontakt (neueste zuerst), nur mit members.communicate
    circulars: list["ContactCircularOut"] = Field(default_factory=list)


class ContactCircularOut(BaseModel):
    circular_id: uuid.UUID
    number: str | None
    subject: str
    kind: str
    sent_at: datetime | None
    channel: str
    state: str


def _communication(db: Session, principal: Principal, c: Contact) -> CommunicationOut:
    items: list[ContactCircularOut] = []
    if principal.holds(_PERM):
        rows = db.execute(
            select(CircularRecipient, Circular)
            .join(Circular, Circular.id == CircularRecipient.circular_id)
            .where(CircularRecipient.contact_id == c.id)
            .order_by(Circular.sent_at.desc())
            .limit(100)
        ).all()
        for r, circ in rows:
            items.append(
                ContactCircularOut(
                    circular_id=circ.id, number=circ.number, subject=circ.subject, kind=circ.kind,
                    sent_at=circ.sent_at, channel=r.channel,
                    state=svc.CHANNEL_LABELS[r.channel] + (f" ({r.skip_reason})" if r.skip_reason else ""),
                )
            )  # fmt: skip
    return CommunicationOut(
        version=c.version,
        circular_preference=c.circular_preference,
        newsletter_consent_on=c.newsletter_consent_on,
        newsletter_consent_source=c.newsletter_consent_source,
        newsletter_withdrawn_on=c.newsletter_withdrawn_on,
        newsletter_consent_valid=dom.consent_valid(c.newsletter_consent_on, c.newsletter_withdrawn_on),
        circulars=items,
    )


@router.get("/members/{contact_id}/communication", response_model=CommunicationOut)
def read_communication(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> CommunicationOut:
    c = visible_or_404(principal, "members.read", msvc.get_contact(db, contact_id))
    return _communication(db, principal, c)


@router.put("/members/{contact_id}/communication", response_model=CommunicationOut)
def update_communication(
    contact_id: uuid.UUID,
    body: svc.CommunicationIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> CommunicationOut:
    c = visible_or_404(principal, "members.write", msvc.get_contact(db, contact_id, for_update=True))
    svc.update_communication(db, c, body, principal.actor)
    _commit(db)
    db.refresh(c)
    return _communication(db, principal, c)


# ----------------------------------------------------------------------------------------------- Verteiler


class DistributionListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version: int
    name: str
    description: str | None
    filter: dict[str, list[str]]
    count: int | None = None
    updated_at: datetime
    updated_by_name: str | None = None


def _list_out(db: Session, dl: DistributionList, *, count: bool = True) -> DistributionListOut:
    out = DistributionListOut.model_validate(dl)
    out.updated_by_name = _user(db, dl.updated_by)
    if count:
        _, out.count = msvc.list_contacts(db, svc.to_list_filter(dl.filter or {}), limit=0)
    return out


@router.get("/circulars/lists", response_model=list[DistributionListOut])
def lists(principal: Principal = Depends(_comm), db: Session = Depends(get_db)) -> list[DistributionListOut]:
    rows = db.scalars(select(DistributionList).order_by(func.lower(DistributionList.name)))
    return [_list_out(db, dl) for dl in rows]


@router.post("/circulars/lists", response_model=DistributionListOut, status_code=201)
def create_list(
    body: svc.DistributionListIn, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> DistributionListOut:
    dl = svc.save_list(db, None, body, principal.actor)
    _commit(db)
    return _list_out(db, dl)


@router.put("/circulars/lists/{list_id}", response_model=DistributionListOut)
def update_list(
    list_id: uuid.UUID, body: svc.DistributionListIn, principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> DistributionListOut:  # fmt: skip
    dl = svc.save_list(db, svc.get_list(db, list_id), body, principal.actor)
    _commit(db)
    return _list_out(db, dl)


@router.delete("/circulars/lists/{list_id}", status_code=204)
def delete_list(list_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)) -> Response:
    svc.delete_list(db, svc.get_list(db, list_id), principal.actor)
    _commit(db)
    return Response(status_code=204)


# --------------------------------------------------------------------------------------------- Rundschreiben


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    filename: str
    size: int


class CircularListItem(BaseModel):
    id: uuid.UUID
    number: str | None
    status: str
    kind: str
    subject: str
    created_at: datetime
    sent_at: datetime | None
    sent_by_name: str | None
    email_count: int
    post_count: int
    skipped_count: int
    printed_at: datetime | None
    purged_at: datetime | None


class CircularOut(CircularListItem):
    version: int
    body: str
    greeting: str
    one_letter_per_household: bool
    distribution_list_id: uuid.UUID | None
    distribution_list_name: str | None
    filter: dict[str, list[str]]
    added: list["ContactRef"]
    removed: list["ContactRef"]
    attachments: list[AttachmentOut]
    test_sent_at: datetime | None
    discarded_at: datetime | None
    discard_reason: str | None
    created_by_name: str | None
    placeholders: dict[str, str] = Field(default_factory=lambda: dict(dom.PLACEHOLDERS))


class ContactRef(BaseModel):
    id: uuid.UUID
    name: str
    number: str | None


def _refs(db: Session, ids: list[uuid.UUID]) -> list[ContactRef]:
    if not ids:
        return []
    found = {c.id: c for c in db.scalars(select(Contact).where(Contact.id.in_(ids)))}
    return [
        ContactRef(id=i, name=svc.msvc_name(found[i]), number=found[i].number)
        if i in found
        else ContactRef(id=i, name="(gelöscht)", number=None)
        for i in ids
    ]


def _item(db: Session, c: Circular) -> dict[str, Any]:
    return {
        "id": c.id, "number": c.number, "status": c.status, "kind": c.kind, "subject": c.subject,
        "created_at": c.created_at, "sent_at": c.sent_at, "sent_by_name": _user(db, c.sent_by),
        "email_count": c.email_count, "post_count": c.post_count, "skipped_count": c.skipped_count,
        "printed_at": c.printed_at, "purged_at": c.purged_at,
    }  # fmt: skip


def _out(db: Session, c: Circular) -> CircularOut:
    return CircularOut(
        **_item(db, c),
        version=c.version,
        body=c.body,
        greeting=c.greeting,
        one_letter_per_household=c.one_letter_per_household,
        distribution_list_id=c.distribution_list_id,
        distribution_list_name=c.distribution_list_name,
        filter=dict(c.filter or {}),
        added=_refs(db, list(c.added_ids or [])),
        removed=_refs(db, list(c.removed_ids or [])),
        attachments=[AttachmentOut.model_validate(a) for a in svc.attachments(db, c.id)],
        test_sent_at=c.test_sent_at,
        discarded_at=c.discarded_at,
        discard_reason=c.discard_reason,
        created_by_name=_user(db, c.created_by),
    )


@router.get("/circulars", response_model=list[CircularListItem])
def list_circulars(
    status: str | None = Query(default=None, pattern="^(draft|sent|discarded)$"),
    principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> list[CircularListItem]:
    stmt = select(Circular).order_by(Circular.created_at.desc()).limit(500)
    if status:
        stmt = stmt.where(Circular.status == status)
    return [CircularListItem(**_item(db, c)) for c in db.scalars(stmt)]


@router.post("/circulars", response_model=CircularOut, status_code=201)
def create_circular(
    body: svc.CircularIn, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> CircularOut:
    c = svc.save_circular(db, None, body, principal.actor)
    _commit(db)
    return _out(db, c)


@router.get("/circulars/{circular_id}", response_model=CircularOut)
def read_circular(
    circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> CircularOut:
    return _out(db, svc.get_circular(db, circular_id))


@router.put("/circulars/{circular_id}", response_model=CircularOut)
def update_circular(
    circular_id: uuid.UUID,
    body: svc.CircularIn,
    principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> CircularOut:
    c = svc.save_circular(db, svc.get_circular(db, circular_id, for_update=True), body, principal.actor)
    _commit(db)
    return _out(db, c)


class DiscardIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    reason: str = Field(max_length=500)


@router.post("/circulars/{circular_id}/discard", response_model=CircularOut)
def discard_circular(
    circular_id: uuid.UUID, body: DiscardIn, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> CircularOut:
    c = svc.get_circular(db, circular_id, for_update=True)
    svc.discard(db, c, body.version, body.reason, principal.actor)
    _commit(db)
    return _out(db, c)


class PlannedOut(BaseModel):
    contact_id: uuid.UUID
    name: str
    number: str | None
    channel: str
    reason: str | None
    email: str | None


class PreviewOut(BaseModel):
    email_count: int
    post_count: int
    skipped_count: int
    recipients: list[PlannedOut]
    subject: str
    body: str
    sample_name: str | None
    problems: list[str]


@router.get("/circulars/{circular_id}/preview", response_model=PreviewOut)
def preview(circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)) -> PreviewOut:
    c = svc.get_circular(db, circular_id)
    if c.status != "draft":
        raise bad_request("Die Vorschau gibt es nur für Entwürfe.", code="not_draft")
    pv = svc.preview(db, c)
    return PreviewOut(
        email_count=pv.count("email"),
        post_count=pv.count("post"),
        skipped_count=pv.count("skipped"),
        recipients=[
            PlannedOut(
                contact_id=p.contact.id,
                name=svc.msvc_name(p.contact),
                number=p.contact.number,
                channel=p.channel,
                reason=p.reason,
                email=p.email,
            )  # fmt: skip
            for p in pv.planned
        ],
        subject=pv.subject,
        body=pv.body,
        sample_name=pv.sample_name,
        problems=pv.problems,
    )


@router.post("/circulars/{circular_id}/attachments", response_model=CircularOut, status_code=201)
async def add_attachment(
    circular_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> CircularOut:
    data = await file.read(svc.MAX_ATTACHMENT_BYTES + 1)
    c = svc.get_circular(db, circular_id, for_update=True)
    svc.add_attachment(db, c, data, file.filename or "Anhang.pdf", principal.actor)
    _commit(db)
    return _out(db, c)


@router.get("/circulars/{circular_id}/attachments/{attachment_id}")
def download_attachment(
    circular_id: uuid.UUID, attachment_id: uuid.UUID, principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> Response:  # fmt: skip
    att = next((a for a in svc.attachments(db, circular_id) if a.id == attachment_id), None)
    if att is None:
        raise not_found()
    return _pdf(att.content, att.filename, inline=True)


@router.delete("/circulars/{circular_id}/attachments/{attachment_id}", response_model=CircularOut)
def remove_attachment(
    circular_id: uuid.UUID,
    attachment_id: uuid.UUID,
    principal: Principal = Depends(_comm),
    db: Session = Depends(get_db),
) -> CircularOut:
    c = svc.get_circular(db, circular_id, for_update=True)
    svc.remove_attachment(db, c, attachment_id, principal.actor)
    _commit(db)
    return _out(db, c)


class TestOut(BaseModel):
    to_address: str


@router.post("/circulars/{circular_id}/test", response_model=TestOut)
def send_test(circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)) -> TestOut:
    c = svc.get_circular(db, circular_id, for_update=True)
    address = svc.send_test(db, c, principal.actor)
    _commit(db)
    return TestOut(to_address=address)


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    confirm_count: int = Field(ge=0)


@router.post("/circulars/{circular_id}/send", response_model=CircularOut)
def send(
    circular_id: uuid.UUID, body: SendIn, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> CircularOut:
    c = svc.get_circular(db, circular_id, for_update=True)
    svc.send(db, c, body.version, body.confirm_count, principal.actor)
    _commit(db)
    return _out(db, c)


class RecipientOut(BaseModel):
    contact_id: uuid.UUID | None
    name: str
    number: str | None
    channel: str
    to_address: str | None
    state: str


@router.get("/circulars/{circular_id}/recipients", response_model=list[RecipientOut])
def recipients(
    circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> list[RecipientOut]:
    c = svc.get_circular(db, circular_id)
    return [
        RecipientOut(
            contact_id=r.contact_id,
            name=r.name,
            number=r.number,
            channel=r.channel,
            to_address=r.to_address,
            state=svc.delivery_state(r, status, c.printed_at is not None),
        )  # fmt: skip
        for r, status in svc.recipients(db, c.id)
    ]


def _pdf(content: bytes, filename: str, *, inline: bool = False) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
        },
    )


@router.get("/circulars/{circular_id}/letters.pdf")
def letters(circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)) -> Response:
    c = svc.get_circular(db, circular_id)
    content = svc.letters_pdf(db, c)
    audit.record(db, "circular.letters_downloaded", principal.actor, object_type="circular", object_id=c.id,
                 details={"count": c.post_count})  # fmt: skip
    db.commit()
    return _pdf(content, f"serienbrief-{c.number}.pdf")


@router.post("/circulars/{circular_id}/printed", response_model=CircularOut)
def mark_printed(
    circular_id: uuid.UUID, principal: Principal = Depends(_comm), db: Session = Depends(get_db)
) -> CircularOut:
    c = svc.get_circular(db, circular_id, for_update=True)
    svc.mark_printed(db, c, principal.actor)
    _commit(db)
    return _out(db, c)
