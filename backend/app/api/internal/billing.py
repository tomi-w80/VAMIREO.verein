"""Rechnungen (Phase 0.3.1, V-B-04; 0.3.3, V-B-06; 0.3.4, B-13): Übersicht, fällige Rechnungen erzeugen, prüfen,
freigeben, verwerfen, festschreiben, stornieren und versenden.

Rechte: Ansehen mit ``billing.prepare``, ``billing.approve``, ``invoices.cancel`` oder ``invoices.send``; Erzeugen,
Neu berechnen und Verwerfen mit ``billing.prepare``; Freigeben, Freigabe zurücknehmen und Festschreiben mit
``billing.approve``; Stornieren mit ``invoices.cancel``; Versenden und Druckliste mit ``invoices.send``;
Abrechnungseinstellungen (Vier-Augen-Prinzip, B-11) ändern mit ``billing.settings``. Rechnungen enthalten
Mitgliederdaten; der Zugriff auf einzelne Rechnungen und Mitglieder folgt ``visible_or_404``.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import AppError, bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import contributions as dom
from app.domain.contributions import MAX_BACKLOG
from app.models import Contact, EInvoiceDocument, Invoice, InvoiceCancellation, InvoiceDelivery, RenderedDocument
from app.services import billing as svc
from app.services import delivery as dlv
from app.services import document_pdf, documents, einvoice, finance, revenues
from app.services import members as members_svc
from app.workers.trigger import DELIVERIES, MAIL, trigger

router = APIRouter(prefix="/billing", tags=["Abrechnung"])
_PREPARE, _APPROVE, _SETTINGS = "billing.prepare", "billing.approve", "billing.settings"
_CANCEL, _SEND = "invoices.cancel", "invoices.send"
_view = require_any_object_permission(_PREPARE, _APPROVE, _CANCEL, _SEND)
_settings_view = require_any_object_permission(_PREPARE, _APPROVE, _SETTINGS)
_settings_write = require_object_permission(_SETTINGS)
_prepare = require_object_permission(_PREPARE)
_approve = require_object_permission(_APPROVE)
_cancel = require_object_permission(_CANCEL)
_send = require_object_permission(_SEND)


def _view_perm(principal: Principal) -> str:
    """Das Recht, unter dem die angemeldete Person Rechnungen und Mitglieder sieht."""
    return next(p for p in (_PREPARE, _APPROVE, _CANCEL, _SEND) if principal.holds(p))


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_invoices_assignment_period" in str(exc.orig):
            raise bad_request("Für diesen Zeitraum besteht bereits eine Rechnung.") from None
        if "unveränderlich" in str(exc.orig):
            raise bad_request("Festgeschriebene Rechnungen sind unveränderlich; Korrektur nur per Storno.") from None
        raise conflict() from None


# ------------------------------------------------------------------------------------------ Meta


class BillingMeta(BaseModel):
    statuses: dict[str, str]
    origins: dict[str, str]
    issues: dict[str, str]
    max_backlog: int
    can_prepare: bool
    can_approve: bool
    can_cancel: bool
    can_send: bool
    #: E-Mail-Versand eingerichtet (sys → E-Mail); sonst geht nur der Postweg
    smtp_ready: bool
    delivery_states: dict[str, str]
    #: Versände, die noch im Hintergrund vorbereitet werden
    deliveries_pending: int
    #: offene Einträge der Druckliste
    print_open: int
    #: Vier-Augen-Prinzip eingeschaltet (B-11)
    four_eyes: bool
    #: Fehlende Voraussetzungen für jede Festschreibung, z. B. Anschrift des Vereins (leer: keine)
    finalize_problems: list[str]
    #: Nächste Nummern je Dokumenttyp im laufenden Jahr (nur Anzeige)
    next_numbers: dict[str, str]


@router.get("/meta", response_model=BillingMeta)
def meta(principal: Principal = Depends(_view), db: Session = Depends(get_db)) -> BillingMeta:
    return BillingMeta(
        statuses=svc.STATUS_LABELS,
        origins=svc.ORIGIN_LABELS,
        issues=svc.ISSUE_LABELS,
        max_backlog=MAX_BACKLOG,
        can_prepare=principal.holds(_PREPARE),
        can_approve=principal.holds(_APPROVE),
        can_cancel=principal.holds(_CANCEL),
        can_send=principal.holds(_SEND),
        smtp_ready=dlv.smtp_ready(db),
        delivery_states=dlv.STATE_LABELS,
        deliveries_pending=dlv.pending_count(db),
        print_open=dlv.print_open_count(db),
        four_eyes=svc.get_settings(db).four_eyes,
        finalize_problems=svc.finalize_requirements(db),
        next_numbers={
            t: documents.peek_number(db, t, berlin_today().year) for t in ("contribution_invoice", "cancellation")
        },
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


class CancellationOut(BaseModel):
    number: str
    issue_date: date
    reason: str
    rebill: bool
    created_at: datetime


class DeliveryOut(BaseModel):
    id: uuid.UUID
    kind: str
    sequence: int
    channel: str
    #: abgeleiteter Zustand inkl. Stand der Outbox, z. B. email_sent; Bezeichnung in meta.delivery_states
    state: str
    to_address: str | None
    reason: str | None
    error: str | None
    requested_at: datetime
    processed_at: datetime | None
    printed_at: datetime | None


def _delivery_out(d: InvoiceDelivery, state: str) -> DeliveryOut:
    return DeliveryOut(
        id=d.id,
        kind=d.kind,
        sequence=d.sequence,
        channel=d.channel,
        state=state,
        to_address=d.to_address,
        reason=d.reason,
        error=d.error,
        requested_at=d.requested_at,
        processed_at=d.processed_at,
        printed_at=d.printed_at,
    )


class InvoiceLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    position: int
    revenue_item_id: uuid.UUID
    label: str
    detail: str | None
    quantity: Decimal
    unit: str | None
    unit_price: Decimal
    net_amount: Decimal
    tax_category: str
    tax_rate: Decimal
    tax_note: str | None


class TaxGroupOut(BaseModel):
    category: str
    rate: Decimal
    net: Decimal
    tax: Decimal
    note: str | None
    label: str


class EInvoiceOut(BaseModel):
    """Archivierte E-Rechnung (0.3.8): kind invoice = Rechnung, cancellation = Gutschrift zum Storno."""

    kind: str
    format: str
    number: str
    sha256: str
    validator: str
    created_at: datetime


class InvoiceOut(BaseModel):
    id: uuid.UUID
    member_contribution_id: uuid.UUID | None
    contact_id: uuid.UUID
    contact_name: str
    recipient_contact_id: uuid.UUID
    recipient_name: str
    #: Beitrag (Beitragsrechnung) bzw. Bezeichnung der ersten Position (Rechnung über Erlöse)
    contribution_type_name: str
    interval: str | None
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
    # Festschreibung (0.3.3)
    document_type: str
    document_title: str | None
    number: str | None
    issue_date: date | None
    finalized_at: datetime | None
    payment_reference: str | None
    cancellation: CancellationOut | None
    # Versand (0.3.4): alle Versände, älteste zuerst; unsent = Rechnung bzw. Storno ist noch zu versenden
    deliveries: list[DeliveryOut] = []
    unsent: bool = False
    # Rechnungen über Erlöse (0.3.5)
    tax_total: Decimal = Decimal("0.00")
    tax_groups: list[TaxGroupOut] = []
    lines: list[InvoiceLineOut] = []
    texts: dict[str, str] | None = None
    payment_term_id: uuid.UUID | None = None
    # E-Rechnung (0.3.8, S-5): nur bei Rechnungen über Erlöse; einvoices nur in der Einzelansicht
    einvoice_format: str | None = None
    buyer_reference: str | None = None
    einvoice_email: str | None = None
    einvoices: list[EInvoiceOut] = []
    # Zahlungsstatus (0.4.0): nur bei festgeschriebenen Rechnungen (open, partial, paid); sonst None
    payment_status: str | None = None
    open_amount: Decimal | None = None
    overdue: bool = False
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


def _out(
    inv: Invoice,
    member: Contact,
    recipient: Contact,
    cancellation: InvoiceCancellation | None = None,
    *,
    blocked: bool = False,
    deliveries: list[tuple[InvoiceDelivery, str]] | None = None,
    payments: finance.Receivable | None = None,
) -> InvoiceOut:
    deliveries = deliveries or []
    invoice_tried = any(d.kind == "invoice" and d.status not in dlv.NOT_COUNTING for d, _ in deliveries)
    invoice_sent = any(d.kind == "invoice" and d.status in dlv.SENT for d, _ in deliveries)
    storno_tried = any(d.kind == "cancellation" and d.status not in dlv.NOT_COUNTING for d, _ in deliveries)
    unsent = (inv.status == "finalized" and not invoice_tried) or (
        inv.status == "cancelled" and invoice_sent and not storno_tried
    )
    paid = finance.payment_status(inv, payments) if payments is not None and inv.status == "finalized" else None
    return InvoiceOut(
        id=inv.id,
        member_contribution_id=inv.member_contribution_id,
        contact_id=inv.contact_id,
        contact_name=contact_label(member),
        recipient_contact_id=inv.recipient_contact_id,
        recipient_name=contact_label(recipient),
        contribution_type_name=(
            inv.contribution_type.name
            if inv.contribution_type
            else (inv.lines[0].label + (f" (+{len(inv.lines) - 1})" if len(inv.lines) > 1 else ""))
            if inv.lines
            else ""
        ),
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
        document_type=inv.document_type,
        document_title=(inv.text_snapshot or {}).get("document_title"),
        number=inv.number,
        issue_date=inv.issue_date,
        finalized_at=inv.finalized_at,
        payment_reference=inv.payment_reference,
        cancellation=(
            CancellationOut(
                number=cancellation.number,
                issue_date=cancellation.issue_date,
                reason=cancellation.reason,
                rebill=cancellation.rebill,
                created_at=cancellation.created_at,
            )
            if cancellation
            else None
        ),
        deliveries=[_delivery_out(d, state) for d, state in deliveries],
        unsent=unsent,
        tax_total=inv.tax_total,
        tax_groups=[
            TaxGroupOut(category=g.category, rate=g.rate, net=g.net, tax=g.tax, note=g.note, label=g.label)
            for g in document_pdf.tax_groups(inv)
        ],
        lines=[InvoiceLineOut.model_validate(x) for x in inv.lines],
        texts=dict(inv.draft_texts) if inv.draft_texts is not None else None,
        payment_term_id=inv.payment_term_id,
        einvoice_format=inv.einvoice_format,
        buyer_reference=inv.buyer_reference,
        einvoice_email=inv.einvoice_email,
        payment_status=paid[0] if paid else None,
        open_amount=paid[1] if paid else None,
        overdue=paid[2] if paid else False,
        version=inv.version,
    )


def _blocked(db: Session, principal: Principal, inv: Invoice, four_eyes: bool) -> bool:
    return inv.status == "draft" and svc.approval_blocked(db, inv, principal.actor.user_id, four_eyes)


_Member = aliased(Contact)
_Recipient = aliased(Contact)


def _base_query() -> Select:
    return (
        select(Invoice, _Member, _Recipient, InvoiceCancellation)
        .join(_Member, _Member.id == Invoice.contact_id)
        .join(_Recipient, _Recipient.id == Invoice.recipient_contact_id)
        .outerjoin(InvoiceCancellation, InvoiceCancellation.invoice_id == Invoice.id)
    )


def _with_names(db: Session, principal: Principal, inv: Invoice) -> InvoiceOut:
    member = db.get(Contact, inv.contact_id)
    recipient = db.get(Contact, inv.recipient_contact_id)
    assert member is not None and recipient is not None
    cancellation = db.execute(
        select(InvoiceCancellation).where(InvoiceCancellation.invoice_id == inv.id)
    ).scalar_one_or_none()
    four_eyes = svc.get_settings(db).four_eyes
    out = _out(
        inv,
        member,
        recipient,
        cancellation,
        blocked=_blocked(db, principal, inv, four_eyes),
        deliveries=dlv.deliveries_for(db, [inv.id]).get(inv.id),
        payments=finance.receivable_sums(db, [inv.id])[inv.id],
    )
    docs = db.execute(
        select(EInvoiceDocument).where(EInvoiceDocument.invoice_id == inv.id).order_by(EInvoiceDocument.created_at)
    ).scalars()
    out.einvoices = [
        EInvoiceOut(
            kind=d.kind,
            format=d.format,
            number=d.number,
            sha256=d.sha256,
            validator=d.validator,
            created_at=d.created_at,
        )
        for d in docs
    ]
    return out


@router.get("/invoices", response_model=InvoicePage)
def list_invoices(
    status: str | None = Query(default="draft", pattern="^(draft|approved|finalized|cancelled|discarded|all)$"),
    q: str | None = Query(default=None, max_length=200),
    #: contribution_invoice = Beitragsrechnungen, invoice = Rechnungen über Erlöse (0.3.5)
    document_type: str | None = Query(default=None, pattern="^(contribution_invoice|invoice)$"),
    #: nur noch zu versendende Rechnungen und Stornos (0.3.4)
    unsent: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> InvoicePage:
    stmt = _base_query()
    if status and status != "all":
        stmt = stmt.where(Invoice.status == status)
    if unsent:
        stmt = stmt.where(dlv.unsent_filter())
    if document_type:
        stmt = stmt.where(Invoice.document_type == document_type)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                _Member.last_name.ilike(like),
                _Member.first_name.ilike(like),
                _Member.number.ilike(like),
                _Recipient.last_name.ilike(like),
                _Recipient.first_name.ilike(like),
                Invoice.number.ilike(like),
            )
        )
    sub = stmt.with_only_columns(Invoice.id, Invoice.total).subquery()
    count, total = db.execute(select(func.count(), func.coalesce(func.sum(sub.c.total), 0)).select_from(sub)).one()
    order = (
        (Invoice.number,)
        if status in ("finalized", "cancelled")
        else (Invoice.invoice_date, _Member.last_name, _Member.first_name, Invoice.id)
    )
    rows = db.execute(stmt.order_by(*order).limit(page_size).offset((page - 1) * page_size)).all()
    four_eyes = svc.get_settings(db).four_eyes
    sent = dlv.deliveries_for(db, [row[0].id for row in rows])
    paid = finance.receivable_sums(db, [row[0].id for row in rows])
    return InvoicePage(
        items=[
            _out(
                inv,
                m,
                r,
                c,
                blocked=_blocked(db, principal, inv, four_eyes),
                deliveries=sent.get(inv.id),
                payments=paid.get(inv.id),
            )
            for inv, m, r, c in rows
        ],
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
    contact = visible_or_404(principal, _view_perm(principal), members_svc.get_contact(db, contact_id))
    rows = db.execute(
        _base_query()
        .where(or_(Invoice.contact_id == contact.id, Invoice.recipient_contact_id == contact.id))
        .order_by(Invoice.period_start.desc(), Invoice.created_at.desc())
    ).all()
    four_eyes = svc.get_settings(db).four_eyes
    sent = dlv.deliveries_for(db, [row[0].id for row in rows])
    paid = finance.receivable_sums(db, [row[0].id for row in rows])
    return [
        _out(
            inv,
            m,
            r,
            c,
            blocked=_blocked(db, principal, inv, four_eyes),
            deliveries=sent.get(inv.id),
            payments=paid.get(inv.id),
        )
        for inv, m, r, c in rows
    ]


def _invoice(db: Session, principal: Principal, invoice_id: uuid.UUID, perm: str) -> Invoice:
    inv = visible_or_404(principal, perm, db.get(Invoice, invoice_id))
    visible_or_404(principal, perm, db.get(Contact, inv.contact_id))
    return inv


def _pdf(doc: RenderedDocument) -> Response:
    return Response(
        content=doc.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{doc.number}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/invoices/{invoice_id}/pdf", response_class=Response)
def invoice_pdf(
    invoice_id: uuid.UUID, principal: Principal = Depends(_view), db: Session = Depends(get_db)
) -> Response:
    """PDF einer festgeschriebenen (auch stornierten) Rechnung – beim ersten Abruf erzeugt, danach archiviert."""
    inv = _invoice(db, principal, invoice_id, _view_perm(principal))
    if inv.number is None:
        raise bad_request("Ein PDF gibt es erst für festgeschriebene Rechnungen.")
    doc = document_pdf.archived_pdf(db, inv, "invoice")
    _commit(db)
    return _pdf(doc)


@router.get("/invoices/{invoice_id}/cancellation.pdf", response_class=Response)
def cancellation_pdf(
    invoice_id: uuid.UUID, principal: Principal = Depends(_view), db: Session = Depends(get_db)
) -> Response:
    inv = _invoice(db, principal, invoice_id, _view_perm(principal))
    if inv.status != "cancelled":
        raise bad_request("Zu dieser Rechnung gibt es kein Storno.")
    doc = document_pdf.archived_pdf(db, inv, "cancellation")
    _commit(db)
    return _pdf(doc)


def _einvoice_doc(db: Session, principal: Principal, invoice_id: uuid.UUID, kind: str) -> EInvoiceDocument:
    inv = _invoice(db, principal, invoice_id, _view_perm(principal))
    doc = einvoice.archived(db, inv.id, kind)
    if doc is None:
        raise bad_request("Zu diesem Dokument gibt es keine E-Rechnung.")
    return doc


def _xml(content: bytes, filename: str) -> Response:
    return Response(
        content=content,
        media_type="application/xml",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/invoices/{invoice_id}/einvoice.xml", response_class=Response)
def einvoice_xml(
    invoice_id: uuid.UUID,
    kind: str = Query("invoice", pattern="^(invoice|cancellation)$"),
    principal: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> Response:
    """Archivierte E-Rechnung (XML) einer Rechnung bzw. die Gutschrift zum Storno (0.3.8)."""
    doc = _einvoice_doc(db, principal, invoice_id, kind)
    return _xml(doc.xml, einvoice.filename(doc))


@router.get("/invoices/{invoice_id}/einvoice-report.xml", response_class=Response)
def einvoice_report(
    invoice_id: uuid.UUID,
    kind: str = Query("invoice", pattern="^(invoice|cancellation)$"),
    principal: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> Response:
    """Prüfbericht des Prüfwerkzeugs der KoSIT zur archivierten E-Rechnung (0.3.8)."""
    doc = _einvoice_doc(db, principal, invoice_id, kind)
    return _xml(doc.report, f"{doc.number}-Pruefbericht.xml")


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: uuid.UUID, principal: Principal = Depends(_view), db: Session = Depends(get_db)
) -> InvoiceOut:
    inv = _invoice(db, principal, invoice_id, _view_perm(principal))
    return _with_names(db, principal, inv)


def _recipient_visible(db: Session, principal: Principal, contact_id: uuid.UUID) -> None:
    visible_or_404(principal, _PREPARE, db.get(Contact, contact_id))


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def create_revenue_invoice(
    body: revenues.RevenueInvoiceIn, principal: Principal = Depends(_prepare), db: Session = Depends(get_db)
) -> InvoiceOut:
    """Rechnung über Erlöse von Hand als Entwurf anlegen (0.3.5, S-2)."""
    _recipient_visible(db, principal, body.recipient_contact_id)
    inv = revenues.create_draft(db, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


@router.put("/invoices/{invoice_id}", response_model=InvoiceOut)
def update_revenue_invoice(
    invoice_id: uuid.UUID,
    body: revenues.RevenueInvoiceUpdate,
    principal: Principal = Depends(_prepare),
    db: Session = Depends(get_db),
) -> InvoiceOut:
    """Entwurf einer Rechnung über Erlöse bearbeiten (Empfänger, Leistungszeitraum, Texte, Positionen)."""
    inv = _invoice(db, principal, invoice_id, _PREPARE)
    _recipient_visible(db, principal, body.recipient_contact_id)
    revenues.update_draft(db, inv, body, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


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


@router.post("/invoices/{invoice_id}/finalize", response_model=InvoiceOut)
def finalize(
    invoice_id: uuid.UUID, body: svc.VersionIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> InvoiceOut:
    """Freigegebene Rechnung festschreiben: Rechnungsnummer, Rechnungsdatum, Momentaufnahme; danach unveränderlich."""
    inv = _invoice(db, principal, invoice_id, _APPROVE)
    svc.finalize(db, inv, body.version, principal.actor)
    _commit(db)
    db.refresh(inv)
    return _with_names(db, principal, inv)


class BulkFinalizeResult(BaseModel):
    finalized: int
    skipped: int
    #: nicht festschreibbar, z. B. fehlende Zahlungsart oder unbrauchbarer Textbaustein
    failed: int
    #: Gründe der ersten nicht festschreibbaren Rechnungen (höchstens zehn)
    messages: list[str]
    numbers: list[str]


@router.post("/invoices/finalize", response_model=BulkFinalizeResult)
def finalize_many(
    body: BulkApproveIn, principal: Principal = Depends(_approve), db: Session = Depends(get_db)
) -> BulkFinalizeResult:
    """Mehrere freigegebene Rechnungen festschreiben. Die Nummern werden in der Reihenfolge der Auswahl vergeben;
    eine nicht festschreibbare Rechnung verbraucht keine Nummer (Sicherungspunkt je Rechnung)."""
    if not body.items or len(body.items) > 500:
        raise bad_request("Bitte 1 bis 500 Rechnungen auswählen.")
    if problems := svc.finalize_requirements(db):
        raise bad_request(" ".join(problems), code="not_finalizable")
    skipped = failed = 0
    messages: list[str] = []
    numbers: list[str] = []
    for item in body.items:
        inv = db.get(Invoice, item.id)
        if inv is None or inv.status != "approved" or inv.version != item.version:
            skipped += 1
            continue
        member = visible_or_404(principal, _APPROVE, db.get(Contact, inv.contact_id))
        savepoint = db.begin_nested()
        try:
            svc.finalize(db, inv, item.version, principal.actor)
        except AppError as exc:
            savepoint.rollback()
            db.refresh(inv)
            failed += 1
            if len(messages) < 10:
                messages.append(f"{contact_label(member)}: {exc.message}")
            continue
        savepoint.commit()
        numbers.append(inv.number or "")
    _commit(db)
    return BulkFinalizeResult(
        finalized=len(numbers), skipped=skipped, failed=failed, messages=messages, numbers=numbers
    )


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceOut)
def cancel(
    invoice_id: uuid.UUID, body: svc.CancelIn, principal: Principal = Depends(_cancel), db: Session = Depends(get_db)
) -> InvoiceOut:
    """Festgeschriebene Rechnung stornieren (Storno mit eigener Nummer), auf Wunsch Zeitraum neu abrechnen."""
    inv = _invoice(db, principal, invoice_id, _CANCEL)
    svc.cancel(db, inv, body, principal.actor)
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


# ------------------------------------------------------------------------------------------ Versand (0.3.4, B-13)


@router.post("/invoices/{invoice_id}/send", response_model=InvoiceOut)
def send_one(
    invoice_id: uuid.UUID, body: dlv.SendIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)
) -> InvoiceOut:
    """Rechnung bzw. Storno versenden: E-Mail mit PDF, ohne gültige Adresse Druckliste (B-13). Ein einzelner Versand
    wird sofort vorbereitet; ``resend`` versendet bewusst ein weiteres Mal, ``channel`` legt den Weg fest."""
    inv = _invoice(db, principal, invoice_id, _SEND)
    d = dlv.request(db, inv, body.kind, principal.actor, channel=body.channel, resend=body.resend)
    _commit(db)
    if dlv.process_pending(db, only=d.id)["queued"]:
        trigger(MAIL)
    db.refresh(inv)
    return _with_names(db, principal, inv)


class BulkSendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: None = alle noch nicht versendeten Rechnungen und Stornos
    invoice_ids: list[uuid.UUID] | None = Field(default=None, max_length=1000)


class SendPreview(BaseModel):
    total: int
    email: int
    print: int
    #: davon ohne bzw. mit ungültiger E-Mail-Adresse
    no_email: int
    invalid_email: int
    cancellations: int
    smtp_ready: bool


def _preview(db: Session, cands: list[dlv.Candidate]) -> SendPreview:
    return SendPreview(
        total=len(cands),
        email=sum(c.route.channel == "email" for c in cands),
        print=sum(c.route.channel == "print" for c in cands),
        no_email=sum(c.route.reason == dlv.REASON_NO_EMAIL for c in cands),
        invalid_email=sum(c.route.reason == dlv.REASON_INVALID_EMAIL for c in cands),
        cancellations=sum(c.kind == "cancellation" for c in cands),
        smtp_ready=dlv.smtp_ready(db),
    )


@router.post("/delivery/preview", response_model=SendPreview)
def send_preview(body: BulkSendIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> SendPreview:
    """Wie viele Dokumente per E-Mail und wie viele über die Druckliste gingen (noch nichts wird versendet)."""
    return _preview(db, dlv.candidates(db, body.invoice_ids))


class BulkSendResult(SendPreview):
    requested: int
    skipped: int


@router.post("/delivery/send", response_model=BulkSendResult)
def send_many(body: BulkSendIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> BulkSendResult:
    """Alle (bzw. die gewählten) noch nicht versendeten Dokumente versenden. Vorbereitet wird im Hintergrund."""
    cands = dlv.candidates(db, body.invoice_ids)
    preview = _preview(db, cands)
    if not cands:
        raise bad_request("Es gibt nichts zu versenden.", code="nothing_to_send")
    if preview.email and not preview.smtp_ready:
        raise bad_request(
            f"{preview.email} Dokumente gingen per E-Mail, der E-Mail-Versand ist aber nicht eingerichtet "
            "(sys → E-Mail). Bitte zuerst einrichten.",
            code="smtp_not_ready",
        )
    requested = skipped = 0
    for cand in cands:
        savepoint = db.begin_nested()
        try:
            dlv.request(db, cand.invoice, cand.kind, principal.actor)
        except AppError:
            savepoint.rollback()
            skipped += 1
            continue
        savepoint.commit()
        requested += 1
    _commit(db)
    trigger(DELIVERIES)
    return BulkSendResult(**preview.model_dump(), requested=requested, skipped=skipped)


class PrintItem(BaseModel):
    delivery_id: uuid.UUID
    invoice_id: uuid.UUID
    kind: str
    #: Nummer des Dokuments (Rechnung oder Storno)
    number: str
    invoice_number: str
    recipient_name: str
    address: list[str]
    total: Decimal
    reason: str | None
    requested_at: datetime


class PrintList(BaseModel):
    items: list[PrintItem]
    #: Versände, die noch vorbereitet werden und danach ggf. hinzukommen
    pending: int


def _print_rows(db: Session, ids: list[uuid.UUID] | None) -> list[tuple[InvoiceDelivery, Invoice]]:
    stmt = (
        select(InvoiceDelivery, Invoice)
        .join(Invoice, Invoice.id == InvoiceDelivery.invoice_id)
        .where(InvoiceDelivery.channel == "print")
    )
    if ids is None:
        stmt = stmt.where(InvoiceDelivery.status == "print_open")
    else:
        stmt = stmt.where(InvoiceDelivery.id.in_(ids), InvoiceDelivery.status.in_(("print_open", "printed")))
    return [(d, inv) for d, inv in db.execute(stmt.order_by(Invoice.number, InvoiceDelivery.kind.desc())).all()]


@router.get("/print-list", response_model=PrintList)
def print_list(principal: Principal = Depends(_send), db: Session = Depends(get_db)) -> PrintList:
    items: list[PrintItem] = []
    for d, inv in _print_rows(db, None):
        snap = inv.recipient_snapshot or {}
        storno = (
            db.execute(select(InvoiceCancellation.number).where(InvoiceCancellation.invoice_id == inv.id)).scalar_one()
            if d.kind == "cancellation"
            else None
        )
        lines = document_pdf.address_lines(snap)
        items.append(
            PrintItem(
                delivery_id=d.id,
                invoice_id=inv.id,
                kind=d.kind,
                number=storno or inv.number or "",
                invoice_number=inv.number or "",
                recipient_name=lines[0] if lines else "",
                address=lines,
                total=-inv.total if d.kind == "cancellation" else inv.total,
                reason=d.reason,
                requested_at=d.requested_at,
            )
        )
    return PrintList(items=items, pending=dlv.pending_count(db))


@router.get("/print-list.pdf")
def print_list_pdf(
    ids: list[uuid.UUID] | None = Query(default=None, max_length=1000),
    principal: Principal = Depends(_send),
    db: Session = Depends(get_db),
) -> Response:
    """Sammel-PDF zum Drucken: ohne ``ids`` alle offenen Einträge, sonst die gewählten (auch bereits gedruckte, für
    einen Nachdruck). Reihenfolge wie in der Druckliste."""
    rows = _print_rows(db, ids)
    if not rows:
        raise bad_request("Die Druckliste ist leer.", code="print_list_empty")
    content = dlv.combined_pdf(db, [d for d, _ in rows])
    db.commit()  # beim ersten Abruf archivierte PDFs behalten
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="Druckliste-{berlin_today().isoformat()}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


class DeliveryIdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class PrintedResult(BaseModel):
    printed: int
    skipped: int


@router.post("/print-list/printed", response_model=PrintedResult)
def mark_printed(
    body: DeliveryIdsIn, principal: Principal = Depends(_send), db: Session = Depends(get_db)
) -> PrintedResult:
    """Gedruckte und zur Post gegebene Einträge als versendet markieren."""
    rows = list(db.execute(select(InvoiceDelivery).where(InvoiceDelivery.id.in_(body.ids)).with_for_update()).scalars())
    printed = dlv.mark_printed(db, rows, principal.actor)
    _commit(db)
    return PrintedResult(printed=printed, skipped=len(body.ids) - printed)


@router.post("/print-list/{delivery_id}/withdraw", status_code=204)
def withdraw_print(
    delivery_id: uuid.UUID, principal: Principal = Depends(_send), db: Session = Depends(get_db)
) -> Response:
    """Eintrag von der Druckliste nehmen, ohne ihn zu versenden; das Dokument gilt dann wieder als „noch zu
    versenden“ (z. B. nachdem eine E-Mail-Adresse nachgetragen wurde)."""
    d = visible_or_404(principal, _SEND, db.get(InvoiceDelivery, delivery_id, with_for_update=True))
    dlv.withdraw(db, d, principal.actor)
    _commit(db)
    return Response(status_code=204)
