"""Belege (Phase 0.5.2, V-D-01, V-D-02, docs/KONZEPT_PHASE_0.5.md §2).

- ``Document``: ein Beleg mit Metadaten; die Originaldatei liegt verschlüsselt (AES-256-GCM) in der Dokumentablage
  (``documents_dir``, Teil der Datensicherung) und wird nie verändert. Prüfsumme, Größe und der aus dem Inhalt
  erkannte MIME-Typ stehen in der Tabelle. Kontoauszüge (P-10) tragen Konto, Auszugsnummer und Zeitraum.
- ``DocumentLink``: Beleg ↔ Umsatz bzw. Kassenbuchung, optional mit Teilposition. Verknüpft wird mit dem Umsatz
  (nicht mit der Buchung), damit Belege eine Korrektur der Buchung überdauern. Ein Beleg kann an mehreren Umsätzen
  hängen, ohne Kopie.
- ``ReceiptExemption``: „Beleg nicht nötig“ für einen Umsatz, mit Grund (z. B. Kontoführungsgebühr laut Auszug).
- ``retain_until``: Ende der Aufbewahrung (OE-15: 8 Jahre ab Ende des Kalenderjahres); gelöscht wird nur über die
  Liste mit Freigabe (ab 0.5.5), nie automatisch.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

#: Belegtypen (V-D-01)
DOCUMENT_TYPES = ("invoice", "delivery_note", "bank_statement", "payment_proof", "funding_notice", "other")
#: aus dem Inhalt erkannte Dateiarten (Positivliste P-9)
DOCUMENT_KINDS = ("pdf", "xml", "jpeg", "png", "webp", "docx", "xlsx")
#: erkannte E-Rechnung (P-11)
EINVOICE_SYNTAXES = ("ubl", "cii")
#: Herkunft einer Verknüpfung: von Hand oder automatisch über den Zeitraum eines Kontoauszugs (P-10)
LINK_SOURCES = ("manual", "statement")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(check_in("doc_type", DOCUMENT_TYPES), name="doc_type"),
        CheckConstraint(check_in("kind", DOCUMENT_KINDS), name="kind"),
        CheckConstraint("einvoice_syntax IS NULL OR " + check_in("einvoice_syntax", EINVOICE_SYNTAXES), name="einv"),
        CheckConstraint(
            "doc_type <> 'bank_statement' OR (account_id IS NOT NULL AND period_from IS NOT NULL "
            "AND period_to IS NOT NULL AND period_from <= period_to)",
            name="statement_fields",
        ),
        CheckConstraint("file_size > 0", name="file_size"),
        CheckConstraint("discarded_at IS NULL OR discard_reason IS NOT NULL", name="discard_reason"),
        Index("uq_documents_sha256", "sha256", unique=True, postgresql_where=text("discarded_at IS NULL")),
        Index("ix_documents_account_period", "account_id", "period_from", "period_to"),
        Index("ix_documents_redacted_of", "redacted_of_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False)
    number: Mapped[str | None] = mapped_column(String(100))
    doc_date: Mapped[date | None] = mapped_column(Date)
    issuer: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(500))
    #: Betrag laut Beleg (z. B. aus einer E-Rechnung gelesen); nur Angabe, keine Buchung (P-15)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    #: Pfad relativ zur Dokumentablage
    storage_key: Mapped[str] = mapped_column(String(80), nullable=False)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    einvoice_syntax: Mapped[str | None] = mapped_column(String(10))
    # Kontoauszug (P-10)
    account_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("finance_accounts.id", ondelete="RESTRICT"))
    statement_number: Mapped[str | None] = mapped_column(String(40))
    period_from: Mapped[date | None] = mapped_column(Date)
    period_to: Mapped[date | None] = mapped_column(Date)
    opening_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    closing_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    #: Ende der Aufbewahrung (OE-15)
    retain_until: Mapped[date] = mapped_column(Date, nullable=False)
    #: geschwärzte Kopie eines anderen Belegs für die externe Vorlage (0.5.4, P-13); das Original bleibt unverändert
    redacted_of_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"))
    #: erstmals mit einem Umsatz verknüpft; danach nicht mehr verwerfbar
    first_linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DocumentLink(Base):
    __tablename__ = "document_links"
    __table_args__ = (
        CheckConstraint(check_in("source", LINK_SOURCES), name="source"),
        CheckConstraint("split_position IS NULL OR split_position >= 1", name="split_position"),
        Index("uq_document_links_pair", "document_id", "transaction_id", unique=True),
        Index("ix_document_links_transaction", "transaction_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    #: Teilposition (Nummer innerhalb der aktiven Buchung), optional
    split_position: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="manual", server_default="manual")
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


class ReceiptExemption(Base):
    __tablename__ = "receipt_exemptions"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), primary_key=True
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
