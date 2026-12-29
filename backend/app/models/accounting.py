"""Klassifikation und Buchungen (Phase 0.5.0, docs/KONZEPT_PHASE_0.5.md §2).

- ``ClassCategory`` → ``ClassType`` (Kosten-/Erlösart) → ``ClassPurpose`` (Verwendung): dreistufige Klassifikation
  (V-K-02). Werte sind sortier-, deaktivier- und mit Gültigkeit versehbar; benutzte Werte werden nie gelöscht.
- ``ClassNameHistory``: frühere Codes und Namen (Umbenennungen nachvollziehbar).
- ``Project``: gemeinsame Projektliste; ein Projekt kann als Förderprojekt gekennzeichnet sein (P-3).
- ``Booking`` / ``BookingSplit``: fachliche Zuordnung eines Umsatzes bzw. einer Kassenbuchung in beliebig viele
  Teilpositionen (V-K-03). Der Umsatz selbst bleibt unverändert; Auswertungen zählen nur die Teilpositionen.
- Ab 0.5.1: Festschreiben mit Belegnummer (``ReceiptCounter``, P-5), Korrektur als neue Buchung mit Verweis auf die
  ersetzte (V-K-04), Vorgabe-Klassifikation für Rechnungen (``ClassDefault``, P-4) und Periodenabschluss
  (``PeriodLock``, P-7). Festgeschriebene Buchungen und ihre Teilpositionen sind per Datenbank-Trigger unveränderlich.
- Ab 0.7.6: ``Budget`` – Planbetrag je Geschäftsjahr und Richtung für eine Kosten-/Erlösart, eine Verwendung, ein
  Projekt oder eine Kombination (BU-1); Kontonummer für die Steuerberatung an der Kosten-/Erlösart (BU-6).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

DIRECTIONS = ("income", "expense", "both")
#: Steuerliche Bereiche des Vereins (V-K-05, P-8), optional
SPHERES = ("ideell", "vermoegen", "zweck", "wirtschaft")
BOOKING_STATUSES = ("open", "partial", "complete")
CLASS_OBJECTS = ("category", "type", "purpose", "project")
#: Herkunft einer Teilposition: von Hand oder Vorbelegung aus einer zugeordneten Rechnung (P-4)
SPLIT_ORIGINS = ("manual", "invoice")
#: Vorgabe-Klassifikation für Rechnungen: Pooleintrag (Beitrag), zzgl. Betrag eines Pooleintrags, Erlös
DEFAULT_OBJECTS = ("pool", "pool_extra", "revenue")
#: Budgets gelten für eine Richtung (BU-2)
BUDGET_DIRECTIONS = ("income", "expense")
#: Kontonummer für die Steuerberatung (BU-6): nur Ziffern, 1 bis 8 Stellen
TAX_ACCOUNT_CHECK = "tax_account IS NULL OR tax_account ~ '^[0-9]{1,8}$'"

_VALIDITY = "valid_from IS NULL OR valid_to IS NULL OR valid_from <= valid_to"


class ClassCategory(Base):
    __tablename__ = "class_categories"
    __table_args__ = (
        CheckConstraint(check_in("direction", DIRECTIONS), name="direction"),
        CheckConstraint(_VALIDITY, name="validity"),
        Index("uq_class_categories_code", text("lower(code)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ClassType(Base):
    """Kosten- bzw. Erlösart, gehört genau einer Kategorie."""

    __tablename__ = "class_types"
    __table_args__ = (
        CheckConstraint(check_in("direction", DIRECTIONS), name="direction"),
        CheckConstraint(f"default_sphere IS NULL OR {check_in('default_sphere', SPHERES)}", name="default_sphere"),
        CheckConstraint(_VALIDITY, name="validity"),
        CheckConstraint(TAX_ACCOUNT_CHECK, name="tax_account"),
        Index("uq_class_types_code", text("lower(code)"), unique=True),
        Index("ix_class_types_category", "category_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("class_categories.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    default_sphere: Mapped[str | None] = mapped_column(String(12))
    #: Kontonummer für den Export an die Steuerberatung (0.7.6, BU-6)
    tax_account: Mapped[str | None] = mapped_column(String(8))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class Project(Base):
    """Projekt, optional Förderprojekt (P-3) mit Fördergeber, Bescheid, Budget und Stichtag (0.5.4, V-D-03)."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on", name="period"),
        CheckConstraint("budget IS NULL OR budget >= 0", name="budget"),
        CheckConstraint("own_share IS NULL OR own_share >= 0", name="own_share"),
        Index("uq_projects_code", text("lower(code)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_funding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    #: Förderangaben (0.5.4, nur bei Förderprojekten belegt)
    funder: Mapped[str | None] = mapped_column(String(200))
    file_reference: Mapped[str | None] = mapped_column(String(100))
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    own_share: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    report_date: Mapped[date | None] = mapped_column(Date)
    #: Aufbewahren bis (OE-15): Belege des Projekts frühestens danach zur Löschung vorschlagen
    retain_until: Mapped[date | None] = mapped_column(Date)
    funding_note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ProjectEligibility(Base):
    """Förderfähige Kosten-/Erlösart oder Verwendung eines Förderprojekts (0.5.4, V-D-03; nur Prüfhilfe)."""

    __tablename__ = "project_eligibilities"
    __table_args__ = (
        CheckConstraint("(type_id IS NULL) <> (purpose_id IS NULL)", name="one_target"),
        Index(
            "uq_project_eligibilities_type",
            "project_id",
            "type_id",
            unique=True,
            postgresql_where=text("type_id IS NOT NULL"),
        ),
        Index(
            "uq_project_eligibilities_purpose",
            "project_id",
            "purpose_id",
            unique=True,
            postgresql_where=text("purpose_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_types.id", ondelete="RESTRICT"))
    purpose_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_purposes.id", ondelete="RESTRICT"))


class ProjectDocument(Base):
    """Dokument eines Projekts, z. B. Förderbescheid (0.5.4, V-D-03)."""

    __tablename__ = "project_documents"
    __table_args__ = (Index("uq_project_documents", "project_id", "document_id", unique=True),)

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


class ClassPurpose(Base):
    """Verwendung unterhalb einer Kosten-/Erlösart; optional mit einem Projekt verknüpft (V-K-02)."""

    __tablename__ = "class_purposes"
    __table_args__ = (
        CheckConstraint(_VALIDITY, name="validity"),
        Index("uq_class_purposes_code", "type_id", text("lower(code)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("class_types.id", ondelete="RESTRICT"), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ClassNameHistory(Base):
    """Früherer Code bzw. Name eines Klassifikationswerts oder Projekts (V-K-02: Umbenennungen nachvollziehbar)."""

    __tablename__ = "class_name_history"
    __table_args__ = (
        CheckConstraint(check_in("object_type", CLASS_OBJECTS), name="object_type"),
        Index("ix_class_name_history_object", "object_type", "object_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    object_type: Mapped[str] = mapped_column(String(10), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    #: bis zu diesem Zeitpunkt galt der Wert
    replaced_at: Mapped[datetime] = created_at()
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Booking(Base):
    """Fachliche Zuordnung eines Umsatzes (V-K-01, V-K-04). Höchstens eine je Umsatz."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(check_in("status", BOOKING_STATUSES), name="status"),
        CheckConstraint(
            "finalized_at IS NULL OR (receipt_number IS NOT NULL AND status = 'complete')", name="finalized_complete"
        ),
        CheckConstraint("superseded_at IS NULL OR finalized_at IS NOT NULL", name="superseded_only_finalized"),
        #: je Umsatz höchstens eine aktive Buchung; ersetzte Buchungen bleiben als Historie (V-K-04)
        Index("uq_bookings_transaction", "transaction_id", unique=True, postgresql_where=text("superseded_at IS NULL")),
        Index("uq_bookings_receipt_number", "receipt_number", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")
    booking_text: Mapped[str | None] = mapped_column(String(200))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Belegnummer, vergeben beim Festschreiben: Geschäftsjahr-Kontokürzel-laufende Nummer (P-5)
    receipt_number: Mapped[str | None] = mapped_column(String(40))
    #: Buchung, die diese Buchung korrigiert (ersetzt)
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bookings.id", ondelete="RESTRICT"))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    correction_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class BookingSplit(Base):
    """Teilposition einer Buchung (V-K-03): Betrag mit dem Vorzeichen des Umsatzes und vollständige Klassifikation."""

    __tablename__ = "booking_splits"
    __table_args__ = (
        CheckConstraint("amount <> 0", name="amount_not_zero"),
        CheckConstraint(f"sphere IS NULL OR {check_in('sphere', SPHERES)}", name="sphere"),
        CheckConstraint(check_in("origin", SPLIT_ORIGINS), name="origin"),
        Index("uq_booking_splits_position", "booking_id", "position", unique=True),
        Index("ix_booking_splits_purpose", "purpose_id"),
        Index("ix_booking_splits_project", "project_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("class_categories.id", ondelete="RESTRICT"), nullable=False
    )
    type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("class_types.id", ondelete="RESTRICT"), nullable=False)
    purpose_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("class_purposes.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"))
    sphere: Mapped[str | None] = mapped_column(String(12))
    comment: Mapped[str | None] = mapped_column(String(300))
    origin: Mapped[str] = mapped_column(String(10), nullable=False, default="manual", server_default="manual")
    #: Rechnung, aus deren Zuordnung die Teilposition vorbelegt wurde
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"))


class ClassDefault(Base):
    """Vorgabe-Klassifikation für Zahlungen auf Rechnungen (P-4): je Pooleintrag, zzgl. Betrag und Erlös."""

    __tablename__ = "class_defaults"
    __table_args__ = (
        CheckConstraint(check_in("object_type", DEFAULT_OBJECTS), name="object_type"),
        Index("uq_class_defaults_object", "object_type", "object_id", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    object_type: Mapped[str] = mapped_column(String(12), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("class_categories.id", ondelete="RESTRICT"), nullable=False
    )
    type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("class_types.id", ondelete="RESTRICT"), nullable=False)
    purpose_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("class_purposes.id", ondelete="RESTRICT"), nullable=False)
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ReceiptCounter(Base):
    """Fortlaufende Belegnummer je Vereinskonto und Geschäftsjahr (P-5); Vergabe erst beim Festschreiben."""

    __tablename__ = "receipt_counters"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("finance_accounts.id", ondelete="RESTRICT"), primary_key=True
    )
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PeriodLock(Base):
    """Abgeschlossener Zeitraum (P-7). Solange nicht wiedergeöffnet, sind Umsätze und Buchungen darin gesperrt."""

    __tablename__ = "period_locks"
    __table_args__ = (
        CheckConstraint("date_from <= date_to", name="period"),
        CheckConstraint("reopened_at IS NULL OR reopen_reason IS NOT NULL", name="reopen_reason_required"),
        Index("ix_period_locks_range", "date_from", "date_to"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    date_from: Mapped[date] = mapped_column(Date, nullable=False)
    date_to: Mapped[date] = mapped_column(Date, nullable=False)
    #: Zeitraum entspricht genau einem Geschäftsjahr (Jahresabschluss)
    is_fiscal_year: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: Stand je Konto zum Ende des Zeitraums, beim Abschluss bestätigt
    balances: Mapped[list] = mapped_column(JSONB, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    closed_at: Mapped[datetime] = created_at()
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopened_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reopen_reason: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class Budget(Base):
    """Planbetrag je Geschäftsjahr (0.7.6, BU-1 bis BU-5).

    Gilt für eine Kosten-/Erlösart, eine Verwendung (mit ihrer Art), ein Projekt oder eine Kombination; je Jahr,
    Richtung und Kombination höchstens ein Budget. Das Ist wird nie gespeichert, sondern aus den Teilpositionen
    berechnet.
    """

    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint(check_in("direction", BUDGET_DIRECTIONS), name="direction"),
        CheckConstraint("amount >= 0", name="amount"),
        CheckConstraint("fiscal_year BETWEEN 2000 AND 2100", name="fiscal_year"),
        CheckConstraint("type_id IS NOT NULL OR project_id IS NOT NULL", name="target"),
        CheckConstraint("purpose_id IS NULL OR type_id IS NOT NULL", name="purpose_with_type"),
        Index(
            "uq_budgets_target",
            "fiscal_year",
            "direction",
            "type_id",
            "purpose_id",
            "project_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_types.id", ondelete="RESTRICT"))
    purpose_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_purposes.id", ondelete="RESTRICT"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
