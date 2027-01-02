"""Mahnwesen und Stundung (Phase 0.7.1, V-B-07, Entscheidungen C-1 bis C-8 vom 29.12.2026).

- ``InvoiceDeferral``: Stundung einer festgeschriebenen Rechnung bis zu einem Datum mit Grund (C-5). Höchstens eine
  wirksame Stundung je Rechnung; eine Aufhebung bleibt mit Grund erhalten.
- ``DunningLetter``: Zahlungserinnerung bzw. Mahnung an einen Zahler mit allen mahnfähigen Rechnungen (C-3). Entsteht
  als Entwurf, wird mit der Freigabe festgeschrieben (Nummer, Datum, Frist, Momentaufnahmen, archiviertes PDF) und ist
  danach unveränderlich. Ein Entwurf lässt sich mit Grund verwerfen.
- ``DunningItem``: eine Rechnung im Schreiben mit ihrer Stufe und dem offenen Betrag zum Zeitpunkt des Entwurfs.
- ``DunningDelivery``: Versand eines freigegebenen Schreibens per E-Mail (Outbox) oder über die Druckliste (C-8).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

#: 1 = Zahlungserinnerung, 2 = 1. Mahnung, 3 = 2. Mahnung (C-1)
DUNNING_LEVELS = (1, 2, 3)
LETTER_STATUSES = ("draft", "released", "discarded")
DUNNING_DELIVERY_CHANNELS = ("email", "print")
DUNNING_DELIVERY_STATUSES = ("queued", "print_open", "printed", "withdrawn")


class InvoiceDeferral(Base):
    __tablename__ = "invoice_deferrals"
    __table_args__ = (
        CheckConstraint("(revoked_at IS NULL) = (revoke_reason IS NULL)", name="revoke_complete"),
        Index("uq_invoice_deferrals_active", "invoice_id", unique=True, postgresql_where=text("revoked_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    #: letzter Tag der Stundung; danach gilt dieser Tag als neue Fälligkeit (C-5)
    until: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoke_reason: Mapped[str | None] = mapped_column(String(500))


class DunningLetter(Base):
    __tablename__ = "dunning_letters"
    __table_args__ = (
        CheckConstraint(check_in("status", LETTER_STATUSES), name="status"),
        CheckConstraint("level IN (1, 2, 3)", name="level"),
        CheckConstraint("total > 0", name="total"),
        CheckConstraint("fee >= 0", name="fee"),
        CheckConstraint(
            "status <> 'released' OR (number IS NOT NULL AND letter_date IS NOT NULL AND deadline IS NOT NULL "
            "AND released_at IS NOT NULL AND (pdf IS NOT NULL OR purged_at IS NOT NULL))",
            name="released_complete",
        ),
        CheckConstraint("contact_id IS NOT NULL OR purged_at IS NOT NULL", name="contact_or_purged"),
        CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name="discarded_complete",
        ),
        Index("ix_dunning_letters_status", "status", "created_at"),
        Index("ix_dunning_letters_contact", "contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Zahler (Rechnungsempfänger) – an ihn geht das Schreiben
    #: Leer nur nach der Bereinigung nach dem Löschkonzept (0.9.3, LB-2)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    number: Mapped[str | None] = mapped_column(String(40), unique=True)
    letter_date: Mapped[date | None] = mapped_column(Date)
    #: neue Zahlungsfrist (C-1)
    deadline: Mapped[date | None] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: Mahngebühr dieser Stufe (C-2); > 0 nur mit Rechnungsentwurf über den Erlös
    fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    fee_invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"))
    #: Bestätigung, dass trotz älterem Kontoauszug gemahnt wird (C-4)
    stale_confirmed: Mapped[bool] = mapped_column(nullable=False, default=False)
    payment_reference: Mapped[str | None] = mapped_column(String(140))
    recipient_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    issuer_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    #: Betreff und Text mit eingesetzten Platzhaltern
    text_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    #: archiviertes PDF (bei der Freigabe erzeugt, danach unverändert)
    pdf: Mapped[bytes | None] = mapped_column(LargeBinary)
    pdf_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DunningItem(Base):
    __tablename__ = "dunning_items"
    __table_args__ = (
        CheckConstraint("level IN (1, 2, 3)", name="level"),
        CheckConstraint("open_amount > 0", name="open_amount"),
        Index("uq_dunning_items_letter_invoice", "letter_id", "invoice_id", unique=True),
        Index("ix_dunning_items_invoice", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    letter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dunning_letters.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    #: maßgebliche Fälligkeit (Fälligkeit, Stundungsende oder Tag der Rückbuchung)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    open_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class DunningDelivery(Base):
    __tablename__ = "dunning_deliveries"
    __table_args__ = (
        CheckConstraint(check_in("channel", DUNNING_DELIVERY_CHANNELS), name="channel"),
        CheckConstraint(check_in("status", DUNNING_DELIVERY_STATUSES), name="status"),
        CheckConstraint("sequence >= 1", name="sequence"),
        CheckConstraint("channel <> 'email' OR to_address IS NOT NULL", name="email_has_address"),
        CheckConstraint("status <> 'queued' OR email_message_id IS NOT NULL", name="queued_has_message"),
        CheckConstraint("status <> 'printed' OR printed_at IS NOT NULL", name="printed_has_time"),
        Index("uq_dunning_deliveries_sequence", "letter_id", "sequence", unique=True),
        Index("ix_dunning_deliveries_open", "status", postgresql_where=text("status = 'print_open'")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    letter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dunning_letters.id", ondelete="RESTRICT"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_address: Mapped[str | None] = mapped_column(String(320))
    reason: Mapped[str | None] = mapped_column(String(200))
    email_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("email_messages.id", ondelete="RESTRICT"), unique=True
    )
    requested_at: Mapped[datetime] = created_at()
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    printed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


__all__ = [
    "DUNNING_LEVELS",
    "DunningDelivery",
    "DunningItem",
    "DunningLetter",
    "InvoiceDeferral",
]
