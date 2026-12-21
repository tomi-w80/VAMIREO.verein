"""Phase 0.3.2: Vier-Augen-Prinzip bei der Freigabe (Festlegung B-11 vom 21.12.2026)

* ``invoices.recalculated_by``: wer einen Entwurf zuletzt neu berechnet hat. Wer erzeugt, neu berechnet oder die
  Zuordnung zuletzt geändert hat, darf bei eingeschaltetem Vier-Augen-Prinzip nicht freigeben.
* Die Einstellung selbst liegt in ``settings`` (Schlüssel ``billing``) und ist zunächst aus. Das neue Recht
  ``billing.settings`` wird keiner bestehenden Rolle zugeordnet (TA-A04).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-21 17:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("recalculated_by", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_invoices_recalculated_by_users"),
        "invoices",
        "users",
        ["recalculated_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # Migrationen sind vorwärtsgerichtet; ein Rückweg erfolgt über die Datensicherung (docs/UPDATE.md).
    raise NotImplementedError("Downgrade wird nicht unterstützt.")
