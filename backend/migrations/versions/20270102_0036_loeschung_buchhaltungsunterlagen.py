"""Löschliste für Buchhaltungsunterlagen (0.9.3, OE-15, LB-1 bis LB-4)

Nach Ablauf der Aufbewahrungsfrist (8 Jahre, Zuwendungen und Zuwendungsbestätigungen 10 Jahre, jeweils ab Ende des
Kalenderjahres) löscht die Freigabe eines Vorgangs der Löschliste Dateien und Personenbezug. Beträge, Daten, Nummern
und Klassifikation bleiben.

- ``purged_at`` kennzeichnet bereinigte Rechnungen, Umsätze, Belege, Kontoauszug-Importe, Lastschriftstapel,
  Mahnschreiben, Zuwendungen und Zuwendungsbestätigungen.
- Die Verknüpfung zum Kontakt wird entfernt (LB-2): ``contact_id`` wird dafür leer zulässig, aber nur bei bereinigten
  Einträgen (CHECK).
- Die Schutz-Trigger der unveränderlichen Tabellen lassen Änderungen nur zu, wenn die Sitzung in derselben
  Transaktion ``verein.retention_purge`` auf ``on`` gesetzt hat (``SET LOCAL``); das tut allein die Ausführung eines
  freigegebenen Löschvorgangs (``app/services/records_retention.py``). Die Bedingung wird vorn in die vorhandenen
  Funktionen eingefügt, deren übriger Text unverändert bleibt.
- ``deletion_requests`` erhält die Art ``records`` mit dem Kalenderjahr ``records_year``.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

PURGE_FLAG = "verein.retention_purge"
BYPASS = (
    f"IF current_setting('{PURGE_FLAG}', true) = 'on' THEN "
    "IF TG_OP = 'DELETE' THEN RETURN OLD; END IF; RETURN NEW; END IF; /* 0036 Löschkonzept */"
)
PROTECT_FUNCTIONS = (
    "invoices_protect_finalized",
    "rendered_documents_immutable",
    "einvoice_documents_immutable",
    "invoice_deliveries_protect",
    "account_transactions_immutable",
    "direct_debit_file_immutable",
    "bookings_protect",
    "booking_splits_protect",
    "dunning_letters_protect_released",
    "donation_receipts_protect_released",
    "payment_allocations_protect",
    "receivable_settlements_protect",
)
PURGED_TABLES = (
    "invoices",
    "account_transactions",
    "documents",
    "statement_imports",
    "direct_debit_batches",
    "dunning_letters",
    "donations",
    "donation_receipts",
)
#: (Tabelle, Spalten) mit Verknüpfung zum Kontakt, die bei bereinigten Einträgen leer sein darf
CONTACT_LINKS = (
    ("invoices", ("contact_id", "recipient_contact_id")),
    ("dunning_letters", ("contact_id",)),
    ("donations", ("contact_id",)),
    ("donation_receipts", ("contact_id",)),
)
#: (Tabelle, Name, alte Bedingung, neue Bedingung)
CHECKS = (
    (
        "statement_imports",
        "source_kept",
        "status = 'discarded' OR source_data IS NOT NULL",
        "status = 'discarded' OR source_data IS NOT NULL OR purged_at IS NOT NULL",
    ),
    (
        "direct_debit_batches",
        "file_after_export",
        "status IN ('prepared', 'approved', 'cancelled') OR file_encrypted IS NOT NULL",
        "status IN ('prepared', 'approved', 'cancelled') OR file_encrypted IS NOT NULL OR purged_at IS NOT NULL",
    ),
    (
        "dunning_letters",
        "released_complete",
        "status <> 'released' OR (number IS NOT NULL AND letter_date IS NOT NULL AND deadline IS NOT NULL "
        "AND released_at IS NOT NULL AND pdf IS NOT NULL)",
        "status <> 'released' OR (number IS NOT NULL AND letter_date IS NOT NULL AND deadline IS NOT NULL "
        "AND released_at IS NOT NULL AND (pdf IS NOT NULL OR purged_at IS NOT NULL))",
    ),
    (
        "donation_receipts",
        "released_complete",
        "status NOT IN ('released', 'cancelled') OR (number IS NOT NULL AND receipt_date IS NOT NULL "
        "AND released_at IS NOT NULL AND pdf IS NOT NULL AND pdf_sha256 IS NOT NULL)",
        "status NOT IN ('released', 'cancelled') OR (number IS NOT NULL AND receipt_date IS NOT NULL "
        "AND released_at IS NOT NULL AND ((pdf IS NOT NULL AND pdf_sha256 IS NOT NULL) OR purged_at IS NOT NULL))",
    ),
)
OLD_KINDS = ("contact", "bank_account", "application", "change_request", "circular")
NEW_KINDS = OLD_KINDS + ("records",)


def _in(values: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _patch_functions(add: bool) -> None:
    """Umgehung vorn in die Schutzfunktionen einfügen bzw. wieder entfernen (übriger Text bleibt)."""
    for fn in PROTECT_FUNCTIONS:
        if add:
            expr = f"regexp_replace(pg_get_functiondef('{fn}'::regproc), '\\mBEGIN\\M', 'BEGIN ' || bypass, 'i')"
            guard = "position(bypass IN pg_get_functiondef('" + fn + "'::regproc)) = 0"
        else:
            expr = f"replace(pg_get_functiondef('{fn}'::regproc), 'BEGIN ' || bypass, 'BEGIN')"
            guard = "position(bypass IN pg_get_functiondef('" + fn + "'::regproc)) > 0"
        op.execute(
            sa.text(
                f"DO $$ DECLARE bypass text := {_quote(BYPASS)}; BEGIN IF {guard} THEN EXECUTE {expr}; END IF; END $$"
            )
        )


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    for table in PURGED_TABLES:
        op.add_column(table, sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True))
    for table, columns in CONTACT_LINKS:
        for col in columns:
            op.alter_column(table, col, existing_type=sa.UUID(), nullable=True)
        cond = " AND ".join(f"{c} IS NOT NULL" for c in columns)
        op.create_check_constraint("contact_or_purged", table, f"({cond}) OR purged_at IS NOT NULL")
    for table, name, _old, new in CHECKS:
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
        op.create_check_constraint(name, table, new)

    op.add_column("deletion_requests", sa.Column("records_year", sa.Integer(), nullable=True))
    op.drop_constraint(op.f("ck_deletion_requests_kind"), "deletion_requests", type_="check")
    op.create_check_constraint("kind", "deletion_requests", _in(NEW_KINDS))
    op.drop_constraint(op.f("ck_deletion_requests_contact_kind"), "deletion_requests", type_="check")
    op.create_check_constraint(
        "contact_kind", "deletion_requests", "(kind IN ('application', 'circular', 'records')) = (contact_id IS NULL)"
    )
    op.create_check_constraint("records_kind", "deletion_requests", "(kind = 'records') = (records_year IS NOT NULL)")
    op.create_index(
        "uq_deletion_requests_open_records",
        "deletion_requests",
        ["records_year"],
        unique=True,
        postgresql_where=sa.text("status = 'proposed' AND kind = 'records'"),
    )
    _patch_functions(add=True)


def downgrade() -> None:
    _patch_functions(add=False)
    op.drop_index("uq_deletion_requests_open_records", table_name="deletion_requests")
    op.drop_constraint(op.f("ck_deletion_requests_records_kind"), "deletion_requests", type_="check")
    op.execute("DELETE FROM deletion_requests WHERE kind = 'records'")
    op.drop_constraint(op.f("ck_deletion_requests_contact_kind"), "deletion_requests", type_="check")
    op.create_check_constraint(
        "contact_kind", "deletion_requests", "(kind IN ('application', 'circular')) = (contact_id IS NULL)"
    )
    op.drop_constraint(op.f("ck_deletion_requests_kind"), "deletion_requests", type_="check")
    op.create_check_constraint("kind", "deletion_requests", _in(OLD_KINDS))
    op.drop_column("deletion_requests", "records_year")
    # Bereinigte Einträge lassen sich nicht zurückholen; ohne Kontakt ist kein Zurückgehen möglich
    for table, name, old, _new in CHECKS:
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
        op.create_check_constraint(name, table, old)
    for table, columns in CONTACT_LINKS:
        op.drop_constraint(op.f(f"ck_{table}_contact_or_purged"), table, type_="check")
        for col in columns:
            op.alter_column(table, col, existing_type=sa.UUID(), nullable=False)
    for table in PURGED_TABLES:
        op.drop_column(table, "purged_at")
