"""Phase 0.3.1: Rechnungsentwürfe zu Beitragszuordnungen (V-B-04, Entscheidung B-12 vom 21.12.2026)

* Tabelle ``invoices`` mit den Zuständen Entwurf, freigegeben und verworfen; Festschreibung, Nummer und Versand
  folgen mit 0.3.2.
* Partieller Unique-Index: je Zuordnung und Zeitraumbeginn höchstens eine nicht verworfene Rechnung
  (Schutz gegen Doppelabrechnung, AT-03).
* Die neuen Rechte billing.* werden keiner bestehenden Rolle zugeordnet (TA-A04). Die Standardrolle „Abrechnung“
  legt der Katalogabgleich an (app.services.bootstrap), ohne Benutzerzuweisung.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21 14:42:32.126448
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("member_contribution_id", sa.UUID(), nullable=False),
        sa.Column("contact_id", sa.UUID(), nullable=False),
        sa.Column("recipient_contact_id", sa.UUID(), nullable=False),
        sa.Column("contribution_type_id", sa.UUID(), nullable=False),
        sa.Column("interval", sa.String(length=20), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("base_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("additional_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("payment_term_id", sa.UUID(), nullable=True),
        sa.Column("text_template_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discarded_by", sa.UUID(), nullable=True),
        sa.Column("discard_reason", sa.String(length=500), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("origin IN ('automatic', 'manual')", name=op.f("ck_invoices_origin")),
        sa.CheckConstraint(
            "status <> 'approved' OR approved_at IS NOT NULL", name=op.f("ck_invoices_approved_has_time")
        ),
        sa.CheckConstraint(
            "status <> 'discarded' OR (discarded_at IS NOT NULL AND discard_reason IS NOT NULL)",
            name=op.f("ck_invoices_discarded_has_reason"),
        ),
        sa.CheckConstraint("status IN ('draft', 'approved', 'discarded')", name=op.f("ck_invoices_status")),
        sa.CheckConstraint(
            "base_amount >= 0 AND additional_amount >= 0", name=op.f("ck_invoices_amounts_not_negative")
        ),
        sa.CheckConstraint("period_end >= period_start", name=op.f("ck_invoices_period_range")),
        sa.CheckConstraint("total = base_amount + additional_amount", name=op.f("ck_invoices_total_sum")),
        sa.ForeignKeyConstraint(
            ["approved_by"], ["users.id"], name=op.f("fk_invoices_approved_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], name=op.f("fk_invoices_contact_id_contacts"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["contribution_type_id"],
            ["contribution_types.id"],
            name=op.f("fk_invoices_contribution_type_id_contribution_types"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_invoices_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["discarded_by"], ["users.id"], name=op.f("fk_invoices_discarded_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["member_contribution_id"],
            ["member_contributions.id"],
            name=op.f("fk_invoices_member_contribution_id_member_contributions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_term_id"],
            ["payment_terms.id"],
            name=op.f("fk_invoices_payment_term_id_payment_terms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_contact_id"],
            ["contacts.id"],
            name=op.f("fk_invoices_recipient_contact_id_contacts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["text_template_id"],
            ["text_templates.id"],
            name=op.f("fk_invoices_text_template_id_text_templates"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_invoices_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoices")),
    )
    op.create_index("ix_invoices_contact", "invoices", ["contact_id"], unique=False)
    op.create_index("ix_invoices_recipient", "invoices", ["recipient_contact_id"], unique=False)
    op.create_index("ix_invoices_status", "invoices", ["status", "invoice_date"], unique=False)
    op.create_index(
        "uq_invoices_assignment_period",
        "invoices",
        ["member_contribution_id", "period_start"],
        unique=True,
        postgresql_where=sa.text("status <> 'discarded'"),
    )


def downgrade() -> None:
    # Migrationen sind vorwärtsgerichtet; ein Rückweg erfolgt über die Datensicherung (docs/UPDATE.md).
    raise NotImplementedError("Downgrade wird nicht unterstützt.")
