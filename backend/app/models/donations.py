"""Spenden und Zuwendungsbestätigungen (Phase 0.7.3, V-S-01, Entscheidungen E-1 bis E-8 vom 29.12.2026).

Eine **Zuwendung** ist entweder

- eine aktive Zahlungszuordnung (``payment_allocations``) zu einer Rechnung über eine Spende aus dem Pool oder – wenn
  Mitgliedsbeiträge abziehbar sind (E-1) – über einen Beitrag; der zzgl. Betrag gehört zum Beitrag (E-2), oder
- eine von Hand aus einem Zahlungseingang bzw. einer Kassenbuchung erfasste Spende (``donations``, E-3).

Ohne erfassten Umsatz gibt es keine Zuwendung (E-3). Nur Geldzuwendungen (E-7).

- ``Donation``: Spende aus einem Umsatz mit Spender, Tag der Zuwendung und Zweckbindung; Storno mit Grund.
- ``DonationReceipt``: Zuwendungsbestätigung als Einzel- oder Sammelbestätigung (E-4). Entsteht als Entwurf, wird
  mit der Freigabe festgeschrieben (Nummer, Datum, Momentaufnahmen, archiviertes PDF) und ist danach nur noch
  stornierbar (Korrektur durch Storno).
- ``DonationReceiptItem``: eine Zuwendung in der Bestätigung. Je Zuwendung höchstens eine wirksame Bestätigung
  (eindeutiger Index auf aktive Einträge).
- ``DonationReceiptDelivery``: Versand per E-Mail (nur maschinell erstellte Bestätigungen, E-5) oder über die
  Druckliste.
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

#: Art der Zuwendung im amtlichen Muster
ZUWENDUNG_KINDS = ("donation", "membership_fee")
DONATION_STATUSES = ("active", "cancelled")
RECEIPT_KINDS = ("single", "collective")
RECEIPT_STATUSES = ("draft", "released", "cancelled", "discarded")
SIGNATURE_MODES = ("signature", "machine")
RECEIPT_DELIVERY_CHANNELS = ("email", "print")
RECEIPT_DELIVERY_STATUSES = ("queued", "print_open", "printed", "withdrawn")


class Donation(Base):
    __tablename__ = "donations"
    __table_args__ = (
        CheckConstraint(check_in("status", DONATION_STATUSES), name="status"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("contact_id IS NOT NULL OR purged_at IS NOT NULL", name="contact_or_purged"),
        CheckConstraint(
            "status <> 'cancelled' OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL)",
            name="cancel_complete",
        ),
        Index("ix_donations_contact", "contact_id", "donation_date"),
        Index("ix_donations_transaction", "transaction_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Zuwendender
    #: Leer nur nach der Bereinigung nach dem Löschkonzept (0.9.3, LB-2)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    #: Zahlungseingang oder Kassenbuchung, aus dem die Spende stammt (E-3)
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: Tag der Zuwendung = Buchungstag des Umsatzes
    donation_date: Mapped[date] = mapped_column(Date, nullable=False)
    #: Zweckbindung, z. B. „Jugendfreizeit 2027“; leer = für die satzungsmäßigen Zwecke
    purpose: Mapped[str | None] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DonationReceipt(Base):
    __tablename__ = "donation_receipts"
    __table_args__ = (
        CheckConstraint(check_in("kind", RECEIPT_KINDS), name="kind"),
        CheckConstraint(check_in("status", RECEIPT_STATUSES), name="status"),
        CheckConstraint(check_in("signature_mode", SIGNATURE_MODES), name="signature_mode"),
        CheckConstraint("total > 0", name="total"),
        CheckConstraint(
            "status NOT IN ('released', 'cancelled') OR (number IS NOT NULL AND receipt_date IS NOT NULL "
            "AND released_at IS NOT NULL AND ((pdf IS NOT NULL AND pdf_sha256 IS NOT NULL) OR purged_at IS NOT NULL))",
            name="released_complete",
        ),
        CheckConstraint("contact_id IS NOT NULL OR purged_at IS NOT NULL", name="contact_or_purged"),
        CheckConstraint(
            "status <> 'cancelled' OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL)",
            name="cancelled_complete",
        ),
        CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name="discarded_complete",
        ),
        Index("ix_donation_receipts_status", "status", "created_at"),
        Index("ix_donation_receipts_contact", "contact_id", "year"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Leer nur nach der Bereinigung nach dem Löschkonzept (0.9.3, LB-2)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    #: Kalenderjahr der Zuwendungen
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    number: Mapped[str | None] = mapped_column(String(40), unique=True)
    receipt_date: Mapped[date | None] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: Mitgliedsbeiträge abziehbar (E-1) zum Zeitpunkt des Entwurfs
    members_deductible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: Unterschrift oder maschinell erstellt (E-5) zum Zeitpunkt des Entwurfs
    signature_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="signature")
    recipient_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    #: Aussteller mit Steuerbegünstigung, Unterschrift und Layout des Briefpapiers
    issuer_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    pdf: Mapped[bytes | None] = mapped_column(LargeBinary)
    pdf_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class DonationReceiptItem(Base):
    __tablename__ = "donation_receipt_items"
    __table_args__ = (
        CheckConstraint(check_in("kind", ZUWENDUNG_KINDS), name="kind"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("(allocation_id IS NULL) <> (donation_id IS NULL)", name="one_source"),
        Index("ix_donation_receipt_items_receipt", "receipt_id"),
        # Je Zuwendung höchstens eine wirksame Bestätigung (Entwurf oder freigegeben)
        Index(
            "uq_donation_receipt_items_allocation",
            "allocation_id",
            unique=True,
            postgresql_where=text("active AND allocation_id IS NOT NULL"),
        ),
        Index(
            "uq_donation_receipt_items_donation",
            "donation_id",
            unique=True,
            postgresql_where=text("active AND donation_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    receipt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("donation_receipts.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    allocation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment_allocations.id", ondelete="RESTRICT"))
    donation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("donations.id", ondelete="RESTRICT"))
    #: Umsatz der Zuwendung (zur Erkennung erneut zugeordneter Zahlungen)
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    donation_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    purpose: Mapped[str | None] = mapped_column(String(300))
    #: wirksam, solange die Bestätigung Entwurf oder freigegeben ist
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DonationReceiptDelivery(Base):
    __tablename__ = "donation_receipt_deliveries"
    __table_args__ = (
        CheckConstraint(check_in("channel", RECEIPT_DELIVERY_CHANNELS), name="channel"),
        CheckConstraint(check_in("status", RECEIPT_DELIVERY_STATUSES), name="status"),
        CheckConstraint("sequence >= 1", name="sequence"),
        CheckConstraint("channel <> 'email' OR to_address IS NOT NULL", name="email_has_address"),
        CheckConstraint("status <> 'queued' OR email_message_id IS NOT NULL", name="queued_has_message"),
        CheckConstraint("status <> 'printed' OR printed_at IS NOT NULL", name="printed_has_time"),
        Index("uq_donation_receipt_deliveries_sequence", "receipt_id", "sequence", unique=True),
        Index("ix_donation_receipt_deliveries_open", "status", postgresql_where=text("status = 'print_open'")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    receipt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("donation_receipts.id", ondelete="RESTRICT"), nullable=False
    )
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
    "Donation",
    "DonationReceipt",
    "DonationReceiptDelivery",
    "DonationReceiptItem",
    "ZUWENDUNG_KINDS",
]
