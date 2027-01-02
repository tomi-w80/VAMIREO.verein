"""Belege: Ablage, Metadaten, Verknüpfung mit Umsätzen, Kontoauszüge und Belegstatus (Phase 0.5.2).

Regeln (docs/KONZEPT_PHASE_0.5.md §3.2, M-1 bis M-9):

- Die Originaldatei wird nach Virenprüfung und Inhaltsprüfung (Positivliste P-9) verschlüsselt in der
  Dokumentablage gespeichert und nie verändert oder ersetzt; dieselbe Datei (gleiche Prüfsumme) gibt es nur einmal.
- Verknüpft wird mit dem Umsatz bzw. der Kassenbuchung, optional mit einer Teilposition. Hinzufügen ist immer
  möglich; Lösen nur, solange die Buchung nicht festgeschrieben und der Zeitraum nicht abgeschlossen ist.
- Ein Kontoauszug (P-10) wird mit allen Umsätzen seines Kontos im Zeitraum verknüpft, auch mit später importierten.
- Belegstatus je Umsatz: vorhanden, fehlt oder nicht nötig (neutraler Umsatz oder „Beleg nicht nötig“ mit Grund).
  Ein Kontoauszug allein gilt nicht als Beleg, außer er wurde von Hand verknüpft.
- Ein Beleg, der noch nie verknüpft war, lässt sich mit Grund verwerfen (Fehlupload); danach nie mehr.
- E-Rechnungen werden gelesen und belegen leere Felder vor (P-11); Eingangsrechnungen werden erst mit der Zahlung
  gebucht und liegen bis dahin im Belegeingang (P-15).
"""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.errors import bad_request, conflict
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import receipt_files as dd
from app.models import (
    AccountTransaction,
    Booking,
    Document,
    DocumentLink,
    FinanceAccount,
    ProjectDocument,
    ReceiptExemption,
)
from app.services import accounting, audit, periods
from app.services.audit import Actor

DocType = Literal["invoice", "delivery_note", "bank_statement", "payment_proof", "funding_notice", "other"]
TYPE_LABELS = {
    "invoice": "Rechnung",
    "delivery_note": "Lieferschein",
    "bank_statement": "Kontoauszug",
    "payment_proof": "Zahlungsnachweis",
    "funding_notice": "Förderbescheid",
    "other": "Sonstiges",
}
RECEIPT_STATUSES = ("present", "missing", "not_needed")


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


# --------------------------------------------------------------------------------------------- Ablage


def _root() -> Path:
    return Path(get_settings().documents_dir)


def _context(doc_id: uuid.UUID) -> str:
    return f"document:{doc_id}"


def store(doc_id: uuid.UUID, data: bytes) -> str:
    """Datei verschlüsselt ablegen; liefert den Ablageort relativ zur Dokumentablage."""
    key = f"{doc_id.hex[:2]}/{doc_id}.bin"
    target = _root() / key
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        fh.write(crypto.encrypt_bytes(data, _context(doc_id)))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, target)
    return key


def remove_file(storage_key: str) -> None:
    (_root() / storage_key).unlink(missing_ok=True)


def read_file(doc: Document) -> bytes:
    if doc.purged_at is not None:
        raise bad_request("Die Originaldatei wurde nach dem Löschkonzept gelöscht.", code="file_purged")
    path = _root() / doc.storage_key
    if doc.discarded_at is not None or not path.exists():
        raise bad_request("Die Originaldatei ist nicht mehr vorhanden.", code="file_missing")
    data = crypto.decrypt_bytes(path.read_bytes(), _context(doc.id))
    if hashlib.sha256(data).hexdigest() != doc.sha256:
        raise bad_request("Die Originaldatei ist beschädigt (Prüfsumme stimmt nicht).", code="file_corrupt")
    return data


# ------------------------------------------------------------------------------------------ Metadaten


class DocumentMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_type: DocType | None = None
    number: str | None = Field(default=None, max_length=100)
    doc_date: date | None = None
    issuer: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    amount: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    account_id: uuid.UUID | None = None
    statement_number: str | None = Field(default=None, max_length=40)
    period_from: date | None = None
    period_to: date | None = None
    opening_balance: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    closing_balance: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def _period(self) -> DocumentMeta:
        if self.period_from and self.period_to and self.period_from > self.period_to:
            raise ValueError("Der Zeitraum beginnt nach seinem Ende.")
        return self


class DocumentUpdate(DocumentMeta):
    version: int


def _check_statement(db: Session, meta: DocumentMeta) -> dict[str, str]:
    errors: dict[str, str] = {}
    if meta.doc_type != "bank_statement":
        return errors
    if meta.account_id is None:
        errors["account_id"] = "Für einen Kontoauszug ist das Konto anzugeben."
    else:
        acc = db.get(FinanceAccount, meta.account_id)
        if acc is None or acc.kind != "bank":
            errors["account_id"] = "Kontoauszüge gehören zu einem Bankkonto."
    if meta.period_from is None:
        errors["period_from"] = "Pflichtangabe beim Kontoauszug"
    if meta.period_to is None:
        errors["period_to"] = "Pflichtangabe beim Kontoauszug"
    return errors


def _apply(doc: Document, meta: DocumentMeta) -> None:
    doc.doc_type = meta.doc_type or "other"
    doc.number = _clean(meta.number)
    doc.doc_date = meta.doc_date
    doc.issuer = _clean(meta.issuer)
    doc.description = _clean(meta.description)
    doc.amount = meta.amount
    statement = doc.doc_type == "bank_statement"
    doc.account_id = meta.account_id if statement else None
    doc.statement_number = _clean(meta.statement_number) if statement else None
    doc.period_from = meta.period_from if statement else None
    doc.period_to = meta.period_to if statement else None
    doc.opening_balance = meta.opening_balance if statement else None
    doc.closing_balance = meta.closing_balance if statement else None
    base = doc.period_to if statement else doc.doc_date
    doc.retain_until = dd.retain_until(base or berlin_today())


def _snapshot(doc: Document) -> dict[str, object]:
    keys = ("doc_type", "number", "doc_date", "issuer", "description", "amount", "account_id", "statement_number",
            "period_from", "period_to", "opening_balance", "closing_balance")  # fmt: skip
    return {k: (str(v) if v is not None else None) for k in keys for v in [getattr(doc, k)]}


@dataclass
class Prefill:
    syntax: str
    fields: list[str]


def create(
    db: Session,
    data: bytes,
    file_name: str,
    meta: DocumentMeta,
    actor: Actor,
    *,
    transaction_id: uuid.UUID | None = None,
    split_position: int | None = None,
    redacted_of: Document | None = None,
) -> tuple[Document, Prefill | None]:
    """Beleg anlegen (Datei bereits vom Virenscanner geprüft). Die Datei wird abgelegt; Aufrufer entfernt sie bei
    einem späteren Fehler mit ``remove_file``. Mit ``redacted_of`` entsteht eine geschwärzte Kopie (P-13): Sie
    übernimmt die Angaben des Originals, wird nie mit Umsätzen verknüpft und ersetzt das Original nur im
    Nachweispaket für die externe Vorlage."""
    if redacted_of is not None:
        if redacted_of.discarded_at is not None or redacted_of.redacted_of_id is not None:
            raise bad_request("Zu diesem Beleg lässt sich keine geschwärzte Kopie ablegen.")
        if transaction_id is not None:
            raise bad_request("Eine geschwärzte Kopie wird nicht mit Umsätzen verknüpft.")
        meta = DocumentMeta(
            doc_type=redacted_of.doc_type,
            number=redacted_of.number,
            doc_date=redacted_of.doc_date,
            issuer=redacted_of.issuer,
            description="Geschwärzte Kopie für die externe Vorlage"
            + (f": {meta.description}" if meta.description else ""),
            amount=redacted_of.amount,
            account_id=redacted_of.account_id,
            statement_number=redacted_of.statement_number,
            period_from=redacted_of.period_from,
            period_to=redacted_of.period_to,
            opening_balance=redacted_of.opening_balance,
            closing_balance=redacted_of.closing_balance,
        )
    try:
        kind = dd.detect(data)
    except dd.DocumentFileError as exc:
        raise bad_request(str(exc), code="file_rejected") from None
    sha = hashlib.sha256(data).hexdigest()
    dup = db.scalar(select(Document).where(Document.sha256 == sha, Document.discarded_at.is_(None)))
    if dup is not None:
        label = dup.number or dup.file_name
        raise bad_request(f"Diese Datei ist bereits als Beleg „{label}“ vorhanden.", code="duplicate")
    prefill: Prefill | None = None
    einv = dd.read_einvoice(kind, data) if redacted_of is None else None
    if einv is not None:
        filled: list[str] = []
        updates: dict[str, object] = {}
        if meta.doc_type is None:
            updates["doc_type"] = "invoice"
        for field, value in (("number", einv.number), ("issuer", einv.issuer),
                             ("doc_date", einv.issue_date), ("amount", einv.amount)):  # fmt: skip
            if value is not None and getattr(meta, field) in (None, ""):
                updates[field] = value
                filled.append(field)
        meta = meta.model_copy(update=updates)
        prefill = Prefill(einv.syntax, filled)
    errors = _check_statement(db, meta)
    if errors:
        raise bad_request("Bitte die markierten Angaben prüfen.", errors)
    doc_id = uuid7()
    doc = Document(
        id=doc_id,
        file_name=(_clean(file_name) or "beleg")[:255],
        kind=kind,
        mime_type=dd.MIME[kind],
        file_size=len(data),
        sha256=sha,
        storage_key=f"{doc_id.hex[:2]}/{doc_id}.bin",
        scanned_at=utcnow(),
        einvoice_syntax=einv.syntax if einv else None,
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    _apply(doc, meta)
    if redacted_of is not None:
        doc.redacted_of_id = redacted_of.id
        doc.retain_until = redacted_of.retain_until
    db.add(doc)
    db.flush()
    store(doc_id, data)
    audit.record(
        db,
        "documents.uploaded",
        actor,
        object_type="document",
        object_id=doc.id,
        details={
            "kind": kind,
            "sha256": sha,
            "size": len(data),
            "type": doc.doc_type,
            "einvoice": doc.einvoice_syntax,
            "redacted_of": str(redacted_of.id) if redacted_of else None,
        },  # fmt: skip
    )
    if doc.doc_type == "bank_statement" and redacted_of is None:
        link_statement_period(db, doc, actor)
    if transaction_id is not None:
        tx = db.get(AccountTransaction, transaction_id)
        if tx is None:
            raise bad_request("Der Umsatz existiert nicht.")
        link(db, doc, tx, split_position, actor)
    return doc, prefill


def frozen(db: Session, doc: Document) -> bool:
    """Angaben fest, sobald der Beleg an festgeschriebener Buchung oder in abgeschlossenem Zeitraum hängt."""
    rows = db.execute(
        select(AccountTransaction.booking_date, Booking.finalized_at)
        .join(DocumentLink, DocumentLink.transaction_id == AccountTransaction.id)
        .outerjoin(Booking, accounting.active_join())
        .where(DocumentLink.document_id == doc.id)
    ).all()
    return any(fin is not None or periods.lock_on(db, day) is not None for day, fin in rows)


def update(db: Session, doc: Document, body: DocumentUpdate, actor: Actor) -> Document:
    if body.version != doc.version:
        raise conflict()
    if doc.discarded_at is not None:
        raise bad_request("Der Beleg wurde verworfen.")
    if frozen(db, doc):
        raise bad_request(
            "Der Beleg gehört zu einer festgeschriebenen Buchung oder einem abgeschlossenen Zeitraum; seine Angaben "
            "lassen sich nicht mehr ändern."
        )
    meta = DocumentMeta(**body.model_dump(exclude={"version"}))
    if meta.doc_type is None:
        meta = meta.model_copy(update={"doc_type": doc.doc_type})
    errors = _check_statement(db, meta)
    if errors:
        raise bad_request("Bitte die markierten Angaben prüfen.", errors)
    before = _snapshot(doc)
    was_statement = (doc.doc_type, doc.account_id, doc.period_from, doc.period_to)
    _apply(doc, meta)
    doc.updated_by = actor.user_id
    db.flush()
    if (doc.doc_type, doc.account_id, doc.period_from, doc.period_to) != was_statement:
        # Zeitraum eines Kontoauszugs geändert: automatische Verknüpfungen neu bilden
        for lk in db.scalars(select(DocumentLink).where(DocumentLink.document_id == doc.id,
                                                        DocumentLink.source == "statement")):  # fmt: skip
            db.delete(lk)
        db.flush()
        if doc.doc_type == "bank_statement":
            link_statement_period(db, doc, actor)
    after = _snapshot(doc)
    changed = {k: [before[k], after[k]] for k in after if before[k] != after[k]}
    audit.record(db, "documents.updated", actor, object_type="document", object_id=doc.id, details=changed)
    return doc


# --------------------------------------------------------------------------------------- Verknüpfungen


def _split_count(db: Session, tx_id: uuid.UUID) -> int:
    booking = accounting.active_booking(db, tx_id)
    return len(accounting.splits_of(db, booking.id)) if booking else 0


def link(
    db: Session,
    doc: Document,
    tx: AccountTransaction,
    split_position: int | None,
    actor: Actor,
    *,
    source: str = "manual",
) -> DocumentLink | None:
    if doc.discarded_at is not None:
        raise bad_request("Der Beleg wurde verworfen.")
    if doc.redacted_of_id is not None:
        raise bad_request("Eine geschwärzte Kopie wird nicht mit Umsätzen verknüpft; bitte das Original verwenden.")
    existing = db.scalar(
        select(DocumentLink).where(DocumentLink.document_id == doc.id, DocumentLink.transaction_id == tx.id)
    )
    if existing is not None:
        if source == "statement":
            return None
        raise bad_request("Der Beleg ist mit diesem Umsatz bereits verknüpft.")
    if split_position is not None and not 1 <= split_position <= _split_count(db, tx.id):
        raise bad_request("Diese Teilposition gibt es nicht.", {"split_position": "Teilposition nicht vorhanden"})
    lk = DocumentLink(
        document_id=doc.id, transaction_id=tx.id, split_position=split_position, source=source,
        created_by=actor.user_id,
    )  # fmt: skip
    db.add(lk)
    if doc.first_linked_at is None:
        doc.first_linked_at = utcnow()
    db.flush()
    if source == "manual":
        audit.record(
            db,
            "documents.linked",
            actor,
            object_type="document",
            object_id=doc.id,
            details={"transaction_id": str(tx.id), "split_position": split_position},
        )
    return lk


def unlink(db: Session, lk: DocumentLink, reason: str, actor: Actor) -> None:
    reason = (reason or "").strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtangabe"})
    tx = db.get(AccountTransaction, lk.transaction_id)
    assert tx is not None
    booking = accounting.active_booking(db, tx.id)
    if booking is not None and booking.finalized_at is not None:
        raise bad_request("Die Buchung ist festgeschrieben; der Beleg bleibt verknüpft.")
    periods.ensure_open(db, tx.booking_date)
    audit.record(
        db,
        "documents.unlinked",
        actor,
        object_type="document",
        object_id=lk.document_id,
        details={"transaction_id": str(tx.id), "source": lk.source, "reason": reason},
    )
    db.delete(lk)
    db.flush()


def link_statement_period(db: Session, doc: Document, actor: Actor) -> int:
    """Kontoauszug mit allen Umsätzen seines Kontos im Zeitraum verknüpfen (P-10)."""
    if doc.doc_type != "bank_statement" or doc.discarded_at is not None or doc.redacted_of_id is not None:
        return 0
    txs = db.scalars(
        select(AccountTransaction).where(
            AccountTransaction.account_id == doc.account_id,
            AccountTransaction.booking_date >= doc.period_from,
            AccountTransaction.booking_date <= doc.period_to,
        )
    ).all()
    n = sum(1 for tx in txs if link(db, doc, tx, None, actor, source="statement") is not None)
    if n:
        audit.record(
            db, "documents.statement_linked", actor, object_type="document", object_id=doc.id, details={"count": n}
        )
    return n


def relink_statements(db: Session, account_id: uuid.UUID, days: set[date], actor: Actor) -> int:
    """Nach dem Import neuer Umsätze: passende Kontoauszüge des Kontos verknüpfen."""
    if not days:
        return 0
    docs = db.scalars(
        select(Document).where(
            Document.doc_type == "bank_statement",
            Document.discarded_at.is_(None),
            Document.redacted_of_id.is_(None),
            Document.account_id == account_id,
            Document.period_from <= max(days),
            Document.period_to >= min(days),
        )
    ).all()
    return sum(link_statement_period(db, d, actor) for d in docs)


def discard(db: Session, doc: Document, reason: str, version: int, actor: Actor) -> str:
    """Nie verknüpften Beleg verwerfen (Fehlupload); liefert den Ablageort zum Entfernen nach dem Commit."""
    if version != doc.version:
        raise conflict()
    reason = (reason or "").strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtangabe"})
    if doc.discarded_at is not None:
        raise bad_request("Der Beleg wurde bereits verworfen.")
    if doc.first_linked_at is not None:
        raise bad_request("Der Beleg war schon mit einem Umsatz verknüpft und lässt sich nicht mehr verwerfen.")
    doc.discarded_at = utcnow()
    doc.discarded_by = actor.user_id
    doc.discard_reason = reason
    db.flush()
    audit.record(
        db, "documents.discarded", actor, object_type="document", object_id=doc.id,
        details={"sha256": doc.sha256, "reason": reason},
    )  # fmt: skip
    return doc.storage_key


# --------------------------------------------------------------------------------------- Belegstatus


def _counts_as_receipt():  # noqa: ANN202 – SQL-Bedingung
    return exists().where(
        DocumentLink.transaction_id == AccountTransaction.id,
        DocumentLink.document_id == Document.id,
        Document.discarded_at.is_(None),
        or_(Document.doc_type != "bank_statement", DocumentLink.source == "manual"),
    )


def receipt_expr():  # noqa: ANN201 – SQL-Ausdruck für den Belegstatus eines Umsatzes
    return case(
        (_counts_as_receipt(), "present"),
        (accounting.neutral_expr(), "not_needed"),
        (exists().where(ReceiptExemption.transaction_id == AccountTransaction.id), "not_needed"),
        else_="missing",
    )


def receipt_status(db: Session, tx_id: uuid.UUID) -> str:
    return str(db.scalar(select(receipt_expr()).select_from(AccountTransaction).where(AccountTransaction.id == tx_id)))


def receipt_statuses(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not tx_ids:
        return {}
    return dict(
        db.execute(select(AccountTransaction.id, receipt_expr()).where(AccountTransaction.id.in_(tx_ids)))
        .tuples()
        .all()
    )


def set_exemption(db: Session, tx: AccountTransaction, reason: str, actor: Actor) -> ReceiptExemption:
    reason = (reason or "").strip()
    if not reason:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtangabe"})
    periods.ensure_open(db, tx.booking_date)
    ex = db.get(ReceiptExemption, tx.id)
    if ex is None:
        ex = ReceiptExemption(transaction_id=tx.id, reason=reason[:300], created_by=actor.user_id)
        db.add(ex)
    else:
        ex.reason = reason[:300]
    db.flush()
    audit.record(
        db, "documents.exemption_set", actor, object_type="account_transaction", object_id=tx.id,
        details={"reason": reason},
    )  # fmt: skip
    return ex


def remove_exemption(db: Session, tx: AccountTransaction, actor: Actor) -> None:
    ex = db.get(ReceiptExemption, tx.id)
    if ex is None:
        return
    periods.ensure_open(db, tx.booking_date)
    db.delete(ex)
    db.flush()
    audit.record(db, "documents.exemption_removed", actor, object_type="account_transaction", object_id=tx.id)


# ------------------------------------------------------------------------------------------- Abfragen


def links_of_transaction(db: Session, tx_id: uuid.UUID) -> list[tuple[DocumentLink, Document]]:
    return list(
        db.execute(
            select(DocumentLink, Document)
            .join(Document, Document.id == DocumentLink.document_id)
            .where(DocumentLink.transaction_id == tx_id)
            .order_by(Document.doc_type == "bank_statement", DocumentLink.created_at)
        )
        .tuples()
        .all()
    )


def links_of_document(db: Session, doc_id: uuid.UUID):  # noqa: ANN201 – Zeilen mit Umsatz, Konto, Buchung
    return db.execute(
        select(DocumentLink, AccountTransaction, FinanceAccount, Booking)
        .join(AccountTransaction, AccountTransaction.id == DocumentLink.transaction_id)
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .outerjoin(Booking, accounting.active_join())
        .where(DocumentLink.document_id == doc_id)
        .order_by(AccountTransaction.booking_date, AccountTransaction.created_at)
    ).all()


@dataclass
class DocumentFilter:
    status: str | None = None  # inbox, linked
    doc_type: str | None = None
    account_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    search: str | None = None
    include_discarded: bool = False


def _link_count():  # noqa: ANN202
    return select(func.count(DocumentLink.id)).where(DocumentLink.document_id == Document.id).scalar_subquery()


def list_documents(
    db: Session, f: DocumentFilter, *, offset: int = 0, limit: int = 200
) -> tuple[list[tuple[Document, int]], int, dict[str, int]]:
    count = _link_count()
    # geschwärzte Kopien erscheinen nur beim Original, nicht in der Belegliste
    stmt: Select = select(Document, count.label("links")).where(Document.redacted_of_id.is_(None))
    if not f.include_discarded:
        stmt = stmt.where(Document.discarded_at.is_(None))
    if f.doc_type:
        stmt = stmt.where(Document.doc_type == f.doc_type)
    if f.account_id:
        stmt = stmt.where(Document.account_id == f.account_id)
    if f.date_from:
        stmt = stmt.where(func.coalesce(Document.doc_date, Document.period_to) >= f.date_from)
    if f.date_to:
        stmt = stmt.where(func.coalesce(Document.doc_date, Document.period_from) <= f.date_to)
    if f.search:
        like = f"%{f.search.strip()}%"
        stmt = stmt.where(
            or_(
                Document.number.ilike(like),
                Document.issuer.ilike(like),
                Document.file_name.ilike(like),
                Document.description.ilike(like),
                Document.statement_number.ilike(like),
            )
        )
    original = Document.redacted_of_id.is_(None)
    # Belegeingang: weder mit einem Umsatz verknüpft noch als Unterlage eines Förderprojekts abgelegt (0.5.4)
    unused = and_(
        ~exists().where(DocumentLink.document_id == Document.id),
        ~exists().where(ProjectDocument.document_id == Document.id),
    )
    inbox = and_(original, Document.discarded_at.is_(None), unused)
    counts = {
        "inbox": db.scalar(select(func.count()).select_from(Document).where(inbox)) or 0,
        "all": db.scalar(select(func.count()).select_from(Document).where(original, Document.discarded_at.is_(None)))
        or 0,
    }
    if f.status == "inbox":
        stmt = stmt.where(unused)
    elif f.status == "linked":
        stmt = stmt.where(exists().where(DocumentLink.document_id == Document.id))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.order_by(Document.created_at.desc()).offset(offset).limit(limit)).tuples().all()
    return list(rows), total, counts
