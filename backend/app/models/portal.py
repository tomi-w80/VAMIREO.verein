"""Mitgliederportal (Phase 0.6, OE-07, docs/KONZEPT_PHASE_0.6.md).

- ``LegalDocument``: Rechtstexte (Satzung, Beitragsordnung, Datenschutzhinweise) in Fassungen. Eine Fassung ist nach
  dem Hochladen unveränderlich; die jeweils gültige ist die mit dem spätesten „gültig ab“ bis heute. Anträge speichern
  später die Fassung, deren Kenntnisnahme bestätigt wurde (W-7).
- ``PortalVerification``: E-Mail-Bestätigungen und Einmallinks. Gespeichert wird nur der Hash des Tokens; die E-Mail
  nur als HMAC (zum Zählen für die Anfragebegrenzung).
- ``PortalRateEvent``: Ereignisse für die Anfragebegrenzung je Aktion und Schlüssel (HMAC von IP oder E-Mail), ohne
  Klartext. Alte Einträge löscht ein nächtlicher Job.
- ``MembershipApplication``: Aufnahmeantrag aus dem Portal (V-P-02, 0.6.1). Die IBAN liegt verschlüsselt, der Nachweis
  verschlüsselt in der Dokumentablage. Unbestätigte Anträge löscht ein nächtlicher Job nach 7 Tagen (W-13).
- ``ApplicationEvent``: Verlauf eines Antrags (Statuswechsel, Rückfragen und Antworten) mit Zeitpunkt und Person.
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
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, uuid_pk

LEGAL_KINDS = ("satzung", "beitragsordnung", "datenschutz")
LEGAL_KIND_LABELS = {
    "satzung": "Satzung",
    "beitragsordnung": "Beitragsordnung",
    "datenschutz": "Datenschutzhinweise",
}
VERIFICATION_PURPOSES = ("application", "change", "question")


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


APPLICATION_STATUSES = ("unconfirmed", "received", "in_review", "question", "accepted", "rejected", "withdrawn")
APPLICATION_STATUS_LABELS = {
    "unconfirmed": "unbestätigt",
    "received": "eingegangen",
    "in_review": "in Prüfung",
    "question": "Rückfrage offen",
    "accepted": "angenommen",
    "rejected": "abgelehnt",
    "withdrawn": "zurückgezogen",
}
OPEN_APPLICATION_STATUSES = ("received", "in_review", "question")
PAYMENT_METHODS = ("transfer", "direct_debit")
APPLICATION_EVENT_KINDS = (
    "submitted", "confirmed", "review", "question", "answer", "accepted", "rejected", "withdrawn", "proof_viewed",
)  # fmt: skip


class MembershipApplication(Base):
    __tablename__ = "membership_applications"
    __table_args__ = (
        CheckConstraint(check_in("status", APPLICATION_STATUSES), name="status"),
        CheckConstraint(check_in("kind", ("person", "organization")), name="kind"),
        CheckConstraint(check_in("payment_method", PAYMENT_METHODS), name="payment_method"),
        CheckConstraint("additional_amount >= 0", name="additional_amount"),
        CheckConstraint("(payment_method = 'direct_debit') = (iban_encrypted IS NOT NULL)", name="iban_for_debit"),
        CheckConstraint(
            "status <> 'accepted' OR (contact_id IS NOT NULL AND decided_at IS NOT NULL)", name="accepted_complete"
        ),
        CheckConstraint("status = 'unconfirmed' OR confirmed_at IS NOT NULL", name="confirmed"),
        Index("ix_membership_applications_status", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Nicht erratbare Referenz für Antragsteller und Mitteilungen, z. B. „A-7K3M9QXP“
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unconfirmed")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="person")
    salutation: Mapped[str | None] = mapped_column(String(50))
    title: Mapped[str | None] = mapped_column(String(100))
    first_name: Mapped[str | None] = mapped_column(String(200))
    #: Nachname bzw. Name der Organisation
    last_name: Mapped[str] = mapped_column(String(300), nullable=False)
    #: Ansprechperson bei Organisationen
    contact_person: Mapped[str | None] = mapped_column(String(300))
    birth_date: Mapped[date | None] = mapped_column(Date)
    street: Mapped[str] = mapped_column(String(300), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    city: Mapped[str] = mapped_column(String(200), nullable=False)
    district: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(100))
    remark: Mapped[str | None] = mapped_column(Text)
    #: Gesetzliche Vertretung bei Minderjährigen (W-6); die Bestätigungsmail geht an sie
    guardian_name: Mapped[str | None] = mapped_column(String(300))
    guardian_email: Mapped[str | None] = mapped_column(String(320))
    contribution_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="RESTRICT"), nullable=False
    )
    additional_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    #: IBAN nur bei Lastschrift, verschlüsselt; das Mandat folgt auf Papier (W-5)
    iban_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    iban_masked: Mapped[str | None] = mapped_column(String(50))
    account_holder: Mapped[str | None] = mapped_column(String(200))
    desired_entry: Mapped[date] = mapped_column(Date, nullable=False)
    #: Nachweis für die Ermäßigung (W-4): verschlüsselt in der Dokumentablage
    proof_storage_key: Mapped[str | None] = mapped_column(String(200))
    proof_file_name: Mapped[str | None] = mapped_column(String(200))
    proof_kind: Mapped[str | None] = mapped_column(String(10))
    proof_size: Mapped[int | None] = mapped_column(Integer)
    proof_sha256: Mapped[str | None] = mapped_column(String(64))
    #: Bestätigte Rechtstexte (W-7): Liste aus Art, Fassung, ID und Prüfsumme der gültigen Fassung
    acknowledgements: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False, default=list)
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = created_at()
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Interne Begründung einer Ablehnung bzw. Notiz zum Rückzug (nicht an den Antragsteller)
    decision_note: Mapped[str | None] = mapped_column(String(2000))
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    __table_args__ = (
        CheckConstraint(check_in("kind", APPLICATION_EVENT_KINDS), name="kind"),
        Index("ix_application_events_application", "application_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("membership_applications.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    #: Text einer Rückfrage oder Antwort; bei Ablehnung die Mitteilung an den Antragsteller
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    #: Leer bei Ereignissen des Antragstellers
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


# ------------------------------------------------------------------------------- Beitragsänderung (0.6.2)

CHANGE_STATUSES = ("received", "in_review", "question", "approved", "rejected", "withdrawn")
CHANGE_STATUS_LABELS = {
    "received": "eingegangen",
    "in_review": "in Prüfung",
    "question": "Rückfrage offen",
    "approved": "genehmigt",
    "rejected": "abgelehnt",
    "withdrawn": "zurückgezogen",
}
OPEN_CHANGE_STATUSES = ("received", "in_review", "question")
CHANGE_EVENT_KINDS = ("submitted", "review", "question", "answer", "approved", "rejected", "withdrawn")


class ContributionChangeRequest(Base):
    """Antrag eines Mitglieds auf Beitragsänderung aus dem Portal (V-P-03, W-9, W-10).

    Das Mitglied hat sich über einen Einmallink an seine hinterlegte E-Mail-Adresse ausgewiesen. Die Genehmigung
    erzeugt eine neue zeitliche Beitragszuordnung ab ``effective_from`` („Ändern ab“); festgeschriebene Rechnungen
    bleiben unverändert."""

    __tablename__ = "contribution_change_requests"
    __table_args__ = (
        CheckConstraint(check_in("status", CHANGE_STATUSES), name="status"),
        CheckConstraint("additional_amount >= 0", name="additional_amount"),
        CheckConstraint("desired_from >= earliest_from", name="desired_after_earliest"),
        CheckConstraint(
            "status <> 'approved' OR (effective_from IS NOT NULL AND decided_at IS NOT NULL)",
            name="approved_complete",
        ),
        # Je Mitglied höchstens ein offener Antrag
        Index(
            "uq_contribution_change_requests_open",
            "contact_id",
            unique=True,
            postgresql_where=text("status IN ('received', 'in_review', 'question')"),
        ),  # fmt: skip
        Index("ix_contribution_change_requests_status", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Nicht erratbare Referenz, z. B. „B-7K3M9QXP“
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="received")
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    #: Beitragszuordnung, auf die sich der Antrag bezieht (leer: das Mitglied hatte keinen Beitrag)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("member_contributions.id", ondelete="SET NULL"))
    contribution_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="RESTRICT"), nullable=False
    )
    additional_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    #: Frühestmöglicher Termin beim Antrag (Beginn des nächsten Abrechnungszeitraums, W-10) und Wunschtermin
    earliest_from: Mapped[date] = mapped_column(Date, nullable=False)
    desired_from: Mapped[date] = mapped_column(Date, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_note: Mapped[str | None] = mapped_column(String(2000))
    #: Bei Genehmigung: wirksam ab und die neue Beitragszuordnung
    effective_from: Mapped[date | None] = mapped_column(Date)
    new_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("member_contributions.id", ondelete="SET NULL")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ChangeRequestEvent(Base):
    __tablename__ = "change_request_events"
    __table_args__ = (
        CheckConstraint(check_in("kind", CHANGE_EVENT_KINDS), name="kind"),
        Index("ix_change_request_events_request", "change_request_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    change_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_change_requests.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
