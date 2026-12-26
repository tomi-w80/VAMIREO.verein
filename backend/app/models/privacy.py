"""Löschliste nach dem Löschkonzept (Phase 0.5.5, OE-15, docs/DATENSCHUTZ.md §4).

Die Anwendung löscht nichts selbst. Fällige Personen und Bankverbindungen werden berechnet und angezeigt; eine Person
mit ``privacy.deletions`` schlägt vor, eine zweite Person mit demselben Recht gibt frei (Vier-Augen-Prinzip). Erst
dann wird anonymisiert bzw. werden die Bankdaten gelöscht. Ein Vorgang kann mit Grund zurückgestellt werden; er
erscheint dann erst ab dem angegebenen Datum wieder in der Liste.

Ein Vorgang speichert keine Namen oder Bankdaten: Bezeichnung und Angaben werden aus dem Kontakt bzw. der
Bankverbindung gelesen, die nach der Ausführung selbst keinen Personenbezug mehr haben.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, uuid_pk

DELETION_KINDS = ("contact", "bank_account")
DELETION_STATUSES = ("proposed", "executed", "deferred")


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"
    __table_args__ = (
        CheckConstraint(check_in("kind", DELETION_KINDS), name="kind"),
        CheckConstraint(check_in("status", DELETION_STATUSES), name="status"),
        CheckConstraint("(kind = 'bank_account') = (bank_account_id IS NOT NULL)", name="bank_account_kind"),
        CheckConstraint(
            "status <> 'executed' OR (executed_at IS NOT NULL AND approved_by IS NOT NULL)", name="executed_complete"
        ),  # fmt: skip
        CheckConstraint(
            "status <> 'deferred' OR (deferred_until IS NOT NULL AND decision_reason IS NOT NULL)",
            name="deferred_complete",
        ),  # fmt: skip
        # Vier-Augen-Prinzip: wer vorgeschlagen hat, gibt nicht frei
        CheckConstraint("approved_by IS NULL OR approved_by <> proposed_by", name="four_eyes"),
        Index(
            "uq_deletion_requests_open_contact",
            "contact_id",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'contact'"),
        ),  # fmt: skip
        Index(
            "uq_deletion_requests_open_bank",
            "bank_account_id",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'bank_account'"),
        ),  # fmt: skip
        Index("ix_deletion_requests_contact", "contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="proposed")
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"), nullable=False)
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("member_bank_accounts.id", ondelete="RESTRICT")
    )
    #: Fälligkeit beim Vorschlag bzw. Zurückstellen (zur Nachvollziehbarkeit)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    proposed_at: Mapped[datetime] = created_at()
    #: Bei einem direkt zurückgestellten Fall die zurückstellende Person
    proposed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    proposal_note: Mapped[str | None] = mapped_column(String(500))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Umfang der Ausführung (Anzahl entfernter Angaben je Art), ohne Personendaten
    result: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    deferred_until: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
