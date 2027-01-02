"""Löschliste für Buchhaltungsunterlagen (0.9.3, TA-X06, OE-15, Entscheidungen LB-1 bis LB-4).

Aufbewahrungsfristen, jeweils ab dem Ende des Kalenderjahres:

- 8 Jahre: Rechnungen (samt PDF, E-Rechnung, Versand), Kontoumsätze und Buchungstexte, Kontoauszug-Importe, Belege,
  Lastschriftstapel und Mahnschreiben. Fällig am 1. Januar des neunten Folgejahres.
- 10 Jahre: Zuwendungen und Doppel der Zuwendungsbestätigungen (LB-3). Fällig am 1. Januar des elften Folgejahres.

Die Löschliste zeigt einen Eintrag je Kalenderjahr mit den Anzahlen je Art (LB-1); Vorschlag und Freigabe durch zwei
Personen wie bei allen Einträgen der Löschliste. Unterlagen, die an einem Förderprojekt mit noch nicht abgelaufenem
„Aufbewahren bis“ hängen, bleiben ausgelassen und werden später fällig.

Bei der Ausführung werden Dateien (PDF, E-Rechnung, Originaldatei des Belegs, Lastschriftdatei, Auszugsdatei) und der
Personenbezug (Name, Anschrift, IBAN, Verwendungszweck, E-Mail-Adressen, Bemerkungen) gelöscht und die Verknüpfung
zum Kontakt entfernt (LB-2). Beträge, Daten, Nummern, Beitragsart und Klassifikation bleiben für Auswertungen
erhalten. Jahresabschlüsse enthalten keine Personendaten und werden nicht gelöscht (LB-4).

Die Schutz-Trigger der Datenbank lassen die Bereinigung nur mit der transaktionslokalen Einstellung
``verein.retention_purge = 'on'`` zu (Migration 0036); sie wird am Ende wieder ausgeschaltet.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import Select, and_, delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import (
    AccountTransaction,
    AccountTransfer,
    Booking,
    BookingSplit,
    DirectDebitBatch,
    DirectDebitItem,
    Document,
    DocumentLink,
    Donation,
    DonationReceipt,
    DonationReceiptDelivery,
    DonationReceiptItem,
    DunningDelivery,
    DunningLetter,
    EInvoiceDocument,
    EmailMessage,
    Invoice,
    InvoiceDeferral,
    InvoiceDelivery,
    PaymentAllocation,
    Project,
    ProjectDocument,
    ReceivableSettlement,
    RenderedDocument,
    StatementImport,
    StatementImportRow,
)
from app.services import finance as fin

#: Aufbewahrung der Buchhaltungsunterlagen (OE-15)
RECORD_YEARS = 8
#: Aufbewahrung von Zuwendungen und Zuwendungsbestätigungen (LB-3)
DONATION_YEARS = 10
#: Ersatztext für Pflichtfelder mit möglichem Personenbezug
PURGED_TEXT = "Bereinigt nach dem Löschkonzept"
#: Ersatz für Dateinamen
PURGED_FILE = "(gelöscht)"
#: Speicherpfade der Belegdateien, die nach dem Commit entfernt werden (``remove_pending_files``)
FILES_KEY = "records_retention.remove_files"

LABELS = {
    "invoices": "Rechnungen",
    "transactions": "Kontoumsätze",
    "imports": "Kontoauszug-Importe",
    "documents": "Belege",
    "batches": "Lastschriftstapel",
    "letters": "Mahnschreiben",
    "donations": "Zuwendungen",
    "receipts": "Zuwendungsbestätigungen",
}
#: Arten mit 10 Jahren Aufbewahrung
LONG_KINDS = ("donations", "receipts")


def due_on(year: int, kind: str) -> date:
    """Fälligkeit der Unterlagen eines Kalenderjahres: 1. Januar nach Ablauf der Frist."""
    years = DONATION_YEARS if kind in LONG_KINDS else RECORD_YEARS
    return date(year + years + 1, 1, 1)


def year_key(year: int) -> uuid.UUID:
    """Schlüssel eines Jahreseintrags in der Löschliste (Jahre haben keine eigene Kennung)."""
    return uuid.UUID(int=year)


def _year(col: Any) -> Any:
    return func.extract("year", col)


def _berlin_year(col: Any) -> Any:
    return func.extract("year", func.timezone("Europe/Berlin", col))


# ------------------------------------------------------------------------------------------ Förderprojekte


def _protected_transactions(today: date) -> Select[Any]:
    """Umsätze mit Teilpositionen eines Projekts, dessen „Aufbewahren bis“ noch nicht abgelaufen ist."""
    return (
        select(Booking.transaction_id)
        .join(BookingSplit, BookingSplit.booking_id == Booking.id)
        .join(Project, Project.id == BookingSplit.project_id)
        .where(Booking.superseded_at.is_(None), Project.retain_until.is_not(None), Project.retain_until >= today)
    )


def _protected_documents(today: date) -> Any:
    linked = select(DocumentLink.document_id).where(DocumentLink.transaction_id.in_(_protected_transactions(today)))
    attached = (
        select(ProjectDocument.document_id)
        .join(Project, Project.id == ProjectDocument.project_id)
        .where(Project.retain_until.is_not(None), Project.retain_until >= today)
    )
    return linked.union(attached)


def _protected_imports(today: date) -> Select[Any]:
    return select(AccountTransaction.import_id).where(
        AccountTransaction.import_id.is_not(None), AccountTransaction.id.in_(_protected_transactions(today))
    )


# ------------------------------------------------------------------------------------------ Auswahl je Jahr


def _items(kind: str, year: int, today: date) -> Select[Any]:
    """Kennungen der noch nicht bereinigten Unterlagen einer Art aus einem Kalenderjahr."""
    if kind == "invoices":
        return select(Invoice.id).where(
            Invoice.purged_at.is_(None),
            Invoice.status.in_(("finalized", "cancelled", "discarded")),
            _year(Invoice.invoice_date) == year,
        )
    if kind == "transactions":
        return select(AccountTransaction.id).where(
            AccountTransaction.purged_at.is_(None),
            _year(AccountTransaction.booking_date) == year,
            AccountTransaction.id.not_in(_protected_transactions(today)),
        )
    if kind == "imports":
        return select(StatementImport.id).where(
            StatementImport.purged_at.is_(None),
            _berlin_year(StatementImport.created_at) == year,
            StatementImport.id.not_in(_protected_imports(today)),
        )
    if kind == "documents":
        # Die Frist steht am Beleg: 31.12. des achten Jahres nach dem Belegjahr
        return select(Document.id).where(
            Document.purged_at.is_(None),
            Document.retain_until >= date(year + RECORD_YEARS, 1, 1),
            Document.retain_until <= date(year + RECORD_YEARS, 12, 31),
            Document.retain_until < today,
            Document.id.not_in(_protected_documents(today)),
        )
    if kind == "batches":
        return select(DirectDebitBatch.id).where(
            DirectDebitBatch.purged_at.is_(None),
            DirectDebitBatch.status.in_(("booked", "cancelled")),
            _year(DirectDebitBatch.collection_date) == year,
        )
    if kind == "letters":
        return select(DunningLetter.id).where(
            DunningLetter.purged_at.is_(None),
            DunningLetter.status.in_(("released", "discarded")),
            _year(func.coalesce(DunningLetter.letter_date, func.date(DunningLetter.created_at))) == year,
        )
    if kind == "donations":
        return select(Donation.id).where(Donation.purged_at.is_(None), _year(Donation.donation_date) == year)
    if kind == "receipts":
        return select(DonationReceipt.id).where(
            DonationReceipt.purged_at.is_(None),
            DonationReceipt.status.in_(("released", "cancelled", "discarded")),
            DonationReceipt.year == year,
        )
    raise AssertionError(kind)  # pragma: no cover


def _years(db: Session, today: date) -> set[int]:
    """Kalenderjahre, in denen noch nicht bereinigte Unterlagen liegen, deren Frist abgelaufen sein kann."""
    short_max, long_max = today.year - RECORD_YEARS - 1, today.year - DONATION_YEARS - 1
    years: set[int] = set()
    for stmt, limit in (
        (select(_year(Invoice.invoice_date)).where(Invoice.purged_at.is_(None)), short_max),
        (select(_year(AccountTransaction.booking_date)).where(AccountTransaction.purged_at.is_(None)), short_max),
        (select(_berlin_year(StatementImport.created_at)).where(StatementImport.purged_at.is_(None)), short_max),
        (select(_year(Document.retain_until) - RECORD_YEARS).where(Document.purged_at.is_(None)), short_max),
        (select(_year(DirectDebitBatch.collection_date)).where(DirectDebitBatch.purged_at.is_(None)), short_max),
        (
            select(_year(func.coalesce(DunningLetter.letter_date, func.date(DunningLetter.created_at)))).where(
                DunningLetter.purged_at.is_(None)
            ),
            short_max,
        ),
        (select(_year(Donation.donation_date)).where(Donation.purged_at.is_(None)), long_max),
        (select(DonationReceipt.year).where(DonationReceipt.purged_at.is_(None)), long_max),
    ):
        years.update(int(y) for y in db.scalars(stmt.distinct()) if y is not None and int(y) <= limit)
    return years


@dataclass
class YearRecords:
    year: int
    due_on: date
    counts: dict[str, int]
    blockers: list[str] = field(default_factory=list)

    @property
    def basis(self) -> str:
        parts = [f"Unterlagen des Jahres {self.year}: Aufbewahrung {RECORD_YEARS} Jahre bis 31.12.{self.year + 8}"]
        if any(self.counts.get(k) for k in LONG_KINDS):
            parts.append(f"Zuwendungen {DONATION_YEARS} Jahre bis 31.12.{self.year + DONATION_YEARS}")
        return "; ".join(parts)


def _count(db: Session, stmt: Select[Any]) -> int:
    return int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)


def _blockers(db: Session, year: int, today: date, counts: dict[str, int]) -> list[str]:
    """Offene Vorgänge des Jahres, die vor der Bereinigung zu erledigen sind (Festlegung 0.9.3)."""
    out: list[str] = []
    short_due = due_on(year, "invoices") <= today
    if short_due:
        drafts = _count(
            db,
            select(Invoice.id).where(
                Invoice.purged_at.is_(None),
                Invoice.status.in_(("draft", "approved")),
                _year(Invoice.invoice_date) == year,
            ),
        )
        if drafts:
            out.append(f"{drafts} Rechnungsentwürfe aus {year} (verwerfen oder festschreiben)")
        finalized = list(
            db.scalars(
                select(Invoice).where(
                    Invoice.purged_at.is_(None), Invoice.status == "finalized", _year(Invoice.invoice_date) == year
                )
            )
        )
        sums = fin.receivable_sums(db, [i.id for i in finalized])
        open_count = sum(1 for i in finalized if sums[i.id].open_amount(i.total) > 0)
        if open_count:
            out.append(
                f"{open_count} Rechnungen aus {year} mit offenem Betrag (Zahlung zuordnen, erlassen oder ausbuchen)"
            )
        unfinished = _count(
            db,
            select(Booking.id)
            .join(AccountTransaction, AccountTransaction.id == Booking.transaction_id)
            .where(
                Booking.superseded_at.is_(None),
                Booking.finalized_at.is_(None),
                AccountTransaction.purged_at.is_(None),
                _year(AccountTransaction.booking_date) == year,
                AccountTransaction.id.not_in(_protected_transactions(today)),
            ),
        )
        if unfinished:
            out.append(f"{unfinished} Buchungen aus {year} sind nicht festgeschrieben")
        batches = _count(
            db,
            select(DirectDebitBatch.id).where(
                DirectDebitBatch.purged_at.is_(None),
                DirectDebitBatch.status.in_(("prepared", "approved", "exported")),
                _year(DirectDebitBatch.collection_date) == year,
            ),
        )
        if batches:
            out.append(f"{batches} Lastschriftstapel aus {year} sind nicht abgeschlossen")
        letters = _count(
            db,
            select(DunningLetter.id).where(
                DunningLetter.status == "draft", _berlin_year(DunningLetter.created_at) == year
            ),
        )
        if letters:
            out.append(f"{letters} Mahnungsentwürfe aus {year} (verwerfen)")
    if due_on(year, "receipts") <= today:
        drafts = _count(
            db,
            select(DonationReceipt.id).where(DonationReceipt.status == "draft", DonationReceipt.year == year),
        )
        if drafts:
            out.append(f"{drafts} Entwürfe von Zuwendungsbestätigungen für {year} (verwerfen)")
    return out


def year_records(db: Session, year: int, today: date) -> YearRecords | None:
    """Fällige Unterlagen eines Kalenderjahres; None, wenn nichts (mehr) fällig ist."""
    counts: dict[str, int] = {}
    due_dates: list[date] = []
    for kind in LABELS:
        d = due_on(year, kind)
        if d > today:
            continue
        n = _count(db, _items(kind, year, today))
        if n:
            counts[kind] = n
            due_dates.append(d)
    if not counts:
        return None
    return YearRecords(year, min(due_dates), counts, _blockers(db, year, today, counts))


def candidates(db: Session, today: date, *, year: int | None = None) -> list[YearRecords]:
    years = [year] if year is not None else sorted(_years(db, today))
    return [r for y in years if (r := year_records(db, y, today)) is not None]


# ------------------------------------------------------------------------------------------ Ausführung


def _rows(db: Session, stmt: Any) -> int:
    return int(getattr(db.execute(stmt, execution_options={"synchronize_session": False}), "rowcount", 0) or 0)


def _delete_emails(db: Session, related_type: str, ids: list[uuid.UUID], extra_ids: list[uuid.UUID]) -> int:
    conds = [EmailMessage.related_type == related_type, EmailMessage.related_id.in_([str(i) for i in ids])]
    stmt = delete(EmailMessage).where(or_(and_(*conds), EmailMessage.id.in_(extra_ids)))
    return _rows(db, stmt)


def _mail_ids(db: Session, model: Any, fk: Any, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    return [m for m in db.scalars(select(model.email_message_id).where(fk.in_(ids))) if m is not None]


def purge_year(db: Session, year: int, today: date) -> dict[str, int]:
    """Fällige Unterlagen eines Jahres bereinigen. Die Belegdateien werden erst nach dem Commit entfernt."""
    now = utcnow()
    ids = {
        kind: list(db.scalars(_items(kind, year, today))) for kind in LABELS if due_on(year, kind) <= today
    }  # fmt: skip
    db.execute(text("SELECT set_config('verein.retention_purge', 'on', true)"))
    result: dict[str, int] = {}
    if inv := ids.get("invoices"):
        mails = _mail_ids(db, InvoiceDelivery, InvoiceDelivery.invoice_id, inv)
        _rows(db, update(InvoiceDelivery).where(InvoiceDelivery.invoice_id.in_(inv)).values(
            reason=None, error=None, email_message_id=None))  # fmt: skip
        # Lieferungen per E-Mail brauchen eine Adresse (CHECK); sie wird durch einen leeren Text ersetzt
        _rows(
            db,
            update(InvoiceDelivery)
            .where(InvoiceDelivery.invoice_id.in_(inv), InvoiceDelivery.to_address.is_not(None))
            .values(to_address=""),
        )
        result["emails"] = result.get("emails", 0) + _delete_emails(db, "invoice", inv, mails)
        result["files"] = _rows(db, delete(RenderedDocument).where(RenderedDocument.invoice_id.in_(inv))) + _rows(
            db, delete(EInvoiceDocument).where(EInvoiceDocument.invoice_id.in_(inv))
        )
        _rows(db, update(ReceivableSettlement).where(ReceivableSettlement.invoice_id.in_(inv)).values(
            reason=PURGED_TEXT))  # fmt: skip
        _rows(db, update(ReceivableSettlement).where(ReceivableSettlement.invoice_id.in_(inv),
                                                     ReceivableSettlement.revoke_reason.is_not(None)).values(
            revoke_reason=PURGED_TEXT))  # fmt: skip
        _rows(db, update(InvoiceDeferral).where(InvoiceDeferral.invoice_id.in_(inv)).values(reason=PURGED_TEXT))
        _rows(db, update(InvoiceDeferral).where(InvoiceDeferral.invoice_id.in_(inv),
                                                InvoiceDeferral.revoke_reason.is_not(None)).values(
            revoke_reason=PURGED_TEXT))  # fmt: skip
        _rows(db, update(PaymentAllocation).where(PaymentAllocation.invoice_id.in_(inv)).values(note=None))
        _rows(db, update(PaymentAllocation).where(PaymentAllocation.invoice_id.in_(inv),
                                                  PaymentAllocation.release_reason.is_not(None)).values(
            release_reason=PURGED_TEXT))  # fmt: skip
        _rows(db, update(Invoice).where(Invoice.id.in_(inv), Invoice.recipient_snapshot.is_not(None)).values(
            recipient_snapshot={}))  # fmt: skip
        _rows(db, update(Invoice).where(Invoice.id.in_(inv), Invoice.text_snapshot.is_not(None)).values(
            text_snapshot={}))  # fmt: skip
        _rows(db, update(Invoice).where(Invoice.id.in_(inv), Invoice.discard_reason.is_not(None)).values(
            discard_reason=PURGED_TEXT))  # fmt: skip
        result["invoices"] = _rows(db, update(Invoice).where(Invoice.id.in_(inv)).values(
            contact_id=None, recipient_contact_id=None, payment_reference=None, einvoice_email=None,
            buyer_reference=None, draft_texts=None, purged_at=now,
        ))  # fmt: skip
    if tx := ids.get("transactions"):
        _rows(db, update(AccountTransaction).where(AccountTransaction.id.in_(tx),
                                                   AccountTransaction.reversal_reason.is_not(None)).values(
            reversal_reason=PURGED_TEXT))  # fmt: skip
        bookings = select(Booking.id).where(Booking.transaction_id.in_(tx))
        _rows(db, update(BookingSplit).where(BookingSplit.booking_id.in_(bookings)).values(comment=None))
        _rows(db, update(Booking).where(Booking.transaction_id.in_(tx)).values(booking_text=None))
        _rows(db, update(Booking).where(Booking.transaction_id.in_(tx), Booking.correction_reason.is_not(None))
              .values(correction_reason=PURGED_TEXT))  # fmt: skip
        _rows(db, update(PaymentAllocation).where(PaymentAllocation.transaction_id.in_(tx)).values(note=None))
        _rows(
            db,
            update(AccountTransfer)
            .where(or_(AccountTransfer.out_transaction_id.in_(tx), AccountTransfer.in_transaction_id.in_(tx)))
            .values(note=None),
        )
        result["transactions"] = _rows(db, update(AccountTransaction).where(AccountTransaction.id.in_(tx)).values(
            counterparty_name=None, purpose=None, counterparty_iban=None, counterparty_bic=None, booking_text=None,
            purged_at=now,
        ))  # fmt: skip
    if imp := ids.get("imports"):
        _rows(db, update(StatementImportRow).where(StatementImportRow.import_id.in_(imp)).values(
            values={}, messages=[]))  # fmt: skip
        result["imports"] = _rows(db, update(StatementImport).where(StatementImport.id.in_(imp)).values(
            source_data=None, csv_mapping=None, file_name=PURGED_FILE, purged_at=now,
        ))  # fmt: skip
    if docs := ids.get("documents"):
        keys = list(db.scalars(select(Document.storage_key).where(Document.id.in_(docs))))
        db.info.setdefault(FILES_KEY, []).extend(keys)
        _rows(db, update(Document).where(Document.id.in_(docs), Document.discard_reason.is_not(None)).values(
            discard_reason=PURGED_TEXT))  # fmt: skip
        result["documents"] = _rows(db, update(Document).where(Document.id.in_(docs)).values(
            issuer=None, description=None, file_name=PURGED_FILE, purged_at=now,
        ))  # fmt: skip
    if batches := ids.get("batches"):
        _rows(db, update(DirectDebitItem).where(DirectDebitItem.batch_id.in_(batches)).values(
            debtor_name="", iban_masked="", remittance="", return_note=None))  # fmt: skip
        _rows(db, update(DirectDebitBatch).where(DirectDebitBatch.id.in_(batches),
                                                 DirectDebitBatch.cancel_reason.is_not(None)).values(
            cancel_reason=PURGED_TEXT))  # fmt: skip
        result["batches"] = _rows(db, update(DirectDebitBatch).where(DirectDebitBatch.id.in_(batches)).values(
            file_encrypted=None, note=None, purged_at=now))  # fmt: skip
    if letters := ids.get("letters"):
        mails = _mail_ids(db, DunningDelivery, DunningDelivery.letter_id, letters)
        _rows(db, update(DunningDelivery).where(DunningDelivery.letter_id.in_(letters)).values(
            reason=None, email_message_id=None))  # fmt: skip
        _rows(
            db,
            update(DunningDelivery)
            .where(DunningDelivery.letter_id.in_(letters), DunningDelivery.to_address.is_not(None))
            .values(to_address=""),
        )
        result["emails"] = result.get("emails", 0) + _delete_emails(db, "dunning_letter", letters, mails)
        _rows(db, update(DunningLetter).where(DunningLetter.id.in_(letters), DunningLetter.discard_reason.is_not(None))
              .values(discard_reason=PURGED_TEXT))  # fmt: skip
        result["letters"] = _rows(db, update(DunningLetter).where(DunningLetter.id.in_(letters)).values(
            contact_id=None, recipient_snapshot=None, text_snapshot=None, pdf=None, payment_reference=None,
            purged_at=now,
        ))  # fmt: skip
    if donations := ids.get("donations"):
        _rows(db, update(Donation).where(Donation.id.in_(donations), Donation.cancel_reason.is_not(None)).values(
            cancel_reason=PURGED_TEXT))  # fmt: skip
        result["donations"] = _rows(db, update(Donation).where(Donation.id.in_(donations)).values(
            contact_id=None, purpose=None, note=None, purged_at=now))  # fmt: skip
    if receipts := ids.get("receipts"):
        mails = _mail_ids(db, DonationReceiptDelivery, DonationReceiptDelivery.receipt_id, receipts)
        _rows(db, update(DonationReceiptDelivery).where(DonationReceiptDelivery.receipt_id.in_(receipts)).values(
            reason=None, email_message_id=None))  # fmt: skip
        _rows(db, update(DonationReceiptDelivery).where(DonationReceiptDelivery.receipt_id.in_(receipts),
                                                        DonationReceiptDelivery.to_address.is_not(None)).values(
            to_address=""))  # fmt: skip
        result["emails"] = result.get("emails", 0) + _delete_emails(db, "donation_receipt", receipts, mails)
        _rows(db, update(DonationReceiptItem).where(DonationReceiptItem.receipt_id.in_(receipts)).values(purpose=None))
        for col in ("cancel_reason", "discard_reason"):
            c = getattr(DonationReceipt, col)
            _rows(db, update(DonationReceipt).where(DonationReceipt.id.in_(receipts), c.is_not(None)).values(
                {col: PURGED_TEXT}))  # fmt: skip
        result["receipts"] = _rows(db, update(DonationReceipt).where(DonationReceipt.id.in_(receipts)).values(
            contact_id=None, recipient_snapshot=None, pdf=None, purged_at=now))  # fmt: skip
    db.execute(text("SELECT set_config('verein.retention_purge', 'off', true)"))
    db.expire_all()
    return {k: v for k, v in result.items() if v}


def remove_pending_files(db: Session) -> int:
    """Nach dem Commit: Originaldateien bereinigter Belege aus dem Speicher entfernen."""
    from app.services import receipts

    keys = db.info.pop(FILES_KEY, [])
    for key in keys:
        receipts.remove_file(key)
    return len(keys)


def discard_pending_files(db: Session) -> None:
    """Nach einem Rollback: vorgemerkte Dateien nicht entfernen."""
    db.info.pop(FILES_KEY, None)
