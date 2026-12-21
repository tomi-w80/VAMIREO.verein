"""Phase 0.3.2: Abrechnung nach Geschäftsjahr mit anteiliger Berechnung (Festlegung B-4 vom 21.12.2026)

* ``contribution_types``: Abrechnungsgrundlage (individuell oder nach Geschäftsjahr), Regel für unterjährig
  beginnende Zeiträume, „beitragsfrei in den letzten N Monaten des Geschäftsjahres“ und ob der zzgl. Betrag
  anteilig berechnet wird. Bestehende Einträge bleiben individuell ohne anteilige Berechnung (Verhalten
  unverändert).
* ``invoices``: angewandter Anteil (Zähler, Nenner, Einheit) für die Nachvollziehbarkeit.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 15:39:58.604408
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "contribution_types",
        sa.Column("billing_basis", sa.String(length=20), server_default="individual", nullable=False),
    )
    op.add_column(
        "contribution_types", sa.Column("proration", sa.String(length=20), server_default="none", nullable=False)
    )
    op.add_column("contribution_types", sa.Column("free_last_months", sa.SmallInteger(), nullable=True))
    op.add_column(
        "contribution_types",
        sa.Column("prorate_additional", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_contribution_types_billing_basis"),
        "contribution_types",
        "billing_basis IN ('individual', 'fiscal_year')",
    )
    op.create_check_constraint(
        op.f("ck_contribution_types_proration"),
        "contribution_types",
        "proration IN ('none', 'month_started', 'month_following', 'quarter_started', 'half_started', 'day')",
    )
    op.create_check_constraint(
        op.f("ck_contribution_types_free_last_months"), "contribution_types", "free_last_months BETWEEN 1 AND 11"
    )
    op.create_check_constraint(
        op.f("ck_contribution_types_proration_needs_fiscal_year"),
        "contribution_types",
        "billing_basis = 'fiscal_year' OR (proration = 'none' AND free_last_months IS NULL)",
    )
    op.add_column("invoices", sa.Column("share_numerator", sa.Integer(), nullable=True))
    op.add_column("invoices", sa.Column("share_denominator", sa.Integer(), nullable=True))
    op.add_column("invoices", sa.Column("share_unit", sa.String(length=10), nullable=True))
    op.create_check_constraint(
        op.f("ck_invoices_share"),
        "invoices",
        "(share_numerator IS NULL AND share_denominator IS NULL AND share_unit IS NULL) OR "
        "(share_numerator >= 0 AND share_denominator > 0 AND share_numerator < share_denominator AND "
        "share_unit IN ('month', 'day'))",
    )


def downgrade() -> None:
    # Migrationen sind vorwärtsgerichtet; ein Rückweg erfolgt über die Datensicherung (docs/UPDATE.md).
    raise NotImplementedError("Downgrade wird nicht unterstützt.")
