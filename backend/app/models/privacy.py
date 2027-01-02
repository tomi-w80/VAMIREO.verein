"""Löschliste nach dem Löschkonzept (Phase 0.5.5, OE-15, docs/DATENSCHUTZ.md §4).

Die Anwendung löscht nichts selbst. Fällige Personen und Bankverbindungen werden berechnet und angezeigt; eine Person
mit ``privacy.deletions`` schlägt vor, eine zweite Person mit demselben Recht gibt frei (Vier-Augen-Prinzip). Erst
dann wird anonymisiert bzw. werden die Bankdaten gelöscht. Ein Vorgang kann mit Grund zurückgestellt werden; er
erscheint dann erst ab dem angegebenen Datum wieder in der Liste.

Ein Vorgang speichert keine Namen oder Bankdaten: Bezeichnung und Angaben werden aus dem Kontakt bzw. der
Bankverbindung gelesen, die nach der Ausführung selbst keinen Personenbezug mehr haben.

Ab 0.6.2 (W-13) auch abgelehnte und zurückgezogene Anträge aus dem Mitgliederportal: Aufnahmeanträge (ohne Kontakt)
und Anträge auf Beitragsänderung, jeweils 6 Monate nach der Entscheidung. Ausgeführt wird der Antrag gelöscht; der
Vorgang behält nur die Referenz des Antrags.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, uuid_pk

DELETION_KINDS = ("contact", "bank_account", "application", "change_request", "circular", "records")
DELETION_STATUSES = ("proposed", "executed", "deferred")


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"
    __table_args__ = (
        CheckConstraint(check_in("kind", DELETION_KINDS), name="kind"),
        CheckConstraint(check_in("status", DELETION_STATUSES), name="status"),
        CheckConstraint("(kind = 'bank_account') = (bank_account_id IS NOT NULL)", name="bank_account_kind"),
        # Aufnahmeanträge haben (noch) keinen Kontakt; alle anderen Vorgänge betreffen einen Kontakt
        # Rundschreiben (ab 0.7.4) betreffen viele Kontakte und haben deshalb ebenfalls keinen
        # Buchhaltungsunterlagen eines Kalenderjahres (ab 0.9.3) ebenso
        CheckConstraint("(kind IN ('application', 'circular', 'records')) = (contact_id IS NULL)", name="contact_kind"),
        CheckConstraint("(kind = 'records') = (records_year IS NOT NULL)", name="records_kind"),
        CheckConstraint("circular_id IS NULL OR kind = 'circular'", name="circular_kind"),
        CheckConstraint("status <> 'proposed' OR kind <> 'circular' OR circular_id IS NOT NULL", name="circular_open"),
        CheckConstraint("application_id IS NULL OR kind = 'application'", name="application_kind"),
        CheckConstraint("change_request_id IS NULL OR kind = 'change_request'", name="change_request_kind"),
        # Offene Vorschläge zu Anträgen zeigen auf den Antrag; nach Ausführung oder Löschen mit der Person ist er leer
        CheckConstraint(
            "status <> 'proposed' OR kind <> 'application' OR application_id IS NOT NULL", name="application_open"
        ),
        CheckConstraint(
            "status <> 'proposed' OR kind <> 'change_request' OR change_request_id IS NOT NULL",
            name="change_request_open",
        ),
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
        Index(
            "uq_deletion_requests_open_application",
            "application_id",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'application'"),
        ),  # fmt: skip
        Index(
            "uq_deletion_requests_open_change",
            "change_request_id",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'change_request'"),
        ),  # fmt: skip
        Index(
            "uq_deletion_requests_open_circular",
            "circular_id",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'circular'"),
        ),  # fmt: skip
        Index(
            "uq_deletion_requests_open_records",
            "records_year",
            unique=True,
            postgresql_where=text("status = 'proposed' AND kind = 'records'"),
        ),  # fmt: skip
        Index("ix_deletion_requests_contact", "contact_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="proposed")
    #: Leer nur bei Aufnahmeanträgen (es gibt noch keinen Kontakt)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="RESTRICT"))
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("member_bank_accounts.id", ondelete="RESTRICT")
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("membership_applications.id", ondelete="SET NULL")
    )
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contribution_change_requests.id", ondelete="SET NULL")
    )
    circular_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("circulars.id", ondelete="SET NULL"))
    #: Kalenderjahr der Buchhaltungsunterlagen (Art ``records``, 0.9.3, LB-1)
    records_year: Mapped[int | None] = mapped_column(Integer)
    #: Referenz des Antrags (bleibt nach dem Löschen des Antrags erhalten, ohne Personenbezug)
    object_reference: Mapped[str | None] = mapped_column(String(20))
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
