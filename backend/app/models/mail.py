"""SMTP-Konfiguration, E-Mail-Vorlagen und Outbox/Kommunikationshistorie (EM-01)."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

SMTP_SECURITY = ("starttls", "tls", "none_internal_relay")
MESSAGE_STATUSES = ("ausstehend", "wird_gesendet", "an_smtp_uebergeben", "fehlgeschlagen", "abgebrochen")
AUDIENCES = ("extern", "intern")


class SmtpConfig(Base):
    """Genau eine Zeile. Unverschlüsselt nur als ausdrücklich bestätigtes internes Relay (OE-03)."""

    __tablename__ = "smtp_config"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        CheckConstraint(check_in("security", SMTP_SECURITY), name="security"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=587)
    security: Mapped[str] = mapped_column(String(25), nullable=False, default="starttls")
    username: Mapped[str | None] = mapped_column(String(255))
    password_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    from_address: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    from_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    reply_to: Mapped[str | None] = mapped_column(String(320))
    ca_certificates_pem: Mapped[str] = mapped_column(Text, nullable=False, default="")
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class EmailTemplate(Base):
    __tablename__ = "email_templates"
    __table_args__ = (CheckConstraint(check_in("audience", AUDIENCES), name="audience"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    key: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    audience: Mapped[str] = mapped_column(String(10), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    required_placeholders: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class EmailMessage(Base):
    """Versandauftrag und zugleich Kommunikationshistorie. Wird in derselben Transaktion wie der
    fachliche Vorgang geschrieben (transaktionale Outbox, WF-01.8)."""

    __tablename__ = "email_messages"
    __table_args__ = (
        CheckConstraint(check_in("status", MESSAGE_STATUSES), name="status"),
        CheckConstraint(check_in("audience", AUDIENCES), name="audience"),
        Index(
            "ix_email_messages_due",
            "next_attempt_at",
            postgresql_where=text("status IN ('ausstehend', 'wird_gesendet')"),
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    # Fachlicher Bezug (TA-M04 „related_object“), z. B. ("member", "<uuid>"); ohne Fremdschlüssel, damit der
    # zentrale Versanddienst unabhängig vom Anwendungsbereich bleibt.
    related_type: Mapped[str | None] = mapped_column(String(40))
    related_id: Mapped[str | None] = mapped_column(String(100), index=True)
    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    audience: Mapped[str] = mapped_column(String(10), nullable=False)
    template_key: Mapped[str | None] = mapped_column(String(50))
    template_version: Mapped[int | None] = mapped_column(Integer)
    to_address: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Kalenderdatei (iCalendar) als Anhang, z. B. zur Einladung (seit 0.4.0)
    ics_content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ausstehend")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(500))
    handed_over_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message_id_header: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at()


class EmailAttachment(Base):
    """Dateianhang eines Versandauftrags (seit 0.3.4, z. B. Rechnungs-PDF). Gehört zur Kommunikationshistorie und
    bleibt wie die Nachricht unverändert erhalten."""

    __tablename__ = "email_attachments"
    __table_args__ = (
        CheckConstraint("position >= 0", name="position"),
        # Entweder eigener Inhalt oder Verweis auf einen gemeinsam genutzten Anhang (Rundschreiben, 0.7.4)
        CheckConstraint("(content IS NULL) <> (shared_attachment_id IS NULL)", name="content_or_shared"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    #: Anhang eines Rundschreibens, den alle E-Mails des Rundschreibens teilen (nicht je Empfänger kopiert)
    shared_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("circular_attachments.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = created_at()
