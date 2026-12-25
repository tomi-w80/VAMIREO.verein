"""Klassifikation und Buchungen (Phase 0.5.0, docs/KONZEPT_PHASE_0.5.md §2).

- ``ClassCategory`` → ``ClassType`` (Kosten-/Erlösart) → ``ClassPurpose`` (Verwendung): dreistufige Klassifikation
  (V-K-02). Werte sind sortier-, deaktivier- und mit Gültigkeit versehbar; benutzte Werte werden nie gelöscht.
- ``ClassNameHistory``: frühere Codes und Namen (Umbenennungen nachvollziehbar).
- ``Project``: gemeinsame Projektliste; ein Projekt kann als Förderprojekt gekennzeichnet sein (P-3).
- ``Booking`` / ``BookingSplit``: fachliche Zuordnung eines Umsatzes bzw. einer Kassenbuchung in beliebig viele
  Teilpositionen (V-K-03). Der Umsatz selbst bleibt unverändert; Auswertungen zählen nur die Teilpositionen.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

DIRECTIONS = ("income", "expense", "both")
#: Steuerliche Bereiche des Vereins (V-K-05, P-8), optional
SPHERES = ("ideell", "vermoegen", "zweck", "wirtschaft")
BOOKING_STATUSES = ("open", "partial", "complete")
CLASS_OBJECTS = ("category", "type", "purpose", "project")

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
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class Project(Base):
    """Projekt, optional Förderprojekt (P-3). Fördergeber, Bescheid und Budget folgen mit 0.5.4."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on", name="period"),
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
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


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
        Index("uq_bookings_transaction", "transaction_id", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")
    booking_text: Mapped[str | None] = mapped_column(String(200))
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
