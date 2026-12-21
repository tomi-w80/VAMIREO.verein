"""Alembic-Umgebung. Läuft mit dem Eigentümerkonto der Datenbank (DDL-Rechte).

Nach jeder Migration werden die Rechte der Laufzeitrolle gesetzt und der Berechtigungskatalog
synchronisiert (siehe app/services/bootstrap.py).
"""

from alembic import context
from sqlalchemy import create_engine

import app.models  # noqa: F401  – registriert alle Tabellen
from app.core.config import get_settings
from app.db.base import Base

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=get_settings().migration_database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().migration_database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        if not context.is_offline_mode():
            from app.services.bootstrap import post_migration

            post_migration(connection)
            connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
