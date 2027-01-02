"""Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md §2).

- ``FinanceAccount``: Bankkonto oder Kasse des Vereins mit Anfangssaldo (V-F-01, ohne Bankzugänge).
- ``AccountTransaction``: Umsatz bzw. Kassenbuchung, unveränderlich (Datenbank-Trigger); Korrektur nur durch eine
  Gegenbuchung mit Verweis (``reverses_id``). Manuelle Buchungen nur auf Kassen (K-1).
- ``PaymentAllocation``: Zuordnung eines Zahlungseingangs zu einer festgeschriebenen Rechnung (viele-zu-viele);
  wird gelöst statt gelöscht.
- ``StatementImport`` / ``StatementImportRow`` (0.4.1): Dateiimport eines Kontoauszugs mit Original, Prüfsumme und
  Vorschau je Umsatz; übernommene Zeilen verweisen auf ihren Umsatz (V-F-05).
- ``ReceivableSettlement``: Ausgleich ohne Umsatz (Zahlung ohne erfassten Umsatz, Erlass, Ausbuchung) mit
  Begründung; wird zurückgenommen statt gelöscht.

Der Zahlungsstatus einer Rechnung wird aus Zuordnungen und Ausgleichen berechnet, nicht gespeichert.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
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
from app.models._types import check_in, created_at, updated_at, uuid_pk

ACCOUNT_KINDS = ("bank", "cash")
TRANSACTION_SOURCES = ("manual", "import")  # ab 0.4.4: bank
STATEMENT_FORMATS = ("camt.052", "camt.053", "camt.054", "mt940", "csv")
IMPORT_STATUSES = ("analyzed", "applied", "discarded")
IMPORT_ROW_ACTIONS = ("new", "duplicate", "possible_duplicate", "pending", "outside", "error")
SETTLEMENT_KINDS = ("external_payment", "waiver", "write_off")


class FinanceAccount(Base):
    __tablename__ = "finance_accounts"
    __table_args__ = (
        CheckConstraint(check_in("kind", ACCOUNT_KINDS), name="kind"),
        CheckConstraint("currency = 'EUR'", name="currency"),
        CheckConstraint("(kind = 'bank') = (iban IS NOT NULL)", name="iban_for_bank"),
        Index("uq_finance_accounts_iban", "iban", unique=True, postgresql_where=text("iban IS NOT NULL")),
        Index("uq_finance_accounts_name", text("lower(name)"), unique=True),
        Index("uq_finance_accounts_short_code", "short_code", unique=True),
        CheckConstraint("short_code ~ '^[A-Z0-9]{1,12}$'", name="short_code"),
        CheckConstraint("tax_account IS NULL OR tax_account ~ '^[0-9]{1,8}$'", name="tax_account"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    #: IBAN des Vereinskontos (keine Personendaten), normalisiert ohne Leerzeichen
    iban: Mapped[str | None] = mapped_column(String(34))
    bic: Mapped[str | None] = mapped_column(String(11))
    bank_name: Mapped[str | None] = mapped_column(String(120))
    holder: Mapped[str | None] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    opening_date: Mapped[date] = mapped_column(Date, nullable=False)
    #: Kürzel für die Belegnummer (P-5), z. B. GIRO oder KASSE; nach dem ersten Beleg nicht mehr änderbar
    short_code: Mapped[str] = mapped_column(String(12), nullable=False)
    #: Kontonummer (Gegenkonto) für den Export an die Steuerberatung (0.7.6, BU-6)
    tax_account: Mapped[str | None] = mapped_column(String(8))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note: Mapped[str | None] = mapped_column(String(500))
    #: zuletzt verwendete CSV-Spaltenzuordnung (Profil je Konto, 0.4.1)
    csv_profile: Mapped[dict | None] = mapped_column(JSONB)
    #: Saldo laut Bank aus dem letzten Abruf (0.9.1, FT-4): Betrag, Tag des Saldos, Zeitpunkt des Abrufs
    bank_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    bank_balance_date: Mapped[date | None] = mapped_column(Date)
    bank_balance_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class AccountTransaction(Base):
    __tablename__ = "account_transactions"
    __table_args__ = (
        CheckConstraint(check_in("source", TRANSACTION_SOURCES), name="source"),
        CheckConstraint("amount <> 0", name="amount_not_zero"),
        CheckConstraint("reverses_id IS NULL OR reversal_reason IS NOT NULL", name="reversal_reason"),
        # Eine Buchung wird höchstens einmal storniert
        Index(
            "uq_account_transactions_reverses",
            "reverses_id",
            unique=True,
            postgresql_where=text("reverses_id IS NOT NULL"),
        ),
        Index("ix_account_transactions_account", "account_id", "booking_date"),
        # Starke Bankreferenz je Konto genau einmal (Dubletten beim Import, V-F-05)
        Index(
            "uq_account_transactions_bank_reference",
            "account_id",
            "bank_reference",
            unique=True,
            postgresql_where=text("bank_reference IS NOT NULL"),
        ),
        Index("ix_account_transactions_fingerprint", "account_id", "fingerprint"),
        CheckConstraint("(source = 'import') = (import_id IS NOT NULL)", name="import_source"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("finance_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    booking_date: Mapped[date] = mapped_column(Date, nullable=False)
    value_date: Mapped[date | None] = mapped_column(Date)
    #: Vorzeichen: + Eingang, − Ausgang (V-K-01)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    counterparty_name: Mapped[str | None] = mapped_column(String(140))
    purpose: Mapped[str | None] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="manual")
    #: Gegenbuchung zu dieser Buchung (Storno, K-2)
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("account_transactions.id", ondelete="RESTRICT"))
    reversal_reason: Mapped[str | None] = mapped_column(String(500))
    # Angaben aus dem Kontoauszug (0.4.1)
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("statement_imports.id", ondelete="RESTRICT"))
    booking_text: Mapped[str | None] = mapped_column(String(140))
    counterparty_iban: Mapped[str | None] = mapped_column(String(34))
    counterparty_bic: Mapped[str | None] = mapped_column(String(11))
    bank_reference: Mapped[str | None] = mapped_column(String(140))
    end_to_end_id: Mapped[str | None] = mapped_column(String(140))
    mandate_reference: Mapped[str | None] = mapped_column(String(140))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class StatementImport(Base):
    """Dateiimport eines Kontoauszugs (V-F-05). Das Original bleibt nach der Übernahme erhalten (Beleg)."""

    __tablename__ = "statement_imports"
    __table_args__ = (
        CheckConstraint(check_in("format", STATEMENT_FORMATS), name="format"),
        CheckConstraint(check_in("status", IMPORT_STATUSES), name="status"),
        CheckConstraint("status = 'discarded' OR source_data IS NOT NULL OR purged_at IS NOT NULL", name="source_kept"),
        Index("ix_statement_imports_account", "account_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("finance_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    source_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="analyzed")
    #: CSV: Trennzeichen, Kopfzeile, Spaltenzuordnung, Datums- und Zahlenformat
    csv_mapping: Mapped[dict | None] = mapped_column(JSONB)
    #: Auszüge mit Salden und Saldenprüfung, Hinweise, Zähler
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = created_at()
    #: Bereinigt nach dem Löschkonzept (0.9.3): Dateien und Personenbezug gelöscht, Beträge bleiben
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class StatementImportRow(Base):
    """Ein Umsatz der Vorschau mit Ergebnis der Prüfung (neu, Dublette, Vormerkung, …)."""

    __tablename__ = "statement_import_rows"
    __table_args__ = (
        CheckConstraint(check_in("action", IMPORT_ROW_ACTIONS), name="action"),
        Index("ix_statement_import_rows_import", "import_id", "position"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("statement_imports.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    messages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    #: vermutliche Dublette trotzdem übernehmen (Entscheidung in der Vorschau)
    include: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("account_transactions.id", ondelete="RESTRICT"))


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "(released_at IS NULL AND released_by IS NULL AND release_reason IS NULL) OR "
            "(released_at IS NOT NULL AND release_reason IS NOT NULL)",
            name="release_complete",
        ),
        Index("ix_payment_allocations_invoice", "invoice_id"),
        Index("ix_payment_allocations_transaction", "transaction_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    release_reason: Mapped[str | None] = mapped_column(String(500))


class ReceivableSettlement(Base):
    __tablename__ = "receivable_settlements"
    __table_args__ = (
        CheckConstraint(check_in("kind", SETTLEMENT_KINDS), name="kind"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "(revoked_at IS NULL AND revoke_reason IS NULL) OR (revoked_at IS NOT NULL AND revoke_reason IS NOT NULL)",
            name="revoke_complete",
        ),
        Index("ix_receivable_settlements_invoice", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    settled_on: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoke_reason: Mapped[str | None] = mapped_column(String(500))


class AccountTransfer(Base):
    """Umbuchung zwischen zwei Vereinskonten (0.4.3, V-F-07): verknüpft Ausgang und Eingang mit gleichem Betrag.

    Verknüpfte Umsätze zählen nicht als Einnahme oder Ausgabe und lassen sich keiner Rechnung zuordnen. Eine
    Verknüpfung wird gelöst statt gelöscht.
    """

    __tablename__ = "account_transfers"
    __table_args__ = (
        CheckConstraint("out_transaction_id <> in_transaction_id", name="distinct_transactions"),
        CheckConstraint(
            "(released_at IS NULL AND released_by IS NULL AND release_reason IS NULL) OR "
            "(released_at IS NOT NULL AND release_reason IS NOT NULL)",
            name="release_complete",
        ),
        Index(
            "uq_account_transfers_out",
            "out_transaction_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        Index(
            "uq_account_transfers_in",
            "in_transaction_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    out_transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    in_transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account_transactions.id", ondelete="RESTRICT"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    release_reason: Mapped[str | None] = mapped_column(String(500))
