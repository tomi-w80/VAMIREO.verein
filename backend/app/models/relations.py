"""Gruppen, Haushalte, gesetzliche Vertretung und Ehrungen (0.7.5, V-M-04, Entscheidungen I-1 bis I-8).

* Gruppen und Abteilungen sind Stammdaten wie die Funktionen: Name, Art (freie Bezeichnung), optional eine
  übergeordnete Gruppe und die Leitung als Hinweis. Kontakte gehören einer Gruppe mit Zeitraum von/bis an (I-1).
* Ein Haushalt fasst Kontakte ausdrücklich zusammen; ein Kontakt gehört höchstens einem Haushalt an. Beziehungen
  werden nie aus Nachnamen oder Anschrift abgeleitet (I-2).
* Die gesetzliche Vertretung eines minderjährigen Mitglieds ist ein bestehender Kontakt oder frei erfasst; höchstens
  zwei je Mitglied (I-4).
* Ehrungsarten sind Stammdaten; je Kontakt beliebig viele Ehrungen mit Datum der Verleihung (I-5).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

HOUSEHOLD_ROLES = ("parent", "partner", "child", "other")


class MemberGroup(Base):
    __tablename__ = "member_groups"
    __table_args__ = (
        Index("uq_member_groups_name", text("lower(name)"), unique=True),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    #: freie Art, z. B. Abteilung, Gruppe, Mannschaft, Kurs
    kind: Mapped[str | None] = mapped_column(String(50))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("member_groups.id", ondelete="RESTRICT"))
    #: Leitung als Hinweis (frei, z. B. „Erika Beispiel, Übungsleitung“)
    leader: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ContactGroup(Base):
    """Zugehörigkeit eines Kontakts zu einer Gruppe mit Zeitraum; offene Grenzen = unbefristet."""

    __tablename__ = "contact_groups"
    __table_args__ = (
        CheckConstraint("valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from", name="period"),
        Index("ix_contact_groups_contact", "contact_id"),
        Index("ix_contact_groups_group", "group_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("member_groups.id", ondelete="RESTRICT"), nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    group: Mapped[MemberGroup] = relationship(lazy="joined")

    __mapper_args__ = {"version_id_col": version}


class Household(Base):
    __tablename__ = "households"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    members: Mapped[list["HouseholdMember"]] = relationship(
        back_populates="household", cascade="all, delete-orphan", order_by="HouseholdMember.created_at"
    )

    __mapper_args__ = {"version_id_col": version}


class HouseholdMember(Base):
    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint("contact_id", name="uq_household_members_contact"),
        CheckConstraint(check_in("role", HOUSEHOLD_ROLES), name="role"),
        Index("ix_household_members_household", "household_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    household_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), nullable=False)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    household: Mapped[Household] = relationship(back_populates="members")


class LegalGuardian(Base):
    """Gesetzliche Vertretung: verknüpfter Kontakt oder frei erfasste Angaben (Name Pflicht)."""

    __tablename__ = "legal_guardians"
    __table_args__ = (
        CheckConstraint("guardian_contact_id IS NULL OR guardian_contact_id <> contact_id", name="not_self"),
        CheckConstraint("guardian_contact_id IS NOT NULL OR name IS NOT NULL", name="linked_or_named"),
        Index("ix_legal_guardians_contact", "contact_id"),
        Index("ix_legal_guardians_guardian", "guardian_contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    guardian_contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    #: z. B. Mutter, Vater, Vormund (frei)
    relation: Mapped[str | None] = mapped_column(String(50))
    name: Mapped[str | None] = mapped_column(String(300))
    street: Mapped[str | None] = mapped_column(String(300))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    city: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class HonorType(Base):
    __tablename__ = "honor_types"
    __table_args__ = (
        Index("uq_honor_types_name", text("lower(name)"), unique=True),
        CheckConstraint("min_years IS NULL OR min_years BETWEEN 1 AND 100", name="min_years"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    #: Hinweis „ab X Jahren Mitgliedschaft“ (Jubiläumsliste)
    min_years: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class ContactHonor(Base):
    __tablename__ = "contact_honors"
    __table_args__ = (
        Index("ix_contact_honors_contact", "contact_id"),
        Index("ix_contact_honors_type", "honor_type_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    honor_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("honor_types.id", ondelete="RESTRICT"), nullable=False)
    awarded_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    honor_type: Mapped[HonorType] = relationship(lazy="joined")

    __mapper_args__ = {"version_id_col": version}
