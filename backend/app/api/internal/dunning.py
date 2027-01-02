"""Mahnwesen (Phase 0.7.1, V-B-07, Entscheidungen C-1 bis C-8): Vorschläge, Entwürfe, Freigabe, PDF, Versand.

Rechte der Rechnungen (C-7), keine neuen: ``billing.prepare`` (Vorschläge ansehen, Entwürfe erzeugen und verwerfen),
``billing.approve`` (freigeben; Vier-Augen-Schalter B-11), ``invoices.send`` (versenden, Druckliste),
``billing.settings`` (Stufen, Fristen, Gebühren und Texte). Die Stundung liegt bei den offenen Posten
(``receivables.manage``, siehe ``finance.py``).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.db.session import get_db
from app.domain import dunning as dom
from app.models import Contact, DunningDelivery, DunningLetter, RevenueItem, User
from app.services import billing, delivery
from app.services import dunning as svc

router = APIRouter(prefix="/finance/dunning", tags=["Finanzen"])
_PREPARE, _APPROVE, _SEND, _SETTINGS = "billing.prepare", "billing.approve", "invoices.send", "billing.settings"
_prepare = require_object_permission(_PREPARE)
_approve = require_object_permission(_APPROVE)
_send = require_object_permission(_SEND)
_settings = require_object_permission(_SETTINGS)
_work = require_any_object_permission(_PREPARE, _APPROVE)
_any = require_any_object_permission(_PREPARE, _APPROVE, _SEND, _SETTINGS)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict() from exc


def _user(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


def _name(c: Contact | None) -> str:
    if c is None:
        return ""
    return svc._person_name(c)


def _held_perm(principal: Principal) -> str:
    for p in (_PREPARE, _APPROVE, _SEND, _SETTINGS):
        if principal.holds(p):
            return p
    return _PREPARE


def _pdf(content: bytes, name: str, inline: bool = True) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ------------------------------------------------------------------------------------------------ Meta


class FreshnessOut(BaseModel):
    has_bank_accounts: bool
    last_at: datetime | None
    stale: bool
    stale_days: int


class DunningMeta(BaseModel):
    can_prepare: bool
    can_approve: bool
    can_send: bool
    can_settings: bool
    four_eyes: bool
    level_labels: dict[int, str]
    status_labels: dict[str, str]
    delivery_labels: dict[str, str]
    freshness: FreshnessOut
    draft_count: int
    unsent_count: int
    print_open_count: int


def _freshness(f: svc.Freshness) -> FreshnessOut:
    return FreshnessOut(has_bank_accounts=f.has_bank_accounts, last_at=f.last_at, stale=f.stale,
                        stale_days=dom.STALE_DAYS)  # fmt: skip


@router.get("/meta", response_model=DunningMeta)
def meta(principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> DunningMeta:
    return DunningMeta(
        can_prepare=principal.holds(_PREPARE),
        can_approve=principal.holds(_APPROVE),
        can_send=principal.holds(_SEND),
        can_settings=principal.holds(_SETTINGS),
        four_eyes=billing.get_settings(db).four_eyes,
        level_labels=dom.LEVEL_LABELS,
        status_labels=svc.STATUS_LABELS,
        delivery_labels=svc.DELIVERY_LABELS,
        freshness=_freshness(svc.freshness(db)),
        draft_count=len(svc.list_letters(db, "draft")),
        unsent_count=len(svc.unsent_letters(db)),
        print_open_count=len(svc.print_list(db)),
    )


# ------------------------------------------------------------------------------------------------ Vorschläge


class AssessmentOut(BaseModel):
    invoice_id: uuid.UUID
    number: str
    payer_id: uuid.UUID
    payer_name: str
    total: Decimal
    open_amount: Decimal
    due_date: date | None
    level: int
    level_label: str | None
    next_level: int | None
    next_label: str | None
    anchor: date | None
    eligible_on: date | None
    blocked: str | None


class ProposalOut(BaseModel):
    payer_id: uuid.UUID
    payer_name: str
    member_number: str | None
    email: str | None
    level: int
    level_label: str
    total: Decimal
    fee: Decimal
    invoices: list[AssessmentOut]
    held: list[AssessmentOut]


class ProposalsOut(BaseModel):
    ready: list[ProposalOut]
    small: list[ProposalOut]
    held: list[AssessmentOut]
    min_amount: Decimal
    freshness: FreshnessOut


def _assessment(a: dom.Assessment, contacts: dict[uuid.UUID, Contact]) -> AssessmentOut:
    inv = a.invoice
    return AssessmentOut(
        invoice_id=inv.id,
        number=inv.number,
        payer_id=inv.payer_id,
        payer_name=_name(contacts.get(inv.payer_id)),
        total=inv.total,
        open_amount=inv.open_amount,
        due_date=inv.due_date,
        level=inv.level,
        level_label=dom.LEVEL_LABELS.get(inv.level),
        next_level=a.next_level,
        next_label=dom.LEVEL_LABELS.get(a.next_level) if a.next_level else None,
        anchor=a.anchor,
        eligible_on=a.eligible_on,
        blocked=a.blocked,
    )


def _proposal(p: dom.Proposal, ov: svc.Overview) -> ProposalOut:
    c = ov.contacts.get(p.payer_id)
    return ProposalOut(
        payer_id=p.payer_id,
        payer_name=_name(c),
        member_number=c.number if c else None,
        email=delivery.valid_email(c.email) if c else None,
        level=p.level,
        level_label=dom.LEVEL_LABELS[p.level],
        total=p.total,
        fee=ov.settings.fee(p.level),
        invoices=[_assessment(a, ov.contacts) for a in p.due],
        held=[_assessment(a, ov.contacts) for a in p.held],
    )


@router.get("/proposals", response_model=ProposalsOut)
def proposals(principal: Principal = Depends(_work), db: Session = Depends(get_db)) -> ProposalsOut:
    ov = svc.overview(db)
    return ProposalsOut(
        ready=[_proposal(p, ov) for p in ov.ready],
        small=[_proposal(p, ov) for p in ov.small],
        held=[_assessment(a, ov.contacts) for a in ov.held],
        min_amount=ov.settings.min_amount,
        freshness=_freshness(ov.freshness),
    )


# ------------------------------------------------------------------------------------------------ Schreiben


class ItemOut(BaseModel):
    invoice_id: uuid.UUID
    invoice_number: str
    invoice_date: date
    due_date: date
    level: int
    level_label: str
    total: Decimal
    open_amount: Decimal


class DeliveryOut(BaseModel):
    id: uuid.UUID
    sequence: int
    channel: str
    status: str
    status_label: str
    to_address: str | None
    reason: str | None
    message_status: str | None
    requested_at: datetime
    requested_by: str | None
    printed_at: datetime | None


class LetterBrief(BaseModel):
    id: uuid.UUID
    status: str
    status_label: str
    level: int
    level_label: str
    number: str | None
    contact_id: uuid.UUID | None
    contact_name: str
    member_number: str | None
    total: Decimal
    fee: Decimal
    invoice_count: int
    letter_date: date | None
    deadline: date | None
    created_at: datetime
    created_by: str | None
    released_at: datetime | None
    released_by: str | None
    delivery_state: str | None
    version: int


class LetterDetail(LetterBrief):
    items: list[ItemOut]
    deliveries: list[DeliveryOut]
    approval_blocked: bool
    stale_confirmed: bool
    discard_reason: str | None
    fee_invoice_id: uuid.UUID | None
    subject: str | None


def _delivery_out(d: DunningDelivery, message_status: str | None, db: Session) -> DeliveryOut:
    return DeliveryOut(
        id=d.id, sequence=d.sequence, channel=d.channel, status=d.status, status_label=svc.DELIVERY_LABELS[d.status],
        to_address=d.to_address, reason=d.reason, message_status=message_status, requested_at=d.requested_at,
        requested_by=_user(db, d.requested_by), printed_at=d.printed_at,
    )  # fmt: skip


def _brief(db: Session, letter: DunningLetter, contact: Contact | None = None, count: int | None = None) -> LetterBrief:
    contact = contact or (db.get(Contact, letter.contact_id) if letter.contact_id else None)
    dels = svc.deliveries_of(db, [letter.id])[letter.id]
    counted = [d for d in dels if d.status != "withdrawn"]
    return LetterBrief(
        id=letter.id,
        status=letter.status,
        status_label=svc.STATUS_LABELS[letter.status],
        level=letter.level,
        level_label=dom.LEVEL_LABELS[letter.level],
        number=letter.number,
        contact_id=letter.contact_id,
        contact_name=_name(contact),
        member_number=contact.number if contact else None,
        total=letter.total,
        fee=letter.fee,
        invoice_count=count if count is not None else len(svc.items_of(db, letter.id)),
        letter_date=letter.letter_date,
        deadline=letter.deadline,
        created_at=letter.created_at,
        created_by=_user(db, letter.created_by),
        released_at=letter.released_at,
        released_by=_user(db, letter.released_by),
        delivery_state=svc.DELIVERY_LABELS[counted[-1].status] if counted else None,
        version=letter.version,
    )


def _detail(db: Session, letter: DunningLetter, principal: Principal) -> LetterDetail:
    items = svc.items_of(db, letter.id)
    dels = svc.deliveries_of(db, [letter.id])[letter.id]
    states = svc.message_states(db, dels)
    base = _brief(db, letter, count=len(items))
    return LetterDetail(
        **base.model_dump(),
        items=[
            ItemOut(
                invoice_id=i.invoice_id,
                invoice_number=i.invoice_number,
                invoice_date=i.invoice_date,
                due_date=i.due_date,
                level=i.level,
                level_label=dom.LEVEL_LABELS[i.level],
                total=i.total,
                open_amount=i.open_amount,
            )  # fmt: skip
            for i in items
        ],
        deliveries=[_delivery_out(d, states.get(d.email_message_id) if d.email_message_id else None, db) for d in dels],
        approval_blocked=svc.approval_blocked(db, letter, principal.actor.user_id),
        stale_confirmed=letter.stale_confirmed,
        discard_reason=letter.discard_reason,
        fee_invoice_id=letter.fee_invoice_id,
        subject=(letter.text_snapshot or {}).get("subject"),
    )


def _letter(db: Session, principal: Principal, perm: str, letter_id: uuid.UUID, lock: bool = False) -> DunningLetter:
    letter = visible_or_404(principal, perm, db.get(DunningLetter, letter_id))
    return svc.get_letter(db, letter_id, lock=True) if lock else letter


@router.post("/drafts", response_model=list[LetterBrief], status_code=201)
def create_drafts(
    body: svc.DraftsIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> list[LetterBrief]:
    letters = svc.create_drafts(db, body, principal.actor)
    _commit(db)
    return [_brief(db, x) for x in letters]


@router.get("/letters", response_model=list[LetterBrief])
def list_letters(
    status: Literal["draft", "released", "discarded", "all"] = Query(default="draft"),
    contact_id: uuid.UUID | None = Query(default=None),
    principal: Principal = Depends(_any),
    db: Session = Depends(get_db),
) -> list[LetterBrief]:
    return [_brief(db, x) for x in svc.list_letters(db, status, contact_id)]


@router.get("/letters/{letter_id}", response_model=LetterDetail)
def get_letter(
    letter_id: uuid.UUID, principal: Principal = Depends(_any), db: Session = Depends(get_db)
) -> LetterDetail:
    return _detail(db, _letter(db, principal, _held_perm(principal), letter_id), principal)


@router.get("/letters/{letter_id}/pdf")
def letter_pdf(letter_id: uuid.UUID, principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> Response:
    letter = _letter(db, principal, _held_perm(principal), letter_id)
    return _pdf(svc.pdf_of(db, letter), svc.filename(letter))


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


class DiscardIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)


@router.post("/letters/{letter_id}/discard", response_model=LetterDetail)
def discard(
    letter_id: uuid.UUID, body: DiscardIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> LetterDetail:
    letter = _letter(db, principal, _PREPARE, letter_id, lock=True)
    svc.discard(db, letter, body.version, body.reason, principal.actor)
    _commit(db)
    return _detail(db, letter, principal)


@router.post("/letters/{letter_id}/release", response_model=LetterDetail)
def release(
    letter_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> LetterDetail:
    letter = _letter(db, principal, _APPROVE, letter_id, lock=True)
    svc.release(db, letter, body.version, principal.actor)
    _commit(db)
    return _detail(db, letter, principal)


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: None = automatisch (E-Mail, sonst Druckliste)
    channel: Literal["email", "print"] | None = None
    resend: bool = False


@router.post("/letters/{letter_id}/send", response_model=LetterDetail)
def send(
    letter_id: uuid.UUID, body: SendIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)
) -> LetterDetail:
    letter = _letter(db, principal, _SEND, letter_id)
    svc.send(db, letter, principal.actor, channel=body.channel, resend=body.resend)
    _commit(db)
    return _detail(db, letter, principal)


class SendAllOut(BaseModel):
    email: int
    print: int


@router.post("/send-unsent", response_model=SendAllOut)
def send_unsent(principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> SendAllOut:
    """Alle freigegebenen, noch nicht versendeten Schreiben versenden (E-Mail, sonst Druckliste)."""
    counts = {"email": 0, "print": 0}
    for letter in svc.unsent_letters(db):
        d = svc.send(db, letter, principal.actor)
        counts[d.channel] += 1
    _commit(db)
    return SendAllOut(**counts)


class PrintEntry(BaseModel):
    delivery_id: uuid.UUID
    letter_id: uuid.UUID
    number: str | None
    level_label: str
    contact_name: str
    total: Decimal
    reason: str | None
    requested_at: datetime


@router.get("/print-list", response_model=list[PrintEntry])
def print_list(principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> list[PrintEntry]:
    out = []
    for d in svc.print_list(db):
        letter = db.get(DunningLetter, d.letter_id)
        assert letter is not None
        out.append(
            PrintEntry(
                delivery_id=d.id,
                letter_id=letter.id,
                number=letter.number,
                level_label=dom.LEVEL_LABELS[letter.level],
                contact_name=_name(db.get(Contact, letter.contact_id) if letter.contact_id else None),
                total=letter.total,
                reason=d.reason,
                requested_at=d.requested_at,
            )  # fmt: skip
        )
    return out


@router.get("/print-list/pdf")
def print_list_pdf(
    ids: list[uuid.UUID] = Query(default=[], max_length=500),
    principal: Principal = Depends(_send),
    db: Session = Depends(get_db),
) -> Response:
    entries = svc.print_list(db)
    if ids:
        wanted = set(ids)
        entries = [d for d in entries if d.id in wanted]
    if not entries:
        raise bad_request("Auf der Druckliste steht nichts.")
    return _pdf(svc.combined_pdf(db, entries), "Druckliste-Mahnungen.pdf", inline=False)


class IdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class CountOut(BaseModel):
    count: int


@router.post("/print-list/printed", response_model=CountOut)
def mark_printed(body: IdsIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> CountOut:
    n = svc.mark_printed(db, body.ids, principal.actor)
    _commit(db)
    return CountOut(count=n)


@router.post("/deliveries/{delivery_id}/withdraw", response_model=CountOut)
def withdraw(delivery_id: uuid.UUID, principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> CountOut:
    svc.withdraw(db, delivery_id, principal.actor)
    _commit(db)
    return CountOut(count=1)


# ------------------------------------------------------------------------------------------------ Einstellungen


class RevenueChoice(BaseModel):
    id: uuid.UUID
    name: str
    active: bool


class SettingsOut(svc.DunningSettings):
    version: int
    placeholders: dict[str, str]
    sample_values: dict[str, str]
    revenue_items: list[RevenueChoice]


@router.get("/settings", response_model=SettingsOut)
def get_settings(principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> SettingsOut:
    from sqlalchemy import select

    cfg = svc.get_settings(db)
    items = db.scalars(select(RevenueItem).order_by(RevenueItem.name))
    return SettingsOut(
        **cfg.model_dump(),
        version=svc.settings_version(db),
        placeholders=dom.PLACEHOLDERS,
        sample_values=dom.SAMPLE_VALUES,
        revenue_items=[RevenueChoice(id=i.id, name=i.name, active=i.active) for i in items],
    )


@router.put("/settings", response_model=SettingsOut)
def save_settings(
    body: svc.DunningSettingsIn, principal: Principal = Depends(_settings), db: Session = Depends(get_db)
) -> SettingsOut:
    svc.save_settings(db, body, principal.actor)
    _commit(db)
    return get_settings(principal, db)
