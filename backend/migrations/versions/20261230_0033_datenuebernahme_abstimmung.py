"""Phase 0.9.0: Datenübernahme – Abstimmungsprotokolle zum Stichtag (V-I-06, AT-15, M-1 bis M-8 vom 30.12.2026).

Neue Tabelle ``reconciliations`` (Vergleichswerte aus WISO, beim Vorlegen festgehaltene Werte der Anwendung,
Bestätigung durch zwei verschiedene Personen, PDF). Bestätigte Protokolle sind per Trigger unveränderlich und nicht
löschbar; vorgelegte lassen sich nur bestätigen oder zurückweisen, ihre festgehaltenen Werte nicht ändern.
Das neue Recht ``migration.reconcile`` wird über den Rechtekatalog synchronisiert; bestehende Rollen erhalten es
nicht. Bestehende Daten bleiben unverändert.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-30 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


PROTECT = """
CREATE OR REPLACE FUNCTION reconciliations_protect() RETURNS trigger AS $$
DECLARE
    ignored text[] := ARRAY['submitted_by', 'first_confirmed_by', 'second_confirmed_by', 'rejected_by',
                            'created_by', 'updated_by', 'updated_at'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'draft' THEN
            RAISE EXCEPTION 'Vorgelegte oder bestätigte Abstimmungsprotokolle sind nicht löschbar'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        RETURN OLD;
    END IF;
    -- Löschen eines Benutzerkontos setzt nur die Verweise auf NULL; die Namen stehen in confirmed_names.
    IF OLD.status = 'confirmed' AND (to_jsonb(NEW) - ignored) IS DISTINCT FROM (to_jsonb(OLD) - ignored) THEN
        RAISE EXCEPTION 'Bestätigtes Abstimmungsprotokoll ist unveränderlich'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.status = 'submitted' AND NEW.status <> 'draft' AND (
        NEW.snapshot IS DISTINCT FROM OLD.snapshot OR NEW.entries IS DISTINCT FROM OLD.entries
        OR NEW.free_rows IS DISTINCT FROM OLD.free_rows OR NEW.cutoff_date IS DISTINCT FROM OLD.cutoff_date
        OR NEW.title IS DISTINCT FROM OLD.title) THEN
        RAISE EXCEPTION 'Vorgelegtes Abstimmungsprotokoll: Werte sind festgehalten'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER reconciliations_protect BEFORE UPDATE OR DELETE ON reconciliations
    FOR EACH ROW EXECUTE FUNCTION reconciliations_protect();
"""


def _user_fk(column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], ["users.id"], name=op.f(f"fk_reconciliations_{column}_users"), ondelete="SET NULL"
    )


def upgrade() -> None:
    op.create_table(
        "reconciliations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("cutoff_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("entries", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("free_rows", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_by", sa.UUID(), nullable=True),
        sa.Column("first_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_confirmed_by", sa.UUID(), nullable=True),
        sa.Column("second_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("second_confirmed_by", sa.UUID(), nullable=True),
        sa.Column("confirmed_names", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_by", sa.UUID(), nullable=True),
        sa.Column("reject_reason", sa.String(length=500), nullable=True),
        sa.Column("pdf", sa.LargeBinary(), nullable=True),
        sa.Column("pdf_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'confirmed')", name=op.f("ck_reconciliations_status")),
        sa.CheckConstraint(
            "status = 'draft' OR (snapshot IS NOT NULL AND submitted_at IS NOT NULL)",
            name=op.f("ck_reconciliations_submitted_complete"),
        ),
        sa.CheckConstraint(
            "status <> 'confirmed' OR (first_confirmed_at IS NOT NULL AND second_confirmed_at IS NOT NULL "
            "AND pdf IS NOT NULL AND pdf_sha256 IS NOT NULL)",
            name=op.f("ck_reconciliations_confirmed_complete"),
        ),
        sa.CheckConstraint(
            "second_confirmed_by IS NULL OR first_confirmed_by IS NULL OR second_confirmed_by <> first_confirmed_by",
            name=op.f("ck_reconciliations_two_persons"),
        ),
        _user_fk("submitted_by"),
        _user_fk("first_confirmed_by"),
        _user_fk("second_confirmed_by"),
        _user_fk("rejected_by"),
        _user_fk("created_by"),
        _user_fk("updated_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reconciliations")),
    )
    op.create_index("ix_reconciliations_created", "reconciliations", ["created_at"], unique=False)
    op.execute(PROTECT)


def downgrade() -> None:
    # Migrationen sind vorwärtsgerichtet; ein Rückweg erfolgt über die Datensicherung (docs/UPDATE.md).
    raise NotImplementedError("Downgrade wird nicht unterstützt.")
