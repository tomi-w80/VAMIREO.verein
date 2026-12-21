"""Rechte der Grundausstattung (TA-A03, TA-A04, TA-P01, TA-S01, TA-S02, TA-R03, V-R-02).

Fachliche Rechte entstehen ab Phase 0.2; die Prüfung „Sys-Administration ohne Fachrechte“ (AT-13) wird dann
um die fachlichen Endpunkte erweitert.
"""

from sqlalchemy import select

from app.authz.permissions import CATALOG, DEFAULT_ROLES
from tests.conftest import PASSWORD, login, make_user

ADMIN = "/api/internal/v1/admin"


def _role_id(db, key):  # noqa: ANN001, ANN202
    from app.models import Role

    return str(db.execute(select(Role.id).where(Role.key == key)).scalar_one())


def test_new_user_has_no_rights(db, client):
    """Neue Konten haben keine Rechte (TA-A03): kein Sys-Bereich, aber Info und Handbuch (TA-S01)."""
    make_user(db, "neu.person")
    s = login(client, "neu.person")
    assert s.me["permissions"] == [] and s.me["has_business_role"] is False
    for path in ("/users", "/roles", "/organization", "/settings", "/smtp", "/ldap", "/audit"):
        assert s.client.get(f"{ADMIN}{path}").status_code == 403, path
    assert s.client.get("/api/internal/v1/auth/me").status_code == 200


def test_sys_admin_role_contains_no_business_rights():
    """Die Systemadministration hat keine fachlichen Rechte (TA-A04)."""
    admin_role = next(r for r in DEFAULT_ROLES if r.key == "administrator")
    business = {p.key for p in CATALOG if p.kind == "object"}
    assert not admin_role.permissions & business


def test_admin_cannot_grant_roles_to_self(db, admin):
    r = admin.client.post(
        f"{ADMIN}/users/{admin.user.id}/roles", json={"role_id": _role_id(db, "administrator"), "reason": "Test"}
    )
    assert r.status_code == 403


def test_admin_role_only_for_local_accounts(db, admin):
    """Rollen mit Sys-Rechten nur für lokale Konten (TA-P01, TA-OE-01)."""
    ad_user = make_user(db, "ad.person", account_type="ldap")
    r = admin.client.post(
        f"{ADMIN}/users/{ad_user.id}/roles", json={"role_id": _role_id(db, "administrator"), "reason": "Test"}
    )
    assert r.status_code == 400


def test_role_grant_and_revoke_effective_on_next_request(db, admin, client_factory):
    make_user(db, "wechsel.person")
    other = client_factory()
    login(other, "wechsel.person")
    assert other.get(f"{ADMIN}/audit").status_code == 403

    r = admin.client.post(f"{ADMIN}/roles", json={"name": "Kassenprüfung Protokoll", "permissions": ["audit.read"]})
    role_id = r.json()["id"]
    uid = next(u["id"] for u in admin.client.get(f"{ADMIN}/users").json() if u["username"] == "wechsel.person")
    r = admin.client.post(f"{ADMIN}/users/{uid}/roles", json={"role_id": role_id})
    assert r.status_code == 201, r.text
    assignment_id = r.json()["assignments"][0]["id"]
    assert other.get(f"{ADMIN}/audit").status_code == 200

    assert admin.client.delete(f"{ADMIN}/users/{uid}/roles/{assignment_id}").status_code == 200
    assert other.get(f"{ADMIN}/audit").status_code == 403


def test_internal_deactivation_ends_session(db, admin, client_factory):
    make_user(db, "deakt.person")
    other = client_factory()
    login(other, "deakt.person")
    assert other.get("/api/internal/v1/auth/me").status_code == 200
    detail = next(u for u in admin.client.get(f"{ADMIN}/users").json() if u["username"] == "deakt.person")
    full = admin.client.get(f"{ADMIN}/users/{detail['id']}").json()
    r = admin.client.patch(f"{ADMIN}/users/{detail['id']}", json={"version": full["version"], "is_active": False})
    assert r.status_code == 200, r.text
    assert other.get("/api/internal/v1/auth/me").status_code == 401
    retry = client_factory().post(
        "/api/internal/v1/auth/login",
        json={"account_type": "local", "username": "deakt.person", "password": PASSWORD},
    )
    assert retry.status_code == 401


def test_notifications_are_private(db, client_factory):
    """Benachrichtigungen sieht nur die eigene Person (TA-BN01, TA-BN02)."""
    from app.models import User
    from app.services.notifications import notify

    a = make_user(db, "person.a")
    make_user(db, "person.b")
    notify(db, [a.id], type="test", text="Fiktiver Hinweis", dedup_key="t1")
    notify(db, [a.id], type="test", text="Fiktiver Hinweis", dedup_key="t1")  # keine Dublette
    db.commit()
    sa = login(client_factory(), "person.a")
    sb = login(client_factory(), "person.b")
    assert len(sa.client.get("/api/internal/v1/notifications").json()) == 1
    assert sb.client.get("/api/internal/v1/notifications").json() == []
    assert db.get(User, a.id) is not None
