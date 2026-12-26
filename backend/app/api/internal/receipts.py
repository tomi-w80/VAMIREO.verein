"""Belege: Belegeingang, Upload, Angaben, Verknüpfung mit Umsätzen, Kontoauszüge, Belegstatus (Phase 0.5.2).

Lesen mit einem Recht der Buchhaltung, Ändern mit ``documents.write``. Dateien werden nur über diese Schnittstelle
ausgeliefert (verschlüsselt abgelegt, Prüfsumme bei jedem Abruf geprüft).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.authn.deps import require_any_object_permission, require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.domain import receipt_files as dd
from app.models import AccountTransaction, Document, DocumentLink, FinanceAccount, ReceiptExemption, User
from app.services import audit, clamav
from app.services import receipts as svc

router = APIRouter(prefix="/accounting", tags=["Belege"])
_view = require_any_object_permission(
    "accounting.read",
    "accounting.write",
    "accounting.finalize",
    "accounting.close",
    "documents.write",
)
_write = require_object_permission("documents.write")


@contextmanager
def _guard(db: Session) -> Iterator[None]:
    try:
        yield
        db.commit()
    except StaleDataError:
        db.rollback()
        raise conflict() from None
    except IntegrityError:
        db.rollback()
        raise conflict() from None


# ---------------------------------------------------------------------------------------------- Ausgaben


class LinkOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    account_name: str
    booking_date: date
    amount: Decimal
    counterparty_name: str | None
    purpose: str | None
    split_position: int | None
    source: str
    receipt_number: str | None
    #: Lösen möglich (nicht festgeschrieben, Zeitraum offen)
    removable: bool


class DocumentOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    type_label: str
    number: str | None
    doc_date: date | None
    issuer: str | None
    description: str | None
    amount: Decimal | None
    file_name: str
    kind: str
    mime_type: str
    file_size: int
    sha256: str
    previewable: bool
    einvoice_syntax: str | None
    account_id: uuid.UUID | None
    account_name: str | None
    statement_number: str | None
    period_from: date | None
    period_to: date | None
    opening_balance: Decimal | None
    closing_balance: Decimal | None
    retain_until: date
    created_at: datetime
    created_by_name: str | None
    discarded_at: datetime | None
    discard_reason: str | None
    link_count: int
    #: Angaben fest (an festgeschriebener Buchung oder in abgeschlossenem Zeitraum)
    frozen: bool
    #: Verwerfen möglich (nie verknüpft)
    discardable: bool
    #: geschwärzte Kopie dieses Belegs (0.5.4, P-13)
    redacted_of_id: uuid.UUID | None = None
    version: int


class RedactedCopyOut(BaseModel):
    id: uuid.UUID
    file_name: str
    created_at: datetime
    created_by_name: str | None


class DocumentDetailOut(DocumentOut):
    links: list[LinkOut]
    redacted_copies: list[RedactedCopyOut] = []
    #: Felder, die beim Upload aus der E-Rechnung vorbelegt wurden
    prefilled: list[str] = []


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int
    counts: dict[str, int]


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return (f"{u.first_name} {u.last_name}".strip() or u.username) if u else None


def _out(db: Session, doc: Document, link_count: int) -> DocumentOut:
    acc = db.get(FinanceAccount, doc.account_id) if doc.account_id else None
    return DocumentOut(
        id=doc.id,
        doc_type=doc.doc_type,
        type_label=svc.TYPE_LABELS[doc.doc_type],
        number=doc.number,
        doc_date=doc.doc_date,
        issuer=doc.issuer,
        description=doc.description,
        amount=doc.amount,
        file_name=doc.file_name,
        kind=doc.kind,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        sha256=doc.sha256,
        previewable=doc.kind in dd.PREVIEWABLE,
        einvoice_syntax=doc.einvoice_syntax,
        account_id=doc.account_id,
        account_name=acc.name if acc else None,
        statement_number=doc.statement_number,
        period_from=doc.period_from,
        period_to=doc.period_to,
        opening_balance=doc.opening_balance,
        closing_balance=doc.closing_balance,
        retain_until=doc.retain_until,
        created_at=doc.created_at,
        created_by_name=_user_name(db, doc.created_by),
        discarded_at=doc.discarded_at,
        discard_reason=doc.discard_reason,
        link_count=link_count,
        frozen=link_count > 0 and svc.frozen(db, doc),
        discardable=doc.discarded_at is None and doc.first_linked_at is None,
        redacted_of_id=doc.redacted_of_id,
        version=doc.version,
    )


def _detail(db: Session, doc: Document, prefilled: list[str] | None = None) -> DocumentDetailOut:
    from app.services import periods

    links = []
    for lk, tx, acc, booking in svc.links_of_document(db, doc.id):
        finalized = booking is not None and booking.finalized_at is not None
        links.append(
            LinkOut(
                id=lk.id,
                transaction_id=tx.id,
                account_name=acc.name,
                booking_date=tx.booking_date,
                amount=tx.amount,
                counterparty_name=tx.counterparty_name,
                purpose=tx.purpose,
                split_position=lk.split_position,
                source=lk.source,
                receipt_number=booking.receipt_number if booking else None,
                removable=not finalized and periods.lock_on(db, tx.booking_date) is None,
            )
        )
    base = _out(db, doc, len(links))
    copies = [
        RedactedCopyOut(
            id=c.id, file_name=c.file_name, created_at=c.created_at, created_by_name=_user_name(db, c.created_by)
        )
        for c in db.scalars(
            select(Document)
            .where(Document.redacted_of_id == doc.id, Document.discarded_at.is_(None))
            .order_by(Document.created_at)
        )
    ]
    return DocumentDetailOut(**base.model_dump(), links=links, prefilled=prefilled or [], redacted_copies=copies)


def _load(db: Session, doc_id: uuid.UUID) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise not_found()
    return doc


# ------------------------------------------------------------------------------------------- Endpunkte


@router.get("/documents", response_model=DocumentListOut)
def list_documents(
    status: Literal["inbox", "linked"] | None = Query(default=None),
    doc_type: Literal["invoice", "delivery_note", "bank_statement", "payment_proof", "funding_notice", "other"]
    | None = Query(default=None),
    account_id: uuid.UUID | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    include_discarded: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    _: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> DocumentListOut:
    f = svc.DocumentFilter(status, doc_type, account_id, date_from, date_to, (q or "").strip() or None,
                           include_discarded)  # fmt: skip
    rows, total, counts = svc.list_documents(db, f, offset=offset, limit=limit)
    return DocumentListOut(items=[_out(db, d, n) for d, n in rows], total=total, counts=counts)


def _form_meta(**values: object) -> svc.DocumentMeta:
    clean = {k: (v if not (isinstance(v, str) and v.strip() == "") else None) for k, v in values.items()}
    try:
        return svc.DocumentMeta(**clean)
    except ValidationError as exc:
        errors = {str(e["loc"][0]) if e["loc"] else "_": e["msg"] for e in exc.errors()}
        raise bad_request("Bitte die markierten Angaben prüfen.", errors) from None


@router.post("/documents", response_model=DocumentDetailOut, status_code=201)
async def upload(
    file: UploadFile = File(...),
    doc_type: str | None = Form(default=None),
    number: str | None = Form(default=None),
    doc_date: str | None = Form(default=None),
    issuer: str | None = Form(default=None),
    description: str | None = Form(default=None),
    amount: str | None = Form(default=None),
    account_id: str | None = Form(default=None),
    statement_number: str | None = Form(default=None),
    period_from: str | None = Form(default=None),
    period_to: str | None = Form(default=None),
    opening_balance: str | None = Form(default=None),
    closing_balance: str | None = Form(default=None),
    transaction_id: uuid.UUID | None = Form(default=None),
    split_position: int | None = Form(default=None),
    redacted_of: uuid.UUID | None = Form(default=None),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    """Beleg hochladen: Virenprüfung, Inhaltsprüfung, verschlüsselte Ablage; optional direkt mit einem Umsatz
    verknüpfen. Bei einer E-Rechnung werden leere Angaben aus der Datei vorbelegt (P-11)."""
    meta = _form_meta(
        doc_type=doc_type, number=number, doc_date=doc_date, issuer=issuer, description=description, amount=amount,
        account_id=account_id, statement_number=statement_number, period_from=period_from, period_to=period_to,
        opening_balance=opening_balance, closing_balance=closing_balance,
    )  # fmt: skip
    data = await file.read(dd.MAX_FILE_BYTES + 1)
    if len(data) > dd.MAX_FILE_BYTES:
        raise bad_request(f"Die Datei ist größer als {dd.MAX_FILE_BYTES // (1024 * 1024)} MB.", code="file_rejected")
    if not data:
        raise bad_request("Die Datei ist leer.", code="file_rejected")
    try:
        result = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Die Virenprüfung ist gerade nicht verfügbar. Bitte später erneut versuchen.", code="scanner_unavailable"
        ) from None
    if not result.clean:
        audit.record(db, "documents.rejected", principal.actor, details={"signature": result.signature})
        db.commit()
        raise bad_request("Die Virenprüfung hat die Datei abgelehnt.", code="virus_found")
    original = _load(db, redacted_of) if redacted_of else None
    doc, prefill = svc.create(
        db, data, file.filename or "", meta, principal.actor, transaction_id=transaction_id,
        split_position=split_position, redacted_of=original,
    )  # fmt: skip
    key = doc.storage_key
    try:
        db.commit()
    except Exception:
        db.rollback()
        svc.remove_file(key)
        raise
    db.refresh(doc)
    return _detail(db, doc, prefill.fields if prefill else None)


@router.get("/documents/{doc_id}", response_model=DocumentDetailOut)
def get_document(doc_id: uuid.UUID, _: Principal = Depends(_view), db: Session = Depends(get_db)) -> DocumentDetailOut:
    return _detail(db, _load(db, doc_id))


@router.put("/documents/{doc_id}", response_model=DocumentDetailOut)
def update_document(
    doc_id: uuid.UUID, body: svc.DocumentUpdate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> DocumentDetailOut:
    doc = _load(db, doc_id)
    with _guard(db):
        svc.update(db, doc, body, principal.actor)
    return _detail(db, doc)


@router.get("/documents/{doc_id}/file")
def download(
    doc_id: uuid.UUID,
    inline: bool = Query(default=False),
    principal: Principal = Depends(_view),
    db: Session = Depends(get_db),
) -> Response:
    """Originaldatei unverändert. Vorschau im Browser nur für PDF und Bilder; Office-Dateien nur zum Herunterladen."""
    doc = _load(db, doc_id)
    data = svc.read_file(doc)
    show = inline and doc.kind in dd.PREVIEWABLE
    audit.record(
        db, "documents.downloaded", principal.actor, object_type="document", object_id=doc.id,
        details={"inline": show},
    )  # fmt: skip
    db.commit()
    disposition = "inline" if show else "attachment"
    return Response(
        content=data,
        media_type=doc.mime_type if show else "application/octet-stream",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(doc.file_name)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'",
            "Cache-Control": "private, no-store",
        },
    )


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    split_position: int | None = Field(default=None, ge=1)


@router.post("/documents/{doc_id}/links", response_model=DocumentDetailOut)
def add_link(
    doc_id: uuid.UUID, body: LinkIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> DocumentDetailOut:
    doc = _load(db, doc_id)
    tx = db.get(AccountTransaction, body.transaction_id)
    if tx is None:
        raise bad_request("Der Umsatz existiert nicht.")
    with _guard(db):
        svc.link(db, doc, tx, body.split_position, principal.actor)
    return _detail(db, doc)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


@router.post("/documents/{doc_id}/links/{link_id}/remove", response_model=DocumentDetailOut)
def remove_link(
    doc_id: uuid.UUID,
    link_id: uuid.UUID,
    body: ReasonIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = _load(db, doc_id)
    lk = db.get(DocumentLink, link_id)
    if lk is None or lk.document_id != doc.id:
        raise not_found()
    with _guard(db):
        svc.unlink(db, lk, body.reason, principal.actor)
    return _detail(db, doc)


class DiscardIn(ReasonIn):
    version: int


@router.post("/documents/{doc_id}/discard", response_model=DocumentDetailOut)
def discard(
    doc_id: uuid.UUID, body: DiscardIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> DocumentDetailOut:
    doc = _load(db, doc_id)
    with _guard(db):
        key = svc.discard(db, doc, body.reason, body.version, principal.actor)
    svc.remove_file(key)
    return _detail(db, doc)


# ---------------------------------------------------------------------------------- Belege eines Umsatzes


class TransactionDocOut(BaseModel):
    link_id: uuid.UUID
    document_id: uuid.UUID
    type_label: str
    doc_type: str
    number: str | None
    doc_date: date | None
    issuer: str | None
    file_name: str
    kind: str
    previewable: bool
    split_position: int | None
    source: str
    statement_number: str | None


class TransactionReceiptsOut(BaseModel):
    transaction_id: uuid.UUID
    receipt_status: str
    exemption_reason: str | None
    documents: list[TransactionDocOut]
    #: Lösen bzw. „nicht nötig“ ändern möglich (nicht festgeschrieben, Zeitraum offen)
    editable: bool


def _receipts(db: Session, tx: AccountTransaction) -> TransactionReceiptsOut:
    from app.services import accounting, periods

    booking = accounting.active_booking(db, tx.id)
    editable = (booking is None or booking.finalized_at is None) and periods.lock_on(db, tx.booking_date) is None
    ex = db.get(ReceiptExemption, tx.id)
    docs = [
        TransactionDocOut(
            link_id=lk.id,
            document_id=d.id,
            type_label=svc.TYPE_LABELS[d.doc_type],
            doc_type=d.doc_type,
            number=d.number,
            doc_date=d.doc_date,
            issuer=d.issuer,
            file_name=d.file_name,
            kind=d.kind,
            previewable=d.kind in dd.PREVIEWABLE,
            split_position=lk.split_position,
            source=lk.source,
            statement_number=d.statement_number,
        )
        for lk, d in svc.links_of_transaction(db, tx.id)
        if d.discarded_at is None
    ]
    return TransactionReceiptsOut(
        transaction_id=tx.id,
        receipt_status=svc.receipt_status(db, tx.id),
        exemption_reason=ex.reason if ex else None,
        documents=docs,
        editable=editable,
    )


def _tx(db: Session, tx_id: uuid.UUID) -> AccountTransaction:
    tx = db.get(AccountTransaction, tx_id)
    if tx is None:
        raise not_found()
    return tx


@router.get("/bookings/{tx_id}/receipts", response_model=TransactionReceiptsOut)
def transaction_receipts(
    tx_id: uuid.UUID, _: Principal = Depends(_view), db: Session = Depends(get_db)
) -> TransactionReceiptsOut:
    return _receipts(db, _tx(db, tx_id))


@router.put("/bookings/{tx_id}/receipt-exemption", response_model=TransactionReceiptsOut)
def set_exemption(
    tx_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> TransactionReceiptsOut:
    tx = _tx(db, tx_id)
    with _guard(db):
        svc.set_exemption(db, tx, body.reason, principal.actor)
    return _receipts(db, tx)


@router.delete("/bookings/{tx_id}/receipt-exemption", response_model=TransactionReceiptsOut)
def remove_exemption(
    tx_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> TransactionReceiptsOut:
    tx = _tx(db, tx_id)
    with _guard(db):
        svc.remove_exemption(db, tx, principal.actor)
    return _receipts(db, tx)
