"""Rundschreiben und Verteiler (Phase 0.7.4, V-M-05, Entscheidungen G-1 bis G-8 vom 29.12.2026).

Ein Rundschreiben ist eine Vereinsmitteilung (an Mitglieder, ohne Einwilligung) oder ein Newsletter (nur an
Kontakte mit gültiger Einwilligung). Es geht per E-Mail an alle mit gültiger Adresse und als Serienbrief auf dem
Briefpapier an alle anderen; wer widersprochen hat, erhält nichts. Die Empfängerliste wird beim Versand
festgehalten (Name, Weg, Adresse, Werte der Platzhalter), dazu der Zustellstand je Empfänger.

Anhänge (nur PDF) liegen einmal in ``circular_attachments``; die E-Mails verweisen darauf, statt sie je Empfänger
zu kopieren. Nach 3 Jahren schlägt die Löschliste vor, Text, Anhänge, Empfänger und E-Mails zu löschen; Betreff,
Art, Versanddatum und Anzahlen bleiben.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

CIRCULAR_KINDS = ("notice", "newsletter")
CIRCULAR_STATUSES = ("draft", "sent", "discarded")
GREETINGS = ("formal", "personal")
RECIPIENT_CHANNELS = ("email", "post", "skipped")


class DistributionList(Base):
    """Gespeicherter Verteiler (G-5): ein Filter der Mitgliederliste, der bei jedem Versand neu ausgewertet wird."""

    __tablename__ = "distribution_lists"
    __table_args__ = (Index("uq_distribution_lists_name", text("lower(name)"), unique=True),)

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    #: Filter der Mitgliederliste als Abfrageparameter (Schlüssel → Liste von Werten)
    filter: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class Circular(Base):
    __tablename__ = "circulars"
    __table_args__ = (
        CheckConstraint(check_in("kind", CIRCULAR_KINDS), name="kind"),
        CheckConstraint(check_in("status", CIRCULAR_STATUSES), name="status"),
        CheckConstraint(check_in("greeting", GREETINGS), name="greeting"),
        CheckConstraint("status <> 'sent' OR (sent_at IS NOT NULL AND number IS NOT NULL)", name="sent_complete"),
        CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name="discarded_complete",
        ),
        Index("uq_circulars_number", "number", unique=True, postgresql_where=text("number IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Nummer RS-Jahr-laufende Nummer, vergeben beim Versand
    number: Mapped[str | None] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="notice")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="draft")
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    #: Klartext mit Platzhaltern {name}; Leerzeilen trennen Absätze. Leer nach dem Löschen über die Löschliste.
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    greeting: Mapped[str] = mapped_column(String(10), nullable=False, default="formal")
    #: nur ein Brief je Haushalt (0.7.5, I-2); E-Mails gehen weiter an jede Person
    one_letter_per_household: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    #: Auswahl: Filter der Mitgliederliste bzw. eines Verteilers, dazu einzeln hinzugefügte/entfernte Kontakte
    filter: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    distribution_list_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("distribution_lists.id", ondelete="SET NULL")
    )
    distribution_list_name: Mapped[str | None] = mapped_column(String(200))
    added_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    removed_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    test_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    email_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    post_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    printed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    #: Gelöscht über die Löschliste (G-8): Text, Anhänge, Empfänger und E-Mails entfernt
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class CircularAttachment(Base):
    """PDF-Anhang eines Rundschreibens (G-3); einmal gespeichert, von allen E-Mails des Rundschreibens genutzt."""

    __tablename__ = "circular_attachments"
    __table_args__ = (CheckConstraint("size > 0", name="size"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    circular_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("circulars.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class CircularRecipient(Base):
    """Empfänger eines versendeten Rundschreibens mit Weg, Anschrift bzw. E-Mail-Adresse und Werten der Platzhalter.

    Beim Anonymisieren des Kontakts werden Name, Adresse und Werte geleert (Löschkonzept)."""

    __tablename__ = "circular_recipients"
    __table_args__ = (
        CheckConstraint(check_in("channel", RECIPIENT_CHANNELS), name="channel"),
        CheckConstraint("channel <> 'skipped' OR skip_reason IS NOT NULL", name="skip_reason"),
        CheckConstraint("channel <> 'email' OR to_address IS NOT NULL OR contact_id IS NULL", name="email_address"),
        UniqueConstraint("circular_id", "contact_id", name="uq_circular_recipients_contact"),
        Index("ix_circular_recipients_contact", "contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    circular_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("circulars.id", ondelete="CASCADE"), nullable=False)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(String(200))
    #: Name für die Liste („Nachname, Vorname“), Nummer, E-Mail-Adresse und Anschrift zum Zeitpunkt des Versands
    name: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    number: Mapped[str | None] = mapped_column(String(50))
    to_address: Mapped[str | None] = mapped_column(String(320))
    address: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    #: Werte der Platzhalter für E-Mail bzw. Brief
    values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    email_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("email_messages.id", ondelete="SET NULL"))
