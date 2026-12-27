"""Mitgliederportal (Phase 0.6, OE-07, docs/KONZEPT_PHASE_0.6.md).

- ``LegalDocument``: Rechtstexte (Satzung, Beitragsordnung, Datenschutzhinweise) in Fassungen. Eine Fassung ist nach
  dem Hochladen unveränderlich; die jeweils gültige ist die mit dem spätesten „gültig ab“ bis heute. Anträge speichern
  später die Fassung, deren Kenntnisnahme bestätigt wurde (W-7).
- ``PortalVerification``: E-Mail-Bestätigungen und Einmallinks. Gespeichert wird nur der Hash des Tokens; die E-Mail
  nur als HMAC (zum Zählen für die Anfragebegrenzung).
- ``PortalRateEvent``: Ereignisse für die Anfragebegrenzung je Aktion und Schlüssel (HMAC von IP oder E-Mail), ohne
  Klartext. Alte Einträge löscht ein nächtlicher Job.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, uuid_pk

LEGAL_KINDS = ("satzung", "beitragsordnung", "datenschutz")
LEGAL_KIND_LABELS = {
    "satzung": "Satzung",
    "beitragsordnung": "Beitragsordnung",
    "datenschutz": "Datenschutzhinweise",
}
VERIFICATION_PURPOSES = ("application", "change")


class LegalDocument(Base):
    __tablename__ = "legal_documents"
    __table_args__ = (
        CheckConstraint(check_in("kind", LEGAL_KINDS), name="kind"),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("withdrawn_at IS NULL OR withdrawn_reason IS NOT NULL", name="withdrawn_reason"),  # fmt: skip
        Index("ix_legal_documents_kind_valid", "kind", "valid_from"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    #: Bezeichnung der Fassung, z. B. „Fassung vom 12.03.2027“
    version_label: Mapped[str] = mapped_column(String(100), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Zurückgezogen werden kann nur eine Fassung, die noch nicht gilt.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    withdrawn_reason: Mapped[str | None] = mapped_column(String(500))


class PortalVerification(Base):
    __tablename__ = "portal_verifications"
    __table_args__ = (
        CheckConstraint(check_in("purpose", VERIFICATION_PURPOSES), name="purpose"),
        Index("ix_portal_verifications_expires", "expires_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email_hmac: Mapped[str] = mapped_column(String(64), nullable=False)
    #: Bezug, z. B. der Antrag (0.6.1) oder das Mitglied (0.6.2); ohne Fremdschlüssel, weil die Ziele je Zweck wechseln
    subject_id: Mapped[uuid.UUID | None] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()


class PortalRateEvent(Base):
    __tablename__ = "portal_rate_events"
    __table_args__ = (Index("ix_portal_rate_events_lookup", "action", "key_hmac", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    key_hmac: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = created_at()
