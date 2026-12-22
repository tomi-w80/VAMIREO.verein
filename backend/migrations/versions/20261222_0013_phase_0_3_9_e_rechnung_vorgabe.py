"""Phase 0.3.9: „Vorgabe des Vereins“ als Wert für das E-Rechnungsformat am Kontakt (OE-22).

Nur ergänzend: Der Check lässt zusätzlich ``default`` zu. Bestehende Kontakte bleiben unverändert (leer = keine
E-Rechnung); das Standardformat selbst steht in den Abrechnungseinstellungen (``settings``, Schlüssel ``billing``).

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_contacts_einvoice_format"), "contacts", type_="check")
    op.create_check_constraint("einvoice_format", "contacts", "einvoice_format IN ('xrechnung', 'zugferd', 'default')")


def downgrade() -> None:
    raise NotImplementedError("Keine Rückmigration (Datenverlust ausgeschlossen, V-I-03).")
