"""Gemeinsame Testumgebung.

Die Tests laufen gegen eine echte PostgreSQL-Datenbank (keine Attrappe), die pro Testlauf neu
angelegt und mit den Alembic-Migrationen aufgebaut wird. Zwischen den Tests werden alle Tabellen
geleert und der Berechtigungskatalog neu synchronisiert.

Umgebungsvariablen:
  VEREIN_TEST_DB_ADMIN_URL  Superuser-Verbindung zur Test-PostgreSQL
                                (Standard: postgresql+psycopg://postgres:postgres@127.0.0.1:15432/postgres)

Alle Personen-, Mitglieder- und Bankdaten in den Tests sind frei erfunden (V-X-04).
"""

import base64
import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass

import pyotp
import pytest
from sqlalchemy import create_engine, make_url, text

ADMIN_URL = os.environ.get(
    "VEREIN_TEST_DB_ADMIN_URL", "postgresql+psycopg://postgres:postgres@127.0.0.1:15432/postgres"
)
TEST_DB = f"verein_test_{os.getpid()}"
APP_ROLE, APP_PASSWORD = "verein_app", "app"

_admin = make_url(ADMIN_URL)
OWNER_URL = _admin.set(database=TEST_DB).render_as_string(hide_password=False)
APP_URL = _admin.set(database=TEST_DB, username=APP_ROLE, password=APP_PASSWORD).render_as_string(hide_password=False)

os.environ.update(
    {
        "VEREIN_ENVIRONMENT": "test",
        "VEREIN_DATABASE_URL": APP_URL,
        "VEREIN_DATABASE_MIGRATION_URL": OWNER_URL,
        "VEREIN_SESSION_COOKIE_SECURE": "true",
        "VEREIN_MASTER_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
        "VEREIN_REDIS_URL": os.environ.get("VEREIN_TEST_REDIS_URL", "redis://127.0.0.1:1/0"),
        "VEREIN_LDAP_REQUEST_TIMEOUT": "3",
        "VEREIN_CLAMAV_HOST": os.environ.get("VEREIN_TEST_CLAMAV_HOST", "127.0.0.1"),
        "VEREIN_CLAMAV_PORT": os.environ.get("VEREIN_TEST_CLAMAV_PORT", "13310"),
        # Prüfwerkzeug der KoSIT für E-Rechnungen (0.3.8), lokal bzw. in der CI als Daemon gestartet
        "VEREIN_EINVOICE_VALIDATOR_URL": os.environ.get(
            "VEREIN_TEST_EINVOICE_VALIDATOR_URL", "http://127.0.0.1:18080/"
        ),
    }
)

KEEP_TABLES = {"alembic_version", "permissions"}
PASSWORD = "Sicheres-Test-Passwort-1"  # fiktives Testpasswort


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
        if not c.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}).scalar():
            c.execute(text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}'"))
        c.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
    command.upgrade(cfg, "head")
    yield
    from app.db.session import get_engine

    get_engine().dispose()
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def owner_engine(database: None):  # noqa: ANN201
    eng = create_engine(OWNER_URL)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_db(owner_engine) -> Iterator[None]:  # noqa: ANN001
    yield
    from app.services.bootstrap import sync_catalog

    with owner_engine.begin() as c:
        tables = [
            r[0]
            for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
            if r[0] not in KEEP_TABLES
        ]
        c.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
        sync_catalog(c)


@pytest.fixture
def db():  # noqa: ANN201
    from app.db.session import get_sessionmaker

    s = get_sessionmaker()()
    yield s
    s.rollback()
    s.close()


# --------------------------------------------------------------------------- Hilfsfunktionen


def make_user(
    db,  # noqa: ANN001
    username: str,
    *,
    roles: list[str | tuple] | None = None,
    mfa: bool = False,
    account_type: str = "local",
    active: bool = True,
    first_name: str = "Test",
    last_name: str | None = None,
):  # noqa: ANN201
    """Legt einen fiktiven Benutzer an. roles: Rollenschlüssel (Rollen gelten vereinsweit)."""
    from sqlalchemy import select

    from app.authn import mfa as mfa_mod
    from app.authn.passwords import hash_password
    from app.core.time import utcnow
    from app.models import Role, User, UserRoleAssignment

    user = User(
        account_type=account_type,
        username=username,
        first_name=first_name,
        last_name=last_name or username.split(".")[-1].capitalize(),
        email=f"{username}@example.invalid",
        is_active=active,
        password_hash=hash_password(PASSWORD) if account_type == "local" else None,
        must_change_password=False,
        password_changed_at=utcnow(),
        directory_id=f"guid-{username}" if account_type == "ldap" else None,
    )
    if mfa:
        secret = pyotp.random_base32()
        user.mfa_enabled = True
        user.mfa_secret_enc = mfa_mod.encrypt(secret)
        user.totp_secret_for_tests = secret  # nur im Speicher
    db.add(user)
    db.flush()
    for entry in roles or []:
        role_key = entry[0] if isinstance(entry, tuple) else entry
        role = db.execute(select(Role).where(Role.key == role_key)).scalar_one()
        db.add(UserRoleAssignment(user_id=user.id, role_id=role.id, scope_type="global", reason="Test"))
    db.commit()
    return user


@dataclass
class Session_:
    client: object
    csrf: str
    me: dict


def totp_now(secret: str, offset: int = 0) -> str:
    import time

    t = pyotp.TOTP(secret)
    return t.at(int(time.time()) + offset * t.interval)


def login(client, username: str, password: str = PASSWORD, account_type: str = "local", totp_secret=None):  # noqa: ANN001, ANN201
    r = client.post(
        "/api/internal/v1/auth/login",
        json={"account_type": account_type, "username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    me = r.json()
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    if me["session_stage"] == "mfa_required" and totp_secret:
        r = client.post("/api/internal/v1/auth/mfa/verify", json={"code": totp_now(totp_secret)})
        assert r.status_code == 200, r.text
        me = r.json()
    return Session_(client, me["csrf_token"], me)


@pytest.fixture
def client_factory():  # noqa: ANN201
    from fastapi.testclient import TestClient

    from app.main import app

    clients = []

    def factory() -> TestClient:
        c = TestClient(app, base_url="https://testserver")
        clients.append(c)
        return c

    yield factory
    for c in clients:
        c.close()


@pytest.fixture
def client(client_factory):  # noqa: ANN001, ANN201
    return client_factory()


@pytest.fixture
def admin(db, client_factory):  # noqa: ANN001, ANN201
    """Angemeldeter Administrator (lokal, mit Zwei-Faktor-Anmeldung)."""
    user = make_user(db, "admin.test", roles=["administrator"], mfa=True, first_name="Ada")
    s = login(client_factory(), "admin.test", totp_secret=user.totp_secret_for_tests)
    assert s.me["session_stage"] == "full"
    s.user = user
    return s


# --------------------------------------------------------------------------- Dateien und Einstellungen


@pytest.fixture(autouse=True)
def documents_dir(tmp_path, monkeypatch):  # noqa: ANN001, ANN201
    """Jede Prüfung erhält eine eigene, leere Dokumentablage."""
    from app.core.config import get_settings

    target = tmp_path / "documents"
    monkeypatch.setattr(get_settings(), "documents_dir", target)
    return target


def set_settings(db, **values):  # noqa: ANN001, ANN003, ANN201
    from app.services.settings import get_system_settings, save_system_settings

    current = get_system_settings(db).model_dump()
    from app.services.settings import SystemSettings

    save_system_settings(db, SystemSettings.model_validate({**current, **values}), None)
    db.commit()


PDF_BYTES = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def clamav_available() -> bool:
    from app.services import clamav

    return clamav.ping()


def make_role(db, key: str, permissions: list[str], name: str | None = None):  # noqa: ANN001, ANN201
    """Fiktive Rolle für Tests (z. B. eine Rolle ohne Administrationsrechte)."""
    from app.models import Role, RolePermission

    role = Role(key=key, name=name or key, description="Testrolle", is_system=False)
    db.add(role)
    db.flush()
    for perm in permissions:
        db.add(RolePermission(role_id=role.id, permission_key=perm))
    db.commit()
    return role
