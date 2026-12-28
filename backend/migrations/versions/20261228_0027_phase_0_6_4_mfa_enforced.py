"""Phase 0.6.4: Zwei-Faktor-Anmeldung je Konto verlangen (OE-34).

Neue Spalte ``users.mfa_enforced`` (Voreinstellung aus). Bestehende Konten bleiben unverändert: Die
Zwei-Faktor-Anmeldung ist wie bisher nur für Konten mit Administrationsrechten vorgeschrieben.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("mfa_enforced", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("users", "mfa_enforced")
