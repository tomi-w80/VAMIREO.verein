"""Datenübernahme: Abstimmungsprotokolle zum Stichtag (Phase 0.9.0, V-I-06, AT-15, Entscheidungen M-1 bis M-8).

Ein Protokoll stellt Vergleichswerte aus WISO (von Hand eingetragen) den Werten der Anwendung zum Stichtag gegenüber.
Ablauf: Entwurf → vorgelegt (Werte der Anwendung festgehalten) → bestätigt durch zwei verschiedene Personen (PDF).
Bestätigte Protokolle sind per Trigger unveränderlich und nicht löschbar; vorgelegte lassen sich nur bestätigen oder
zurückweisen (M-4, M-7).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

RECONCILIATION_STATUSES = ("draft", "submitted", "confirmed")


class Reconciliation(Base):
    __tablename__ = "reconciliations"
    __table_args__ = (
        CheckConstraint(check_in("status", RECONCILIATION_STATUSES), name="status"),
        CheckConstraint(
            "status = 'draft' OR (snapshot IS NOT NULL AND submitted_at IS NOT NULL)", name="submitted_complete"
        ),
        CheckConstraint(
            "status <> 'confirmed' OR (first_confirmed_at IS NOT NULL AND second_confirmed_at IS NOT NULL "
            "AND pdf IS NOT NULL AND pdf_sha256 IS NOT NULL)",
            name="confirmed_complete",
        ),
        CheckConstraint(
            "second_confirmed_by IS NULL OR first_confirmed_by IS NULL OR second_confirmed_by <> first_confirmed_by",
            name="two_persons",
        ),
        Index("ix_reconciliations_created", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    #: Bezeichnung, z. B. „Testmigration“ oder „Übernahme“
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    #: Stichtag dieses Protokolls (bei Anlage aus der Einstellung übernommen, M-8)
    cutoff_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    #: WISO-Werte und Begründungen der festen Zeilen: {Schlüssel: {"wiso": "…", "reason": "…"}}
    entries: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    #: Freie Zeilen: [{"label", "unit", "wiso", "app", "reason"}]
    free_rows: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    #: Beim Vorlegen festgehaltene Zeilen und Hinweise (M-4)
    snapshot: Mapped[dict | None] = mapped_column(JSONB)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    first_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    second_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    second_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Namen der Bestätigenden zum Zeitpunkt der Bestätigung (bleiben, auch wenn ein Konto später gelöscht wird)
    confirmed_names: Mapped[list | None] = mapped_column(JSONB)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    pdf: Mapped[bytes | None] = mapped_column(LargeBinary)
    pdf_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
