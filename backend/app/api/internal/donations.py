"""Spenden und Zuwendungsbestätigungen (Phase 0.7.3, V-S-01, Entscheidungen E-1 bis E-8).

Rechte (E-8): ``donations.manage`` – Zuwendungen ansehen, Spenden aus Umsätzen erfassen und stornieren, Entwürfe
erstellen und verwerfen; ``donations.confirm`` – freigeben, versenden, stornieren, Einstellungen. Ansehen mit
einem der beiden Rechte.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import donations as dom
from app.models import Contact, DonationReceipt, DonationReceiptDelivery, FinanceAccount, User
from app.services import billing, finance
from app.services import donations as svc
from app.services.organization import get_organization

router = APIRouter(prefix="/donations", tags=["Spenden"])
_MANAGE, _CONFIRM = "donations.manage", "donations.confirm"
_manage = require_object_permission(_MANAGE)
_confirm = require_object_permission(_CONFIRM)
_any = require_any_object_permission(_MANAGE, _CONFIRM)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Die Zuwendung wurde inzwischen anderweitig bestätigt. Bitte neu laden.") from exc


def _user(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


def _name(c: Contact | None) -> str:
    return billing._person_name(c) if c is not None else ""


def _held(principal: Principal) -> str:
    return _MANAGE if principal.holds(_MANAGE) else _CONFIRM


def _pdf(content: bytes, name: str, inline: bool = True) -> Response:
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ------------------------------------------------------------------------------------------------ Meta


class ExemptionOut(BaseModel):
    kind: str | None
    kind_label: str | None
    notice_date: date | None
    valid_until: date | None
    problems: list[str]


class DonationsMeta(BaseModel):
    can_manage: bool
    can_confirm: bool
    members_deductible: bool
    signature_mode: str
    exemption: ExemptionOut
    kind_labels: dict[str, str]
    status_labels: dict[str, str]
    delivery_labels: dict[str, str]
    default_year: int
    draft_count: int
    unsent_count: int
    print_open_count: int


@router.get("/meta", response_model=DonationsMeta)
def meta(principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> DonationsMeta:
    today = berlin_today()
    org = get_organization(db)
    check = dom.check_exemption(org.model_dump(), today)
    cfg = svc.get_settings(db)
    return DonationsMeta(
        can_manage=principal.holds(_MANAGE),
        can_confirm=principal.holds(_CONFIRM),
        members_deductible=cfg.members_deductible,
        signature_mode=cfg.signature_mode,
        exemption=ExemptionOut(
            kind=org.exemption_kind,
            kind_label=dom.EXEMPTION_LABELS.get(org.exemption_kind or ""),
            notice_date=org.exemption_notice_date,
            valid_until=check.valid_until,
            problems=check.problems,
        ),
        kind_labels=dom.KIND_LABELS,
        status_labels=svc.STATUS_LABELS,
        delivery_labels=svc.DELIVERY_LABELS,
        default_year=today.year - 1,
        draft_count=len(svc.list_receipts(db, status="draft")),
        unsent_count=len(svc.unsent_receipts(db)),
        print_open_count=len(svc.print_list(db)),
    )


# ------------------------------------------------------------------------------------------------ Zuwendungen


class ZuwendungOut(BaseModel):
    source: Literal["allocation", "donation"]
    id: uuid.UUID
    contact_id: uuid.UUID
    contact_name: str
    contact_number: str | None
    kind: str
    kind_label: str
    donation_date: date
    amount: Decimal
    label: str
    purpose: str | None
    invoice_id: uuid.UUID | None
    invoice_number: str | None
    receipt_id: uuid.UUID | None
    receipt_number: str | None
    receipt_status: str | None
    donation_version: int | None


@router.get("/zuwendungen", response_model=list[ZuwendungOut])
def list_zuwendungen(
    year: int = Query(ge=2000, le=2100),
    state: Literal["open", "confirmed", "all"] = Query(default="all"),
    contact_id: uuid.UUID | None = Query(default=None),
    principal: Principal = Depends(_any),
    db: Session = Depends(get_db),
) -> list[ZuwendungOut]:
    from app.models import Donation

    zs = svc.zuwendungen(db, year=year, contact_id=contact_id)
    if state == "open":
        zs = [z for z in zs if z.receipt_id is None]
    elif state == "confirmed":
        zs = [z for z in zs if z.receipt_status == "released"]
    contacts = {c.id: c for c in db.scalars(select(Contact).where(Contact.id.in_({z.contact_id for z in zs})))}
    versions = {
        d.id: d.version
        for d in db.scalars(select(Donation).where(Donation.id.in_([z.id for z in zs if z.source == "donation"])))
    }
    return [
        ZuwendungOut(
            source=z.source,
            id=z.id,
            contact_id=z.contact_id,
            contact_name=_name(contacts.get(z.contact_id)),
            contact_number=contacts[z.contact_id].number if z.contact_id in contacts else None,
            kind=z.kind,
            kind_label=dom.KIND_LABELS[z.kind],
            donation_date=z.donation_date,
            amount=z.amount,
            label=z.label,
            purpose=z.purpose,
            invoice_id=z.invoice_id,
            invoice_number=z.invoice_number,
            receipt_id=z.receipt_id,
            receipt_number=z.receipt_number,
            receipt_status=z.receipt_status,
            donation_version=versions.get(z.id),
        )
        for z in zs
    ]


class IncomingOut(BaseModel):
    id: uuid.UUID
    account_name: str
    booking_date: date
    amount: Decimal
    unallocated: Decimal
    counterparty_name: str | None
    purpose: str | None


@router.get("/incoming", response_model=list[IncomingOut])
def incoming(
    search: str | None = Query(default=None, max_length=100),
    principal: Principal = Depends(_manage),
    db: Session = Depends(get_db),
) -> list[IncomingOut]:
    """Zahlungseingänge und Kassen-Einnahmen mit freiem Rest – Auswahl beim Erfassen einer Spende (E-3)."""
    names = {a.id: a.name for a in db.scalars(select(FinanceAccount))}
    return [
        IncomingOut(
            id=tx.id,
            account_name=names.get(tx.account_id, ""),
            booking_date=tx.booking_date,
            amount=tx.amount,
            unallocated=rest,
            counterparty_name=tx.counterparty_name,
            purpose=tx.purpose,
        )
        for tx, rest in finance.open_incoming(db, search)
    ]


class ContactChoice(BaseModel):
    id: uuid.UUID
    number: str | None
    name: str
    city: str | None
    address_complete: bool


@router.get("/contacts", response_model=list[ContactChoice])
def contacts(
    q: str = Query(min_length=2, max_length=100), principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> list[ContactChoice]:
    return [
        ContactChoice(
            id=c.id, number=c.number, name=_name(c), city=c.city, address_complete=not svc.contact_problems(c)
        )  # fmt: skip
        for c in svc.search_contacts(db, q)
    ]


class DonationOut(BaseModel):
    id: uuid.UUID
    amount: Decimal
    donation_date: date
    status: str
    version: int


@router.post("/donations", response_model=DonationOut, status_code=201)
def create_donation(
    body: svc.DonationIn, principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> DonationOut:
    d = svc.create_donation(db, body, principal.actor)
    _commit(db)
    return DonationOut(id=d.id, amount=d.amount, donation_date=d.donation_date, status=d.status, version=d.version)


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


class ReasonIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)


@router.post("/donations/{donation_id}/cancel", response_model=DonationOut)
def cancel_donation(
    donation_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> DonationOut:
    d = svc.get_donation(db, donation_id, lock=True)
    svc.cancel_donation(db, d, body.version, body.reason, principal.actor)
    _commit(db)
    return DonationOut(id=d.id, amount=d.amount, donation_date=d.donation_date, status=d.status, version=d.version)


# ------------------------------------------------------------------------------------------------ Vorschläge


class ProposalOut(BaseModel):
    contact_id: uuid.UUID
    contact_name: str
    contact_number: str | None
    count: int
    total: Decimal
    problems: list[str]


@router.get("/proposals", response_model=list[ProposalOut])
def proposals(
    year: int = Query(ge=2000, le=2100), principal: Principal = Depends(_any), db: Session = Depends(get_db)
) -> list[ProposalOut]:
    return [
        ProposalOut(
            contact_id=p.contact.id,
            contact_name=_name(p.contact),
            contact_number=p.contact.number,
            count=len(p.items),
            total=p.total,
            problems=p.problems,
        )  # fmt: skip
        for p in svc.proposals(db, year)
    ]


# ------------------------------------------------------------------------------------------------ Bestätigungen


class ReceiptBrief(BaseModel):
    id: uuid.UUID
    kind: str
    year: int
    status: str
    status_label: str
    number: str | None
    receipt_date: date | None
    contact_id: uuid.UUID | None
    contact_name: str
    contact_number: str | None
    total: Decimal
    item_count: int
    signature_mode: str
    created_at: datetime
    created_by: str | None
    released_at: datetime | None
    released_by: str | None
    delivery_state: str | None
    has_issues: bool
    version: int


class ReceiptItemOut(BaseModel):
    position: int
    kind: str
    kind_label: str
    donation_date: date
    amount: Decimal
    label: str
    purpose: str | None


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


class ReceiptDetail(ReceiptBrief):
    items: list[ReceiptItemOut]
    deliveries: list[DeliveryOut]
    issues: list[str]
    release_problems: list[str]
    members_deductible: bool
    cancel_reason: str | None
    cancelled_at: datetime | None
    discard_reason: str | None


def _brief(db: Session, r: DonationReceipt) -> ReceiptBrief:
    contact = db.get(Contact, r.contact_id) if r.contact_id else None
    dels = [d for d in svc.deliveries_of(db, [r.id])[r.id] if d.status != "withdrawn"]
    return ReceiptBrief(
        id=r.id,
        kind=r.kind,
        year=r.year,
        status=r.status,
        status_label=svc.STATUS_LABELS[r.status],
        number=r.number,
        receipt_date=r.receipt_date,
        contact_id=r.contact_id,
        contact_name=_name(contact),
        contact_number=contact.number if contact else None,
        total=r.total,
        item_count=len(svc.items_of(db, r.id)),
        signature_mode=r.signature_mode,
        created_at=r.created_at,
        created_by=_user(db, r.created_by),
        released_at=r.released_at,
        released_by=_user(db, r.released_by),
        delivery_state=svc.DELIVERY_LABELS[dels[-1].status] if dels else None,
        has_issues=bool(svc.issues_of(db, r)) if r.status == "released" else False,
        version=r.version,
    )


def _detail(db: Session, r: DonationReceipt) -> ReceiptDetail:
    dels = svc.deliveries_of(db, [r.id])[r.id]
    states = svc.message_states(db, dels)
    return ReceiptDetail(
        **_brief(db, r).model_dump(),
        items=[
            ReceiptItemOut(
                position=i.position,
                kind=i.kind,
                kind_label=dom.KIND_LABELS[i.kind],
                donation_date=i.donation_date,
                amount=i.amount,
                label=i.label,
                purpose=i.purpose,
            )  # fmt: skip
            for i in svc.items_of(db, r.id)
        ],
        deliveries=[
            DeliveryOut(
                id=d.id,
                sequence=d.sequence,
                channel=d.channel,
                status=d.status,
                status_label=svc.DELIVERY_LABELS[d.status],
                to_address=d.to_address,
                reason=d.reason,
                message_status=states.get(d.email_message_id) if d.email_message_id else None,
                requested_at=d.requested_at,
                requested_by=_user(db, d.requested_by),
                printed_at=d.printed_at,
            )
            for d in dels
        ],
        issues=svc.issues_of(db, r) if r.status == "released" else [],
        release_problems=svc.release_problems(db, r) if r.status == "draft" else [],
        members_deductible=r.members_deductible,
        cancel_reason=r.cancel_reason,
        cancelled_at=r.cancelled_at,
        discard_reason=r.discard_reason,
    )


def _receipt(
    db: Session, principal: Principal, perm: str, receipt_id: uuid.UUID, lock: bool = False
) -> DonationReceipt:
    r = visible_or_404(principal, perm, db.get(DonationReceipt, receipt_id))
    return svc.get_receipt(db, receipt_id, lock=True) if lock else r


@router.post("/receipts/collective", response_model=list[ReceiptBrief], status_code=201)
def create_collective(
    body: svc.CollectiveIn, principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> list[ReceiptBrief]:
    receipts = svc.create_collective(db, body, principal.actor)
    _commit(db)
    return [_brief(db, r) for r in receipts]


@router.post("/receipts/single", response_model=ReceiptBrief, status_code=201)
def create_single(
    body: svc.SingleIn, principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> ReceiptBrief:
    r = svc.create_single(db, body, principal.actor)
    _commit(db)
    return _brief(db, r)


@router.get("/receipts", response_model=list[ReceiptBrief])
def list_receipts(
    status: Literal["draft", "released", "cancelled", "discarded", "all"] = Query(default="draft"),
    year: int | None = Query(default=None, ge=2000, le=2100),
    contact_id: uuid.UUID | None = Query(default=None),
    principal: Principal = Depends(_any),
    db: Session = Depends(get_db),
) -> list[ReceiptBrief]:
    rows = svc.list_receipts(db, status=None if status == "all" else status, year=year, contact_id=contact_id)
    return [_brief(db, r) for r in rows]


@router.get("/receipts/{receipt_id}", response_model=ReceiptDetail)
def get_receipt(
    receipt_id: uuid.UUID, principal: Principal = Depends(_any), db: Session = Depends(get_db)
) -> ReceiptDetail:
    return _detail(db, _receipt(db, principal, _held(principal), receipt_id))


@router.get("/receipts/{receipt_id}/pdf")
def receipt_pdf(receipt_id: uuid.UUID, principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> Response:
    r = _receipt(db, principal, _held(principal), receipt_id)
    return _pdf(svc.pdf_of(db, r), svc.filename(r))


@router.post("/receipts/{receipt_id}/discard", response_model=ReceiptDetail)
def discard(
    receipt_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> ReceiptDetail:
    r = _receipt(db, principal, _MANAGE, receipt_id, lock=True)
    svc.discard(db, r, body.version, body.reason, principal.actor)
    _commit(db)
    return _detail(db, r)


@router.post("/receipts/{receipt_id}/release", response_model=ReceiptDetail)
def release(
    receipt_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)
) -> ReceiptDetail:
    r = _receipt(db, principal, _CONFIRM, receipt_id, lock=True)
    svc.release(db, r, body.version, principal.actor)
    _commit(db)
    return _detail(db, r)


@router.post("/receipts/{receipt_id}/cancel", response_model=ReceiptDetail)
def cancel(
    receipt_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)
) -> ReceiptDetail:
    r = _receipt(db, principal, _CONFIRM, receipt_id, lock=True)
    svc.cancel(db, r, body.version, body.reason, principal.actor)
    _commit(db)
    return _detail(db, r)


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: None = automatisch (maschinell: E-Mail, sonst Druckliste; mit Unterschrift immer Druckliste)
    channel: Literal["email", "print"] | None = None
    resend: bool = False


@router.post("/receipts/{receipt_id}/send", response_model=ReceiptDetail)
def send(
    receipt_id: uuid.UUID, body: SendIn, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)
) -> ReceiptDetail:
    r = _receipt(db, principal, _CONFIRM, receipt_id)
    svc.send(db, r, principal.actor, channel=body.channel, resend=body.resend)
    _commit(db)
    return _detail(db, r)


class SendAllOut(BaseModel):
    email: int
    print: int


@router.post("/send-unsent", response_model=SendAllOut)
def send_unsent(principal: Principal = Depends(_confirm), db: Session = Depends(get_db)) -> SendAllOut:
    counts = {"email": 0, "print": 0}
    for r in svc.unsent_receipts(db):
        d = svc.send(db, r, principal.actor)
        counts[d.channel] += 1
    _commit(db)
    return SendAllOut(**counts)


class PrintEntry(BaseModel):
    delivery_id: uuid.UUID
    receipt_id: uuid.UUID
    number: str | None
    kind: str
    contact_name: str
    total: Decimal
    reason: str | None
    requested_at: datetime


@router.get("/print-list", response_model=list[PrintEntry])
def print_list(principal: Principal = Depends(_confirm), db: Session = Depends(get_db)) -> list[PrintEntry]:
    out = []
    for d in svc.print_list(db):
        r = db.get(DonationReceipt, d.receipt_id)
        assert r is not None
        out.append(
            PrintEntry(
                delivery_id=d.id,
                receipt_id=r.id,
                number=r.number,
                kind=r.kind,
                contact_name=_name(db.get(Contact, r.contact_id) if r.contact_id else None),
                total=r.total,
                reason=d.reason,
                requested_at=d.requested_at,
            )  # fmt: skip
        )
    return out


@router.get("/print-list/pdf")
def print_list_pdf(
    ids: list[uuid.UUID] = Query(default=[], max_length=500),
    principal: Principal = Depends(_confirm),
    db: Session = Depends(get_db),
) -> Response:
    entries: list[DonationReceiptDelivery] = svc.print_list(db)
    if ids:
        wanted = set(ids)
        entries = [d for d in entries if d.id in wanted]
    if not entries:
        raise bad_request("Auf der Druckliste steht nichts.")
    return _pdf(svc.combined_pdf(db, entries), "Druckliste-Zuwendungsbestaetigungen.pdf", inline=False)


class IdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class CountOut(BaseModel):
    count: int


@router.post("/print-list/printed", response_model=CountOut)
def mark_printed(body: IdsIn, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)) -> CountOut:
    n = svc.mark_printed(db, body.ids, principal.actor)
    _commit(db)
    return CountOut(count=n)


@router.post("/deliveries/{delivery_id}/withdraw", response_model=CountOut)
def withdraw(
    delivery_id: uuid.UUID, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)
) -> CountOut:
    svc.withdraw(db, delivery_id, principal.actor)
    _commit(db)
    return CountOut(count=1)


# ------------------------------------------------------------------------------------------------ Einstellungen


class SettingsOut(svc.DonationSettings):
    version: int


@router.get("/settings", response_model=SettingsOut)
def get_settings(principal: Principal = Depends(_any), db: Session = Depends(get_db)) -> SettingsOut:
    return SettingsOut(**svc.get_settings(db).model_dump(), version=svc.settings_version(db))


@router.put("/settings", response_model=SettingsOut)
def save_settings(
    body: svc.DonationSettingsIn, principal: Principal = Depends(_confirm), db: Session = Depends(get_db)
) -> SettingsOut:
    svc.save_settings(db, body, principal.actor)
    _commit(db)
    return get_settings(principal, db)
