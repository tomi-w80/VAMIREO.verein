"""SEPA-Lastschrift (Phase 0.4.2, V-F-06, Entscheidungen F-1 bis F-8, docs/KONZEPT_PHASE_0.4.md §6).

- ``SepaMandate``: Lastschriftmandat eines Kontakts für eine seiner Bankverbindungen; Referenz eindeutig (F-1),
  Erfassung von Hand (F-2). Widerruf statt Löschen; ein Mandat verfällt nach 36 Monaten ohne Einzug (EPC-Regelwerk).
  Ändert sich die Bankverbindung eines bereits genutzten Mandats, wird die Änderung beim nächsten Einzug gemeldet
  (Amendment); die ursprüngliche IBAN liegt bis dahin verschlüsselt vor.
- ``DirectDebitBatch``: Lastschriftstapel je Einzugstermin (F-4) mit Freigabe (Vier-Augen-Prinzip einschaltbar, F-5)
  und Export als pain.008.001.08 (F-6); die erzeugte Datei wird verschlüsselt mit SHA-256 gespeichert und nie neu
  erzeugt.
- ``DirectDebitItem``: Einzelposition (Rechnung, Mandat, Betrag, Ende-zu-Ende-Referenz); bezahlt erst mit der
  Gutschrift aus dem Kontoauszug, Rücklastschrift öffnet die Forderung wieder (F-8).
- ``TransactionOffset``: Verrechnung einer Rückbuchung (Lastschriftrückgabe) mit der ursprünglichen Gutschrift, damit
  der zurückgegebene Betrag nicht erneut zugeordnet werden kann.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

MANDATE_TYPES = ("recurring", "one_off")
BATCH_STATUSES = ("prepared", "approved", "exported", "booked", "cancelled")
ITEM_STATUSES = ("pending", "paid", "returned", "cancelled")
#: Zeichen einer Mandatsreferenz bzw. Ende-zu-Ende-Referenz nach DK-Datenformat (ohne Leerzeichen)
SEPA_REFERENCE_PATTERN = r"^[A-Za-z0-9+?/:().,'-]{1,35}$"
_PATTERN_SQL = SEPA_REFERENCE_PATTERN.replace("'", "''")


class SepaMandate(Base):
    __tablename__ = "sepa_mandates"
    __table_args__ = (
        CheckConstraint(check_in("mandate_type", MANDATE_TYPES), name="mandate_type"),
        CheckConstraint(f"reference ~ '{_PATTERN_SQL}'", name="reference_format"),
        CheckConstraint("use_count >= 0", name="use_count"),
        CheckConstraint("(revoked_at IS NULL) = (revoked_on IS NULL)", name="revoked_complete"),
        CheckConstraint(
            "NOT amendment_pending OR original_iban_encrypted IS NOT NULL OR original_creditor_id IS NOT NULL",
            name="amendment_original",
        ),  # fmt: skip
        Index("uq_sepa_mandates_reference", "reference", unique=True),
        Index("ix_sepa_mandates_contact", "contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("member_bank_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    reference: Mapped[str] = mapped_column(String(35), nullable=False)
    mandate_type: Mapped[str] = mapped_column(String(10), nullable=False, default="recurring")
    signed_on: Mapped[date] = mapped_column(Date, nullable=False)
    #: Gläubiger-ID, unter der das Mandat erteilt wurde (Änderung wird beim nächsten Einzug gemeldet)
    creditor_id: Mapped[str] = mapped_column(String(35), nullable=False)
    evidence: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(500))
    last_used_on: Mapped[date | None] = mapped_column(Date)
    use_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    amendment_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_iban_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    original_creditor_id: Mapped[str | None] = mapped_column(String(35))
    revoked_on: Mapped[date | None] = mapped_column(Date)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoke_reason: Mapped[str | None] = mapped_column(String(500))
    #: Mandatsangaben gelöscht nach dem Löschkonzept (0.5.5, OE-15); Referenz, Datum und Gläubiger-ID bleiben
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DirectDebitBatch(Base):
    __tablename__ = "direct_debit_batches"
    __table_args__ = (
        CheckConstraint(check_in("status", BATCH_STATUSES), name="status"),
        CheckConstraint(
            "status IN ('prepared', 'approved', 'cancelled') OR file_encrypted IS NOT NULL OR purged_at IS NOT NULL",
            name="file_after_export",
        ),  # fmt: skip
        Index(
            "uq_direct_debit_batches_message_id",
            "message_id",
            unique=True,
            postgresql_where=text("message_id IS NOT NULL"),
        ),  # fmt: skip
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    creditor_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("finance_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    collection_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="prepared")
    note: Mapped[str | None] = mapped_column(String(500))
    message_id: Mapped[str | None] = mapped_column(String(35))
    control_sum: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    transaction_count: Mapped[int | None] = mapped_column(Integer)
    file_name: Mapped[str | None] = mapped_column(String(100))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    file_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    #: Sammelgutschrift aus dem Kontoauszug, mit der die Positionen bezahlt wurden
    settlement_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    exported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exported_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    #: zuletzt bearbeitet von (für das Vier-Augen-Prinzip: wer vorbereitet oder geändert hat, gibt nicht frei)
    prepared_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DirectDebitItem(Base):
    __tablename__ = "direct_debit_items"
    __table_args__ = (
        CheckConstraint(check_in("status", ITEM_STATUSES), name="status"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(f"end_to_end_id ~ '{_PATTERN_SQL}'", name="end_to_end_format"),
        CheckConstraint("(status = 'returned') = (returned_at IS NOT NULL)", name="returned_complete"),
        Index("uq_direct_debit_items_end_to_end", "end_to_end_id", unique=True),
        # Eine Rechnung steckt höchstens in einer laufenden Lastschrift
        Index(
            "uq_direct_debit_items_open_invoice",
            "invoice_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'paid')"),
        ),  # fmt: skip
        Index("ix_direct_debit_items_batch", "batch_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("direct_debit_batches.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    mandate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sepa_mandates.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    end_to_end_id: Mapped[str] = mapped_column(String(35), nullable=False)
    remittance: Mapped[str] = mapped_column(String(140), nullable=False)
    debtor_name: Mapped[str] = mapped_column(String(70), nullable=False)
    iban_masked: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    #: Umsatz, aus dem die Position bezahlt wurde (Sammelgutschrift oder Einzelgutschrift)
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT")
    )
    allocation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment_allocations.id", ondelete="RESTRICT"))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    return_reason_code: Mapped[str | None] = mapped_column(String(4))
    return_note: Mapped[str | None] = mapped_column(String(500))
    return_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()


class TransactionOffset(Base):
    __tablename__ = "transaction_offsets"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("uq_transaction_offsets_debit", "debit_transaction_id", unique=True),
        Index("ix_transaction_offsets_credit", "credit_transaction_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    credit_transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    debit_transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("direct_debit_items.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
