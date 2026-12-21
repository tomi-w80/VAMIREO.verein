"""Schritte nach jeder Migration: Rechte der Laufzeitrolle, Katalog-, Standardrollen- und Standarddaten."""

import logging

from sqlalchemy import Connection, inspect, text

from app.authz.permissions import CATALOG, DEFAULT_ROLES
from app.core.config import get_settings
from app.core.ids import uuid7
from app.services.defaults import ensure_defaults

log = logging.getLogger("app.bootstrap")


def grant_runtime_privileges(conn: Connection, role: str) -> None:
    exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).scalar()
    if not exists:
        log.warning("Laufzeitrolle %s existiert nicht – Rechtevergabe übersprungen.", role)
        return
    q = conn.dialect.identifier_preparer.quote(role)
    conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {q}"))
    conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {q}"))
    conn.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {q}"))
    # Audit-Log: nur Einfügen und Lesen (SI-02); Alembic-Versionstabelle nur lesen.
    conn.execute(text(f"REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM {q}"))
    # Löschnachweis (DS-01): ebenfalls nur Einfügen und Lesen
    if inspect(conn).has_table("deletion_log"):
        conn.execute(text(f"REVOKE UPDATE, DELETE, TRUNCATE ON deletion_log FROM {q}"))
    conn.execute(text(f"REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON alembic_version FROM {q}"))


def sync_catalog(conn: Connection) -> None:
    keys = [p.key for p in CATALOG]
    for p in CATALOG:
        conn.execute(
            text(
                "INSERT INTO permissions (key, category, description, kind) VALUES (:k, :c, :d, :t) "
                "ON CONFLICT (key) DO UPDATE SET category = :c, description = :d, kind = :t"
            ),
            {"k": p.key, "c": p.category, "d": p.description, "t": p.kind},
        )
    conn.execute(text("DELETE FROM permissions WHERE NOT (key = ANY(:keys))"), {"keys": keys})
    for r in DEFAULT_ROLES:
        role_id = conn.execute(text("SELECT id FROM roles WHERE key = :k"), {"k": r.key}).scalar()
        if role_id is not None:
            continue
        role_id = uuid7()
        conn.execute(
            text("INSERT INTO roles (id, key, name, description, is_system, version) VALUES (:i, :k, :n, :d, true, 1)"),
            {"i": role_id, "k": r.key, "n": r.name, "d": r.description},
        )
        for perm in sorted(r.permissions):
            conn.execute(
                text("INSERT INTO role_permissions (role_id, permission_key) VALUES (:r, :p)"),
                {"r": role_id, "p": perm},
            )
    if inspect(conn).has_table("email_templates"):
        ensure_defaults(conn)


def post_migration(conn: Connection) -> None:
    if not inspect(conn).has_table("permissions"):
        return  # z. B. bei "alembic revision --autogenerate" auf leerer Datenbank
    sync_catalog(conn)
    role = get_settings().db_app_user
    if role:
        grant_runtime_privileges(conn, role)
