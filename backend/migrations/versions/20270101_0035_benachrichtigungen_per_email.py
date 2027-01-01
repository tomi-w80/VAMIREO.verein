"""Phase 0.9.2: Benachrichtigungen je Art auch per E-Mail (TA-M08, NB-1, NB-2 vom 01.01.2027).

Neue Spalte ``users.notification_email`` mit den Arten, die zusätzlich per E-Mail gehen. Voreinstellung für alle
vorhandenen und neuen Konten: keine (leere Liste). Bestehende Daten bleiben unverändert.

Revision ID: 0035
Revises: 0034
Create Date: 2027-01-01 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "notification_email",
            postgresql.ARRAY(sa.String(length=40)),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "notification_email")
