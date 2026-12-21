"""Rechnungen zu Beitragszuordnungen (Phase 0.3.1, V-B-04; Entscheidung B-12 vom 21.12.2026).

Die nächste Rechnung einer Zuordnung entsteht automatisch als **Entwurf** und wird erst nach Freigabe
weiterverarbeitet. Festschreibung mit Rechnungsnummer, PDF und Versand folgen mit 0.3.3; bis dahin kennt
die Tabelle nur die Zustände ``draft``, ``approved`` und ``discarded``.

Je Zuordnung und Zeitraumbeginn gibt es höchstens eine nicht verworfene Rechnung (partieller Unique-Index,
Migration 0004) – Schutz gegen Doppelabrechnung auch bei parallelen Läufen (AT-03).

Beträge ``numeric(12,2)`` (V-K-01). Die Rechnung hält ihre Beträge selbst fest; spätere Änderungen an Pool oder
Zuordnung wirken nur nach „Neu berechnen“ eines Entwurfs.

Anteilige Zeiträume (B-4, Abrechnung nach Geschäftsjahr, 0.3.2): ``share_*`` hält den angewandten Anteil fest
(z. B. 5 von 12 Monaten); ``base_amount`` und ``additional_amount`` sind dann bereits die anteiligen Beträge.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk
from app.models.contributions import ContributionType, MemberContribution

INVOICE_STATUSES = ("draft", "approved", "discarded")
INVOICE_ORIGINS = ("automatic", "manual")
SHARE_UNITS = ("month", "day")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(check_in("status", INVOICE_STATUSES), name="status"),
        CheckConstraint(check_in("origin", INVOICE_ORIGINS), name="origin"),
        CheckConstraint("period_end >= period_start", name="period_range"),
        CheckConstraint("base_amount >= 0 AND additional_amount >= 0", name="amounts_not_negative"),
        CheckConstraint("total = base_amount + additional_amount", name="total_sum"),
        CheckConstraint(
            "(share_numerator IS NULL AND share_denominator IS NULL AND share_unit IS NULL) OR "
            "(share_numerator >= 0 AND share_denominator > 0 AND share_numerator < share_denominator AND "
            + check_in("share_unit", SHARE_UNITS)
            + ")",
            name="share",
        ),
        CheckConstraint("status <> 'approved' OR approved_at IS NOT NULL", name="approved_has_time"),
        CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name="discarded_has_reason",
        ),
        Index(
            "uq_invoices_assignment_period",
            "member_contribution_id",
            "period_start",
            unique=True,
            postgresql_where=text("status <> 'discarded'"),
        ),
        Index("ix_invoices_status", "status", "invoice_date"),
        Index("ix_invoices_contact", "contact_id"),
        Index("ix_invoices_recipient", "recipient_contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    member_contribution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("member_contributions.id", ondelete="RESTRICT"), nullable=False
    )
    #: Mitglied, für das der Beitrag anfällt
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    #: Rechnungsempfänger: der abweichende Zahler der Zuordnung, sonst das Mitglied
    recipient_contact_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False
    )
    contribution_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="RESTRICT"), nullable=False
    )
    interval: Mapped[str] = mapped_column(String(20), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    base_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    additional_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    #: Angewandter Anteil bei unterjährigem Beginn (None: voller Betrag)
    share_numerator: Mapped[int | None] = mapped_column(Integer)
    share_denominator: Mapped[int | None] = mapped_column(Integer)
    share_unit: Mapped[str | None] = mapped_column(String(10))
    payment_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment_terms.id", ondelete="RESTRICT"))
    text_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("text_templates.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    #: automatic = täglicher Lauf, manual = „Fällige jetzt erzeugen“
    origin: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = created_at()
    #: None beim automatischen Lauf
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discard_reason: Mapped[str | None] = mapped_column(String(500))
    #: Wer den Entwurf zuletzt neu berechnet hat (Vier-Augen-Prinzip, B-11)
    recalculated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    contribution_type: Mapped[ContributionType] = relationship(lazy="joined")
    assignment: Mapped[MemberContribution] = relationship(lazy="select")
