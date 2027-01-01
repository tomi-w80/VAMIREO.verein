"""Bankzugänge und Abrufläufe (Phase 0.4.4, V-F-02, V-F-04, V-F-08, ADR 0001, docs/KONZEPT_PHASE_0.4.md §8).

- ``BankConnection``: Bankzugang **einer Person** (Adapter, Anmeldename verschlüsselt, gewähltes TAN-Verfahren,
  Status mit Sperre nach falschen PINs). Die PIN wird nie gespeichert, eine TAN ebenso wenig.
- ``BankConnectionAccount``: bei der Synchronisierung gemeldete Konten, verknüpft mit einem Vereinskonto (gleiche IBAN).
- ``BankSyncRun``: ein Abruf (Synchronisierung oder Umsätze) als Zustandsmaschine; während einer offenen Freigabe hält
  er den Zustand des Adapters verschlüsselt und ohne PIN/TAN, höchstens bis ``expires_at``. Ein Umsatzabruf erzeugt
  einen Kontoauszug-Import (Vorschau), der wie ein hochgeladener Auszug geprüft und übernommen wird.
- ``FintsBank`` (0.9.1, FT-1): von der Administration gepflegte Bank mit BLZ und FinTS-Adresse; der Server muss in der
  Positivliste der Installation stehen. ``accepted_on`` vermerkt die bestandene Abnahme AT-05 (FT-6).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

BANK_ADAPTERS = ("simulation", "fints")
CONNECTION_STATUSES = ("created", "synchronized", "locked")
RUN_KINDS = ("sync", "statement")
RUN_STATES = ("tan_required", "completed", "failed", "cancelled", "expired")


class FintsBank(Base):
    __tablename__ = "fints_banks"
    __table_args__ = (
        CheckConstraint("bank_code ~ '^[0-9]{8}$'", name="bank_code"),
        CheckConstraint("url ~ '^https://'", name="url_https"),
        Index("uq_fints_banks_name", text("lower(name)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    bank_code: Mapped[str] = mapped_column(String(8), nullable=False)
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    #: Tag, an dem der Abnahmetest AT-05 mit dieser Bank bestanden wurde; bis dahin Hinweis am Bankzugang
    accepted_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class BankConnection(Base):
    __tablename__ = "bank_connections"
    __table_args__ = (
        CheckConstraint(check_in("adapter", BANK_ADAPTERS), name="adapter"),
        CheckConstraint(check_in("status", CONNECTION_STATUSES), name="status"),
        CheckConstraint("failed_pin_count >= 0", name="failed_pin_count"),
        CheckConstraint("(adapter = 'fints') = (fints_bank_id IS NOT NULL)", name="fints_bank"),
        Index("ix_bank_connections_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    adapter: Mapped[str] = mapped_column(String(20), nullable=False)
    bank_code: Mapped[str | None] = mapped_column(String(8))
    login_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    login_hint: Mapped[str] = mapped_column(String(20), nullable=False)
    tan_method: Mapped[str | None] = mapped_column(String(40))
    tan_methods: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    #: FinTS (0.9.1): Bank, gewähltes TAN-Medium (FT-5) und Zustand des Bankdialogs (Systemkennung, Bank- und
    #: Benutzerparameter) verschlüsselt, ohne PIN und TAN
    fints_bank_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fints_banks.id", ondelete="RESTRICT"))
    tan_medium: Mapped[str | None] = mapped_column(String(100))
    tan_media: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    client_state: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    failed_pin_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class BankConnectionAccount(Base):
    __tablename__ = "bank_connection_accounts"
    __table_args__ = (UniqueConstraint("connection_id", "iban", name="uq_bank_connection_accounts_iban"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank_connections.id", ondelete="CASCADE"), nullable=False
    )
    iban: Mapped[str] = mapped_column(String(34), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    finance_account_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("finance_accounts.id", ondelete="SET NULL"))


class BankSyncRun(Base):
    __tablename__ = "bank_sync_runs"
    __table_args__ = (
        CheckConstraint(check_in("kind", RUN_KINDS), name="kind"),
        CheckConstraint(check_in("state", RUN_STATES), name="state"),
        CheckConstraint(
            "(state = 'tan_required' AND resume_state IS NOT NULL AND expires_at IS NOT NULL) "
            "OR (state <> 'tan_required' AND resume_state IS NULL)",
            name="resume_only_while_open",
        ),
        CheckConstraint("state = 'tan_required' OR tan_image IS NULL", name="image_only_while_open"),
        CheckConstraint(
            "kind = 'sync' OR (finance_account_id IS NOT NULL AND date_from IS NOT NULL AND date_to IS NOT NULL "
            "AND date_from <= date_to)",
            name="statement_period",
        ),
        Index("ix_bank_sync_runs_connection", "connection_id", "created_at"),
        # Je Bankzugang höchstens ein offener Vorgang (keine parallelen Dialoge mit der Bank)
        Index(
            "uq_bank_sync_runs_open",
            "connection_id",
            unique=True,
            postgresql_where=text("state = 'tan_required'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank_connections.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    finance_account_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("finance_accounts.id", ondelete="SET NULL"))
    iban: Mapped[str | None] = mapped_column(String(34))
    date_from: Mapped[date | None] = mapped_column(Date)
    date_to: Mapped[date | None] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    simulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tan_challenge: Mapped[str | None] = mapped_column(String(500))
    #: Grafik der Freigabe (z. B. photoTAN), nur solange der Vorgang offen ist
    tan_image: Mapped[bytes | None] = mapped_column(LargeBinary)
    tan_image_type: Mapped[str | None] = mapped_column(String(30))
    #: Rückmeldungen der Bank als Code und Text, ohne Nachrichteninhalte (FT-7)
    bank_messages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    decoupled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resume_state: Mapped[bytes | None] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    statement_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("statement_imports.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
