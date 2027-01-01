"""Phase 0.9.1: FinTS-Abruf nur lesend (V-F-02, ADR 0001, FT-1 bis FT-8 vom 01.01.2027).

Neue Tabelle ``fints_banks`` (Bank, BLZ, FinTS-Adresse, Abnahme AT-05), dazu am Bankzugang Bank, TAN-Medium und
verschlüsselter Zustand des Bankdialogs, am Abruf Freigabegrafik und Rückmeldecodes der Bank, am Vereinskonto der
Saldo laut Bank mit Abrufzeitpunkt. Bestehende Daten bleiben unverändert; bestehende Bankzugänge (Simulation) erhalten
keine Bank.

Revision ID: 0034
Revises: 0033
Create Date: 2027-01-01 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fints_banks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("bank_code", sa.String(length=8), nullable=False),
        sa.Column("url", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("accepted_on", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("bank_code ~ '^[0-9]{8}$'", name=op.f("ck_fints_banks_bank_code")),
        sa.CheckConstraint("url ~ '^https://'", name=op.f("ck_fints_banks_url_https")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fints_banks")),
    )
    op.create_index("uq_fints_banks_name", "fints_banks", [sa.text("lower(name)")], unique=True)

    op.add_column("bank_connections", sa.Column("fints_bank_id", sa.Uuid(), nullable=True))
    op.add_column("bank_connections", sa.Column("tan_medium", sa.String(length=100), nullable=True))
    op.add_column(
        "bank_connections",
        sa.Column(
            "tan_media", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.alter_column("bank_connections", "tan_media", server_default=None)
    op.add_column("bank_connections", sa.Column("client_state", sa.LargeBinary(), nullable=True))
    op.create_foreign_key(
        op.f("fk_bank_connections_fints_bank_id_fints_banks"),
        "bank_connections",
        "fints_banks",
        ["fints_bank_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_bank_connections_fints_bank"), "bank_connections", "(adapter = 'fints') = (fints_bank_id IS NOT NULL)"
    )

    op.add_column("bank_sync_runs", sa.Column("tan_image", sa.LargeBinary(), nullable=True))
    op.add_column("bank_sync_runs", sa.Column("tan_image_type", sa.String(length=30), nullable=True))
    op.add_column(
        "bank_sync_runs",
        sa.Column(
            "bank_messages",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.alter_column("bank_sync_runs", "bank_messages", server_default=None)
    op.create_check_constraint(
        op.f("ck_bank_sync_runs_image_only_while_open"), "bank_sync_runs", "state = 'tan_required' OR tan_image IS NULL"
    )

    op.add_column("finance_accounts", sa.Column("bank_balance", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column("finance_accounts", sa.Column("bank_balance_date", sa.Date(), nullable=True))
    op.add_column("finance_accounts", sa.Column("bank_balance_fetched_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # Migrationen sind vorwärtsgerichtet; ein Rückweg erfolgt über die Datensicherung (docs/UPDATE.md).
    raise NotImplementedError("Downgrade wird nicht unterstützt.")
