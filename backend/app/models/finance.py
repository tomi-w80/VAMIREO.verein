"""Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md §2).

- ``FinanceAccount``: Bankkonto oder Kasse des Vereins mit Anfangssaldo (V-F-01, ohne Bankzugänge).
- ``AccountTransaction``: Umsatz bzw. Kassenbuchung, unveränderlich (Datenbank-Trigger); Korrektur nur durch eine
  Gegenbuchung mit Verweis (``reverses_id``). Manuelle Buchungen nur auf Kassen (K-1).
- ``PaymentAllocation``: Zuordnung eines Zahlungseingangs zu einer festgeschriebenen Rechnung (viele-zu-viele);
  wird gelöst statt gelöscht.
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
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

ACCOUNT_KINDS = ("bank", "cash")
TRANSACTION_SOURCES = ("manual",)  # ab 0.4.1: import, ab 0.4.4: bank
SETTLEMENT_KINDS = ("external_payment", "waiver", "write_off")


class FinanceAccount(Base):
    __tablename__ = "finance_accounts"
    __table_args__ = (
        CheckConstraint(check_in("kind", ACCOUNT_KINDS), name="kind"),
        CheckConstraint("currency = 'EUR'", name="currency"),
        CheckConstraint("(kind = 'bank') = (iban IS NOT NULL)", name="iban_for_bank"),
        Index("uq_finance_accounts_iban", "iban", unique=True, postgresql_where=text("iban IS NOT NULL")),
        Index("uq_finance_accounts_name", text("lower(name)"), unique=True),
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
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note: Mapped[str | None] = mapped_column(String(500))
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
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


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
