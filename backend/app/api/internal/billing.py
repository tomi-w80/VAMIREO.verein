"""Rechnungsentwürfe (Phase 0.3.1, V-B-04): Übersicht, fällige Rechnungen erzeugen, prüfen, freigeben, verwerfen.

Rechte: Ansehen mit ``billing.prepare`` oder ``billing.approve``; Erzeugen, Neu berechnen und Verwerfen mit
``billing.prepare``; Freigeben und Freigabe zurücknehmen mit ``billing.approve``; Abrechnungseinstellungen
(Vier-Augen-Prinzip, B-11) ändern mit ``billing.settings``. Rechnungen enthalten
Mitgliederdaten; der Zugriff auf einzelne Rechnungen und Mitglieder folgt ``visible_or_404``.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import contributions as dom
from app.domain.contributions import MAX_BACKLOG
from app.models import Contact, Invoice
from app.services import billing as svc
from app.services import members as members_svc

router = APIRouter(prefix="/billing", tags=["Abrechnung"])
_PREPARE, _APPROVE, _SETTINGS = "billing.prepare", "billing.approve", "billing.settings"
_view = require_any_object_permission(_PREPARE, _APPROVE)
_settings_view = require_any_object_permission(_PREPARE, _APPROVE, _SETTINGS)
_settings_write = require_object_permission(_SETTINGS)
_prepare = require_object_permission(_PREPARE)
_approve = require_object_permission(_APPROVE)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_invoices_assignment_period" in str(exc.orig):
            raise bad_request("Für diesen Zeitraum besteht bereits eine Rechnung.") from None
        raise conflict() from None


# ------------------------------------------------------------------------------------------ Meta


class BillingMeta(BaseModel):
    statuses: dict[str, str]
    origins: dict[str, str]
    issues: dict[str, str]
    max_backlog: int
    can_prepare: bool
    can_approve: bool
    #: Vier-Augen-Prinzip eingeschaltet (B-11)
    four_eyes: bool


@router.get("/meta", response_model=BillingMeta)
def meta(principal: Principal = Depends(_view), db: Session = Depends(get_db)) -> BillingMeta:
    return BillingMeta(
        statuses=svc.STATUS_LABELS,
        origins=svc.ORIGIN_LABELS,
        issues=svc.ISSUE_LABELS,
        max_backlog=MAX_BACKLOG,
        can_prepare=principal.holds(_PREPARE),
        can_approve=principal.holds(_APPROVE),
        four_eyes=svc.get_settings(db).four_eyes,
    )


class BillingSettingsOut(svc.BillingSettings):
    version: int
    can_manage: bool


def _settings_out(db: Session, principal: Principal) -> BillingSettingsOut:
    return BillingSettingsOut(
        **svc.get_settings(db).model_dump(),
        version=svc.settings_version(db),
        can_manage=principal.holds(_SETTINGS),
    )


@router.get("/settings", response_model=BillingSettingsOut)
def get_settings(principal: Principal = Depends(_settings_view), db: Session = Depends(get_db)) -> BillingSettingsOut:
    return _settings_out(db, principal)


@router.put("/settings", response_model=BillingSettingsOut)
def put_settings(
    body: svc.BillingSettingsIn, principal: Principal = Depends(_settings_write), db: Session = Depends(get_db)
) -> BillingSettingsOut:
    svc.save_settings(db, body, principal.actor)
    _commit(db)
    return _settings_out(db, principal)


# ------------------------------------------------------------------------------------------ Rechnungen


class InvoiceOut(BaseModel):
    id: uuid.UUID
    member_contribution_id: uuid.UUID
    contact_id: uuid.UUID
    contact_name: str
    recipient_contact_id: uuid.UUID
    recipient_name: str
    contribution_type_name: str
    interval: str
    period_start: date
    period_end: date
    invoice_date: date
    due_date: date | None
    base_amount: Decimal
    additional_amount: Decimal
    total: Decimal
    #: z. B. „anteilig 5 von 12 Monaten“ (Abrechnung nach Geschäftsjahr); None bei vollem Betrag
    share_label: str | None
    status: str
    origin: str
    created_at: datetime
    approved_at: datetime | None
    discarded_at: datetime | None
    discard_reason: str | None
    #: Vier-Augen-Prinzip: die angemeldete Person darf diesen Entwurf nicht freigeben (B-11)
    approval_blocked: bool = False
    version: int


class InvoicePage(BaseModel):
    items: list[InvoiceOut]
    total_count: int
    sum_total: Decimal
    page: int
    page_size: int


def contact_label(c: Contact) -> str:
    name = " ".join(x for x in (c.first_name, c.last_name) if x)
    return f"{name} ({c.number})" if c.number else name


def _out(inv: Invoice, member: Contact, recipient: Contact, *, blocked: bool = False) -> InvoiceOut:
    return InvoiceOut(
        id=inv.id,
        member_contribution_id=inv.member_contribution_id,
        contact_id=inv.contact_id,
        contact_name=contact_label(member),
        recipient_contact_id=inv.recipient_contact_id,
        recipient_name=contact_label(recipient),
        contribution_type_name=inv.contribution_type.name,
        interval=inv.interval,
        period_start=inv.period_start,
        period_end=inv.period_end,
        invoice_date=inv.invoice_date,
        due_date=inv.due_date,
        share_label=(
            dom.Share(inv.share_numerator, inv.share_denominator, inv.share_unit or "month").label
            if inv.share_numerator is not None and inv.share_denominator is not None
            else None
        ),
        base_amount=inv.base_amount,
        additional_amount=inv.additional_amount,
        total=inv.total,
        status=inv.status,
        origin=inv.origin,
        created_at=inv.created_at,
        approved_at=inv.approved_at,
        discarded_at=inv.discarded_at,
        discard_reason=inv.discard_reason,
        approval_blocked=blocked,
        version=inv.version,
    )


def _blocked(db: Session, principal: Principal, inv: Invoice, four_eyes: bool) -> bool:
    return inv.status == "draft" and svc.approval_blocked(db, inv, principal.actor.user_id, four_eyes)


_Member = aliased(Contact)
_Recipient = aliased(Contact)


def _base_query() -> Select:
    return (
        select(Invoice, _Member, _Recipient)
        .join(_Member, _Member.id == Invoice.contact_id)
        .join(_Recipient, _Recipient.id == Invoice.recipient_contact_id)
    )


def _with_names(db: Session, principal: Principal, inv: Invoice) -> InvoiceOut:
    member = db.get(Contact, inv.contact_id)
    recipient = db.get(Contact, inv.recipient_contact_id)
    assert member is not None and recipient is not None
    return _out(inv, member, recipient, blocked=_blocked(db, principal, inv, svc.get_settings(db).four_eyes))


@router.get("/invoices", response_model=InvoicePage)
def list_invoices(
    status: str | None = Query(default="draft", pattern="^(draft|approved|discarded|all)$"),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> InvoicePage:
    stmt = _base_query()
    if status and status != "all":
        stmt = stmt.where(Invoice.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                _Member.last_name.ilike(like),
                _Member.first_name.ilike(like),
                _Member.number.ilike(like),
                _Recipient.last_name.ilike(like),
                _Recipient.first_name.ilike(like),
            )
        )
    sub = stmt.with_only_columns(Invoice.id, Invoice.total).subquery()
    count, total = db.execute(select(func.count(), func.coalesce(func.sum(sub.c.total), 0)).select_from(sub)).one()
    rows = db.execute(
        stmt.order_by(Invoice.invoice_date, _Member.last_name, _Member.first_name, Invoice.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    four_eyes = svc.get_settings(db).four_eyes
    return InvoicePage(
        items=[_out(inv, m, r, blocked=_blocked(db, principal, inv, four_eyes)) for inv, m, r in rows],
        total_count=count,
        sum_total=Decimal(total),
        page=page,
        page_size=page_size,
    )


@router.get("/members/{contact_id}", response_model=list[InvoiceOut])
def member_invoices(
    contact_id: uuid.UUID, principal: Principal = Depends(_view), db: Session = Depends(get_db)
) -> list[InvoiceOut]:
    """Rechnungen eines Mitglieds, auch solche, die es als Zahler für andere erhält."""
    perm = _PREPARE if principal.holds(_PREPARE) else _APPROVE
    contact = visible_or_404(principal, perm, members_svc.get_contact(db, contact_id))
    rows = db.execute(
        _base_query()
        .where(or_(Invoice.contact_id == contact.id, Invoice.recipient_contact_id == contact.id))
        .order_by(Invoice.period_start.desc(), Invoice.created_at.desc())
    ).all()
    four_eyes = svc.get_settings(db).four_eyes
    return [_out(inv, m, r, blocked=_blocked(db, principal, inv, four_eyes)) for inv, m, r in rows]


def _invoice(db: Session, principal: Principal, invoice_id: uuid.UUID, perm: str) -> Invoice:
    inv = visible_or_404(principal, perm, db.get(Invoice, invoice_id))
    visible_or_404(principal, perm, db.get(Contact, inv.contact_id))
    return inv


@router.post("/invoices/{invoice_id}/recalculate", response_model=InvoiceOut)
def recalculate(
    invoice_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> InvoiceOut:
    inv = _invoice(db, principal, invoice_id, _PREPARE)
    svc.recalculate(db, inv, body.version, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


@router.post("/invoices/{invoice_id}/approve", response_model=InvoiceOut)
def approve(
    invoice_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> InvoiceOut:
    inv = _invoice(db, principal, invoice_id, _APPROVE)
    svc.approve(db, inv, body.version, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


class BulkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    version: int


class BulkApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[BulkItem]


class BulkResult(BaseModel):
    approved: int
    skipped: int
    #: wegen des Vier-Augen-Prinzips nicht freigegeben (B-11)
    blocked: int = 0


@router.post("/invoices/approve", response_model=BulkResult)
def approve_many(
    body: BulkApproveIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> BulkResult:
    """Mehrere geprüfte Entwürfe freigeben. Geänderte oder nicht mehr offene Entwürfe werden übersprungen."""
    if not body.items or len(body.items) > 500:
        raise bad_request("Bitte 1 bis 500 Entwürfe auswählen.")
    approved = skipped = blocked = 0
    four_eyes = svc.get_settings(db).four_eyes
    for item in body.items:
        inv = db.get(Invoice, item.id)
        if inv is None or inv.status != "draft" or inv.version != item.version:
            skipped += 1
            continue
        visible_or_404(principal, _APPROVE, db.get(Contact, inv.contact_id))
        if svc.approval_blocked(db, inv, principal.actor.user_id, four_eyes):
            blocked += 1
            continue
        svc.approve(db, inv, item.version, principal.actor)
        approved += 1
    _commit(db)
    return BulkResult(approved=approved, skipped=skipped, blocked=blocked)


@router.post("/invoices/{invoice_id}/revoke", response_model=InvoiceOut)
def revoke(
    invoice_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> InvoiceOut:
    inv = _invoice(db, principal, invoice_id, _APPROVE)
    svc.revoke(db, inv, body.version, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


@router.post("/invoices/{invoice_id}/discard", response_model=InvoiceOut)
def discard(
    invoice_id: uuid.UUID, body: svc.DiscardIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> InvoiceOut:
    inv = _invoice(db, principal, invoice_id, _PREPARE)
    svc.discard(db, inv, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


# ------------------------------------------------------------------------------------------ Fällige Rechnungen


class IssueOut(BaseModel):
    assignment_id: uuid.UUID
    contact_id: uuid.UUID
    contact_name: str
    contribution_type_name: str
    period_start: date
    code: str
    message: str


class DueOut(BaseModel):
    today: date
    due_count: int
    due_sum: Decimal
    #: beitragsfreie Zeiträume, die ohne Rechnung übersprungen werden (B-10)
    free_count: int
    #: Zeiträume vor dem Abrechnungsbeginn, die ohne Rechnung übersprungen werden (B-15)
    before_start_count: int
    billing_start: date | None
    issues: list[IssueOut]


def _issues_out(db: Session, issues: list[svc.Issue]) -> list[IssueOut]:
    out = []
    for i in issues:
        c = db.get(Contact, i.contact_id)
        out.append(
            IssueOut(
                assignment_id=i.assignment_id,
                contact_id=i.contact_id,
                contact_name=contact_label(c) if c else "",
                contribution_type_name=i.contribution_type_name,
                period_start=i.period_start,
                code=i.code,
                message=i.message,
            )
        )
    return out


@router.get("/due", response_model=DueOut)
def due(principal: Principal = Depends(_view), db: Session = Depends(get_db)) -> DueOut:
    """Was „Fällige jetzt erzeugen“ bzw. der nächste tägliche Lauf anlegen würde, und welche Fälle er auslässt."""
    today = berlin_today()
    p = svc.preview(db, today)
    billable = [x for _, x in p.planned if not x.free]
    return DueOut(
        today=today,
        due_count=len(billable),
        due_sum=sum((x.total for x in billable), Decimal("0.00")),
        free_count=len(p.planned) - len(billable),
        before_start_count=p.before_start,
        billing_start=svc.get_settings(db).billing_start,
        issues=_issues_out(db, p.issues),
    )


class GenerateOut(BaseModel):
    created: int
    already_billed: int
    skipped_locked: int
    free_periods: int
    before_start: int
    issues: list[IssueOut]


@router.post("/generate", response_model=GenerateOut)
def generate(principal: Principal = Depends(_prepare), db: Session = Depends(get_db)) -> GenerateOut:
    """Fällige Rechnungen sofort als Entwurf erzeugen (dasselbe wie der tägliche Lauf)."""
    result = svc.generate(db, principal.actor, origin="manual")
    issues = _issues_out(db, result.issues)
    _commit(db)
    return GenerateOut(
        created=result.created,
        already_billed=result.already_billed,
        skipped_locked=result.skipped_locked,
        free_periods=result.free_periods,
        before_start=result.before_start,
        issues=issues,
    )
