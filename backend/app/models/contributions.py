"""Beiträge und Spenden (Phase 0.3.0, V-B-01 bis V-B-03).

* ``contribution_types``: Pool der Beiträge und Spenden („Normaltarif“, „ermäßigt“, „Spende“ …), frei erweiterbar.
* ``contribution_rates``: Betrag eines Pooleintrags ab einem Datum. Vergangene Beträge sind unveränderlich;
  eine Änderung ist immer eine neue Version (keine rückwirkende Änderung, AT-02).
* ``payment_terms``: Zahlungsarten wie „30 Tage“ (Überweisung mit Zahlungsziel) oder „bar“.
* ``text_templates``: Textbausteine mit sicheren Platzhaltern (``app.domain.placeholders``).
* ``member_contributions``: Zuordnung eines Pooleintrags zu einem Kontakt mit zuzüglichem Betrag, Intervall,
  Datum der nächsten Rechnung, Zahler, Zahlungsart und Textbaustein. Änderungen am Betrag ab einem Datum
  beenden die Zuordnung und legen eine neue an; so bleibt jeder frühere Stand erhalten (V-B-02).

Beträge ``numeric(12,2)`` (V-K-01). Für denselben Pooleintrag darf ein Kontakt keine zeitlich überlappenden
Zuordnungen haben (Exclusion-Constraint, Migration 0003).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.domain.contributions import Basis, Interval, Proration
from app.models._types import check_in, created_at, updated_at, uuid_pk

INTERVALS = tuple(i.value for i in Interval)
BASES = tuple(b.value for b in Basis)
PRORATIONS = tuple(p.value for p in Proration)
CONTRIBUTION_KINDS = ("contribution", "donation")
PAYMENT_METHODS = ("transfer", "cash", "direct_debit")  # Lastschrift ab 0.4.2


class ContributionType(Base):
    __tablename__ = "contribution_types"
    __table_args__ = (
        CheckConstraint(check_in("kind", CONTRIBUTION_KINDS), name="kind"),
        CheckConstraint(check_in("default_interval", INTERVALS), name="default_interval"),
        CheckConstraint(check_in("billing_basis", BASES), name="billing_basis"),
        CheckConstraint(check_in("proration", PRORATIONS), name="proration"),
        CheckConstraint("free_last_months BETWEEN 1 AND 11", name="free_last_months"),
        CheckConstraint(
            "billing_basis = 'fiscal_year' OR (proration = 'none' AND free_last_months IS NULL)",
            name="proration_needs_fiscal_year",
        ),
        Index("uq_contribution_types_name", text("lower(name)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="contribution")
    description: Mapped[str | None] = mapped_column(Text)
    default_interval: Mapped[str] = mapped_column(String(20), nullable=False, default=Interval.YEARLY.value)
    #: Einträge derselben Gruppe (z. B. „Grundbeitrag“: Normaltarif, ermäßigt) schließen sich zeitlich aus
    exclusive_group: Mapped[str | None] = mapped_column(String(50))
    default_payment_term_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payment_terms.id", ondelete="RESTRICT")
    )
    default_text_template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("text_templates.id", ondelete="RESTRICT")
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    #: Abrechnungsgrundlage (B-4): individuell ab „Nächste Rechnung“ oder nach Geschäftsjahr
    billing_basis: Mapped[str] = mapped_column(
        String(20), nullable=False, default=Basis.INDIVIDUAL.value, server_default=Basis.INDIVIDUAL.value
    )
    #: Regel für unterjährig beginnende Zeiträume (nur nach Geschäftsjahr)
    proration: Mapped[str] = mapped_column(
        String(20), nullable=False, default=Proration.NONE.value, server_default=Proration.NONE.value
    )
    #: Beginn eines anteiligen Zeitraums in den letzten N Monaten des Geschäftsjahres: beitragsfrei
    free_last_months: Mapped[int | None] = mapped_column(SmallInteger)
    #: zzgl. Betrag ebenfalls anteilig berechnen
    prorate_additional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    #: Im Mitgliederportal als Beitrag wählbar (W-3, 0.6.1)
    portal_offered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    #: Im Portal kann ein Nachweis für die Ermäßigung hochgeladen werden (W-4, 0.6.1)
    portal_proof: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    rates: Mapped[list["ContributionRate"]] = relationship(
        back_populates="contribution_type", order_by="ContributionRate.valid_from", cascade="all, delete-orphan"
    )


class ContributionRate(Base):
    __tablename__ = "contribution_rates"
    __table_args__ = (
        UniqueConstraint("contribution_type_id", "valid_from"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contribution_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="CASCADE"), nullable=False
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    contribution_type: Mapped[ContributionType] = relationship(back_populates="rates")


class PaymentTerm(Base):
    __tablename__ = "payment_terms"
    __table_args__ = (
        CheckConstraint(check_in("method", PAYMENT_METHODS), name="method"),
        CheckConstraint("due_days BETWEEN 0 AND 365", name="due_days"),
        Index("uq_payment_terms_name", text("lower(name)"), unique=True),
        Index("uq_payment_terms_default", "is_default", unique=True, postgresql_where=text("is_default")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False, default="transfer")
    due_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class TextTemplate(Base):
    __tablename__ = "text_templates"
    __table_args__ = (
        Index("uq_text_templates_name", text("lower(name)"), unique=True),
        Index("uq_text_templates_default", "is_default", unique=True, postgresql_where=text("is_default")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # Rechnungstitel
    line_label: Mapped[str] = mapped_column(String(300), nullable=False)  # Positionsbezeichnung
    intro: Mapped[str] = mapped_column(Text, nullable=False, default="")
    closing: Mapped[str] = mapped_column(Text, nullable=False, default="")
    payment_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class MemberContribution(Base):
    __tablename__ = "member_contributions"
    __table_args__ = (
        CheckConstraint(check_in("interval", INTERVALS), name="interval"),
        CheckConstraint("additional_amount >= 0", name="additional_not_negative"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="valid_range"),
        CheckConstraint("next_invoice_date IS NULL OR next_invoice_date >= valid_from", name="next_after_start"),
        CheckConstraint("anchor_day BETWEEN 1 AND 31", name="anchor_day"),
        CheckConstraint("payer_contact_id IS NULL OR payer_contact_id <> contact_id", name="payer_not_self"),
        Index("ix_member_contributions_contact", "contact_id", "valid_from"),
        Index("ix_member_contributions_next", "next_invoice_date"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    contribution_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contribution_types.id", ondelete="RESTRICT"), nullable=False
    )
    additional_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    interval: Mapped[str] = mapped_column(String(20), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date)
    #: Beginn des nächsten Abrechnungszeitraums; None, wenn nichts mehr abzurechnen ist (einmalig, abgerechnet)
    next_invoice_date: Mapped[date | None] = mapped_column(Date)
    #: Tag im Monat, an dem die Rechnungen fällig werden (bleibt über kurze Monate hinweg erhalten)
    anchor_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    payer_contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    payment_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payment_terms.id", ondelete="RESTRICT"))
    text_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("text_templates.id", ondelete="RESTRICT"))
    note: Mapped[str | None] = mapped_column(String(500))
    #: Begründung, wenn sich die Zuordnung bewusst mit einer anderen derselben Gruppe überschneidet (V-B-02)
    overlap_reason: Mapped[str | None] = mapped_column(String(500))
    #: Vorgänger bei einer Änderung ab einem Datum
    previous_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("member_contributions.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    contribution_type: Mapped[ContributionType] = relationship(lazy="joined")
    payment_term: Mapped[PaymentTerm | None] = relationship(lazy="joined")
    text_template: Mapped[TextTemplate | None] = relationship(lazy="joined")
