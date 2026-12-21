"""Einheitentests ohne HTTP: Kryptografie, Passwörter, Zeit, Berechtigungskatalog."""

from datetime import UTC, datetime

import pytest

from app.authn import passwords
from app.authz.permissions import CATALOG, DEFAULT_ROLES, OBJECT_PERMISSIONS, SYSTEM_PERMISSIONS
from app.core import crypto
from app.core.time import to_berlin


def test_secret_roundtrip_and_context_binding():
    blob = crypto.encrypt_secret("geheim", "ctx.a")
    assert b"geheim" not in blob
    assert crypto.decrypt_secret(blob, "ctx.a") == "geheim"
    with pytest.raises(Exception):  # noqa: B017
        crypto.decrypt_secret(blob, "ctx.b")
    assert crypto.encrypt_secret("geheim", "ctx.a") != blob  # zufälliger Nonce


def test_password_hash_is_argon2id():
    h = passwords.hash_password("Ein-Langes-Passwort-1")
    assert h.startswith("$argon2id$")
    assert passwords.verify_password(h, "Ein-Langes-Passwort-1")
    assert not passwords.verify_password(h, "falsch")
    assert not passwords.verify_password(None, "egal")


@pytest.mark.parametrize(
    ("pw", "ok"),
    [
        ("kurz", False),
        ("abababababababab", False),
        ("nur-kleinbuchstaben-lang", True),
        ("Max.Mustermann-2026", False),
        ("Gutes-Passwort-2026", True),
    ],
)
def test_password_policy(pw, ok):
    assert (passwords.policy_violations(pw, "max.mustermann") == []) is ok


def test_berlin_time_dst():
    assert to_berlin(datetime(2026, 7, 1, 10, 0, tzinfo=UTC)).hour == 12
    assert to_berlin(datetime(2026, 12, 1, 10, 0, tzinfo=UTC)).hour == 11


def test_catalog_consistency():
    keys = [p.key for p in CATALOG]
    assert len(keys) == len(set(keys))
    assert SYSTEM_PERMISSIONS.isdisjoint(OBJECT_PERMISSIONS)
    for role in DEFAULT_ROLES:
        assert role.permissions <= set(keys), role.key


def test_administrator_role_has_no_business_rights():
    admin = next(r for r in DEFAULT_ROLES if r.key == "administrator")
    assert not (admin.permissions & OBJECT_PERMISSIONS)
    assert all(p.startswith(("system.", "config.", "audit.")) for p in admin.permissions)


def test_redis_dsn_includes_secret_password():
    from app.core.config import Settings

    s = Settings(redis_url="redis://redis:6379/0", redis_password="p@ss/wort")
    assert s.redis_dsn == "redis://:p%40ss%2Fwort@redis:6379/0"
    assert Settings(redis_url="redis://redis:6379/0").redis_dsn == "redis://redis:6379/0"
