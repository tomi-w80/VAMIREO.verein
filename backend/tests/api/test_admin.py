"""Administration: Schutzregeln, Rollen, Organisation, Einstellungen, Audit (TA-A03/A04, TA-O01–O04, TA-Q02, TA-X04)."""

import pytest
from sqlalchemy import select, text

from tests.conftest import APP_URL, login, make_user

API = "/api/internal/v1/admin"


def _role_id(db, key):
    from app.models import Role

    return str(db.execute(select(Role.id).where(Role.key == key)).scalar_one())


def test_admin_cannot_assign_roles_to_self(db, admin):
    r = admin.client.post(
        f"{API}/users/{admin.user.id}/roles",
        json={"role_id": _role_id(db, "administrator"), "scope_type": "global", "reason": "Selbstvergabe"},
    )
    assert r.status_code == 403


def test_admin_cannot_edit_role_they_hold(db, admin):
    role = admin.client.get(f"{API}/roles/{_role_id(db, 'administrator')}").json()
    r = admin.client.patch(
        f"{API}/roles/{role['id']}",
        json={"version": role["version"], "permissions": role["permissions"] + ["audit.export"]},
    )
    assert r.status_code == 403


def test_only_global_scope_is_available(db, admin):
    """Ein Verein je Installation: Rollen gelten vereinsweit (V-R-01)."""
    target = make_user(db, "ziel.person")
    r = admin.client.post(
        f"{API}/users/{target.id}/roles",
        json={"role_id": _role_id(db, "administrator"), "scope_type": "org_unit", "reason": "Test"},
    )
    assert r.status_code in (400, 422)


def test_last_admin_is_protected(db, admin, client_factory):
    """Ein zweiter, nur befristeter Administrator darf den letzten unbefristeten nicht entmachten."""
    from datetime import timedelta

    from app.core.time import berlin_today
    from app.models import UserRoleAssignment

    detail = admin.client.get(f"{API}/users/{admin.user.id}").json()
    # Eigene Rolle entziehen ist generell nicht möglich
    assert admin.client.delete(f"{API}/users/{admin.user.id}/roles/{detail['assignments'][0]['id']}").status_code == 403

    temp = make_user(db, "befristet.admin", mfa=True)
    db.add(
        UserRoleAssignment(
            user_id=temp.id,
            role_id=_role_id(db, "administrator"),
            scope_type="global",
            valid_until=berlin_today() + timedelta(days=5),
            reason="Test",
        )
    )
    db.commit()
    other = login(client_factory(), "befristet.admin", totp_secret=temp.totp_secret_for_tests)
    r = other.client.delete(f"{API}/users/{admin.user.id}/roles/{detail['assignments'][0]['id']}")
    assert r.status_code == 400 and r.json()["code"] == "last_admin"
    r = other.client.patch(f"{API}/users/{admin.user.id}", json={"version": detail["version"], "is_active": False})
    assert r.status_code == 400 and r.json()["code"] == "last_admin"


def test_new_local_user_has_no_rights_and_must_change_password(db, admin, client_factory):
    r = admin.client.post(
        f"{API}/users",
        json={
            "username": "frisch.person",
            "first_name": "Frieda",
            "last_name": "Frisch",
            "password": "Start-Passwort-2026!",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["assignments"] == [] and r.json()["must_change_password"] is True
    c = client_factory()
    s = login(c, "frisch.person", "Start-Passwort-2026!")
    assert s.me["session_stage"] == "password_change_required"


def test_weak_password_rejected(admin):
    r = admin.client.post(
        f"{API}/users", json={"username": "schwach.person", "first_name": "S", "last_name": "S", "password": "abc"}
    )
    assert r.status_code == 400


def test_optimistic_locking_on_user_update(db, admin):
    target = make_user(db, "sperr.ziel")
    v = admin.client.get(f"{API}/users/{target.id}").json()["version"]
    assert admin.client.patch(f"{API}/users/{target.id}", json={"version": v, "first_name": "Neu"}).status_code == 200
    r = admin.client.patch(f"{API}/users/{target.id}", json={"version": v, "first_name": "Alt"})
    assert r.status_code == 409


def test_custom_role_lifecycle(db, admin):
    r = admin.client.post(f"{API}/roles", json={"name": "Nur Protokoll", "permissions": ["audit.read"]})
    assert r.status_code == 201, r.text
    role = r.json()
    bad = admin.client.post(f"{API}/roles", json={"name": "Kaputt", "permissions": ["gibt.es.nicht"]})
    assert bad.status_code == 400
    r = admin.client.patch(f"{API}/roles/{role['id']}", json={"version": role["version"], "name": "Übersicht"})
    assert r.status_code == 200 and r.json()["name"] == "Übersicht"
    assert admin.client.delete(f"{API}/roles/{role['id']}").status_code == 200
    system_role = _role_id(db, "administrator")
    assert admin.client.delete(f"{API}/roles/{system_role}").status_code == 400


def test_organization_master_data(db, admin, client):
    """Vereinsstammdaten (V-R-01): Prüfung der Gläubiger-ID, Name in der Kopfzeile, vertrauliche Werte im Audit."""
    from app.models import AuditEntry

    org = admin.client.get(f"{API}/organization").json()
    assert org["name"] and org["fiscal_year_start_month"] == 1
    bad = admin.client.put(
        f"{API}/organization", json={"version": org["version"], "values": {"creditor_id": "DE00ZZZ00000000001"}}
    )
    assert bad.status_code == 400 and "creditor_id" in bad.json()["field_errors"]
    values = {
        "name": "Förderverein Musterschule e. V.",
        "short_name": "Förderverein",
        "postal_code": "01234",
        "register_court": "Amtsgericht Musterstadt",
        "register_number": "VR 0000",
        "representatives": [{"name": "Erika Musterfrau", "function": "1. Vorsitzende"}],
        "tax_number": "000/000/00000",
        "creditor_id": "de98 zzz0 9999 9999 99",
    }
    r = admin.client.put(f"{API}/organization", json={"version": org["version"], "values": values})
    assert r.status_code == 200, r.text
    assert r.json()["creditor_id"] == "DE98ZZZ09999999999"
    assert r.json()["postal_code"] == "01234"  # führende Null bleibt erhalten
    stale = admin.client.put(f"{API}/organization", json={"version": org["version"], "values": {"name": "Alt"}})
    assert stale.status_code == 409
    assert admin.client.get("/api/internal/v1/auth/me").json()["workspace"]["organization_name"] == "Förderverein"
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "config.organization.updated")).scalar_one()
    assert entry.details["tax_number"] == "geändert" and "000/000" not in str(entry.details)


def test_organization_requires_right(db, client):
    make_user(db, "ohne.rechte")
    s = login(client, "ohne.rechte")
    assert s.client.get(f"{API}/organization").status_code == 403


def test_ldap_config_never_returns_secret(db, admin):
    cfg = admin.client.get(f"{API}/ldap").json()
    assert cfg["bind_password_set"] is False
    body = {k: v for k, v in cfg.items() if k not in ("bind_password_set", "ca_certificates", "updated_at")}
    body.update(bind_password="Geheim-Dienstkonto-123", bind_dn="CN=svc,DC=example,DC=invalid")
    r = admin.client.put(f"{API}/ldap", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["bind_password_set"] is True
    assert "Geheim-Dienstkonto-123" not in r.text
    assert "Geheim-Dienstkonto-123" not in admin.client.get(f"{API}/audit").text
    from app.models import LdapConfig

    db.expire_all()
    stored = db.get(LdapConfig, 1).bind_password_enc
    assert b"Geheim-Dienstkonto-123" not in stored


def test_ldap_config_rejects_invalid_ca(admin):
    cfg = admin.client.get(f"{API}/ldap").json()
    body = {k: v for k, v in cfg.items() if k not in ("bind_password_set", "ca_certificates", "updated_at")}
    body["ca_certificates_pem"] = "-----BEGIN CERTIFICATE-----\nkaputt\n-----END CERTIFICATE-----"
    assert admin.client.put(f"{API}/ldap", json=body).status_code == 400


def test_ldap_has_no_option_to_disable_certificate_check(admin):
    cfg = admin.client.get(f"{API}/ldap").json()
    assert not any(k for k in cfg if "verify" in k or "insecure" in k or "tls_check" in k)
    assert cfg["security"] in ("ldaps", "starttls")


def test_settings_partial_update_and_app_links(db, admin, client):
    s = admin.client.get(f"{API}/settings").json()
    links = [
        {"name": "VAMIREO.doku", "url": "https://doku.example.invalid"},
        {"name": "VAMIREO.erp", "url": ""},
        {"name": "VAMIREO.neu", "url": "http://localhost:8080"},
    ]
    r = admin.client.put(f"{API}/settings", json={"version": s["version"], "values": {"app_links": links}})
    assert r.status_code == 200, r.text
    assert r.json()["session_idle_minutes"] == s["session_idle_minutes"]  # Teilaktualisierung
    bad = admin.client.put(f"{API}/settings", json={"version": r.json()["version"], "values": {"unbekannt": 1}})
    assert bad.status_code == 400
    insecure = [{"name": "Unsicher", "url": "http://doku.example.invalid"}]
    bad = admin.client.put(f"{API}/settings", json={"version": r.json()["version"], "values": {"app_links": insecure}})
    assert bad.status_code == 400
    dupes = [{"name": "A", "url": ""}, {"name": "a", "url": ""}]
    bad = admin.client.put(f"{API}/settings", json={"version": r.json()["version"], "values": {"app_links": dupes}})
    assert bad.status_code == 400
    # Nur Einträge mit Adresse erscheinen, in gepflegter Reihenfolge (TA-Q03)
    shown = admin.client.get("/api/internal/v1/auth/me").json()["workspace"]["app_links"]
    assert [(x["label"], x["url"]) for x in shown] == [
        ("VAMIREO.doku", "https://doku.example.invalid"),
        ("VAMIREO.neu", "http://localhost:8080"),
    ]


def test_custom_logo(db, admin, client):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = admin.client.put(f"{API}/organization/logo", files={"file": ("logo.png", png, "image/png")})
    assert r.status_code == 200, r.text
    brand = client.get("/api/public/v1/branding").json()
    assert brand["logo_custom"] is True
    assert client.get(brand["logo_url"]).content == png
    bad = admin.client.put(f"{API}/organization/logo", files={"file": ("x.svg", b"<svg/>", "image/svg+xml")})
    assert bad.status_code == 400
    # Endung täuscht nicht: geprüft wird der Inhalt (TA-O02)
    bad = admin.client.put(f"{API}/organization/logo", files={"file": ("x.png", b"<svg/>", "image/png")})
    assert bad.status_code == 400
    big = admin.client.put(
        f"{API}/organization/logo", files={"file": ("gross.png", png + b"\x00" * 1_000_000, "image/png")}
    )
    assert big.status_code == 400
    assert admin.client.delete(f"{API}/organization/logo").status_code == 200
    assert client.get("/api/public/v1/branding").json()["logo_custom"] is False


def test_role_grant_and_revoke_are_audited(db, admin):
    from app.models import AuditEntry

    target = make_user(db, "protokoll.ziel")
    r = admin.client.post(
        f"{API}/users/{target.id}/roles",
        json={"role_id": _role_id(db, "administrator"), "scope_type": "global", "reason": "Vertretung"},
    )
    assert r.status_code == 201
    assignment = next(a for a in r.json()["assignments"] if a["revoked_at"] is None)
    assert admin.client.delete(f"{API}/users/{target.id}/roles/{assignment['id']}").status_code == 200

    entries = (
        db.execute(
            select(AuditEntry)
            .where(AuditEntry.action.in_(("user.role.granted", "user.role.revoked")))
            .order_by(AuditEntry.id)
        )
        .scalars()
        .all()
    )
    assert [e.action for e in entries] == ["user.role.granted", "user.role.revoked"]
    for e in entries:
        assert e.actor_user_id == admin.user.id and e.object_id == str(target.id)


def test_audit_chain_and_immutability(db, admin):
    admin.client.post(f"{API}/roles", json={"name": "Auditprobe", "permissions": ["audit.read"]})
    page = admin.client.get(f"{API}/audit", params={"action": "role."}).json()
    assert page["total"] >= 1
    assert admin.client.post(f"{API}/audit/verify").json()["valid"] is True

    from sqlalchemy import create_engine

    eng = create_engine(APP_URL)
    with eng.connect() as c:
        for stmt in ("DELETE FROM audit_log", "UPDATE audit_log SET action = 'x'", "TRUNCATE audit_log"):
            with pytest.raises(Exception, match="permission denied|unveränderlich"):
                c.execute(text(stmt))
            c.rollback()
    eng.dispose()


def test_audit_tampering_detected(db, admin, owner_engine):
    admin.client.post(f"{API}/roles", json={"name": "Manipulationsprobe", "permissions": ["audit.read"]})
    with owner_engine.begin() as c:
        c.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_immutable"))
        c.execute(
            text("UPDATE audit_log SET details = '{\"manipuliert\": true}' WHERE id = (SELECT min(id) FROM audit_log)")
        )
        c.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_immutable"))
    assert admin.client.post(f"{API}/audit/verify").json()["valid"] is False


def test_system_info_shows_version_without_secrets(admin):
    info = admin.client.get(f"{API}/system").json()
    assert info["version"] == open(__file__.split("/backend/")[0] + "/VERSION").read().strip()
    assert "master" not in str(info).lower() and "password" not in str(info).lower()


def test_version_is_consistent_across_deployment_files() -> None:
    """VERSION, Image-Kennzeichnung in compose.yaml und .env.example sowie die Paketversionen stimmen überein."""
    import json
    import re
    import tomllib
    from pathlib import Path

    root = Path(__file__.split("/backend/")[0])
    version = (root / "VERSION").read_text().strip()
    assert set(re.findall(r"VEREIN_VERSION:-([0-9.]+)", (root / "compose.yaml").read_text())) == {version}
    assert re.findall(r"^VEREIN_VERSION=(.+)$", (root / ".env.example").read_text(), re.M) == [version]
    assert tomllib.loads((root / "backend/pyproject.toml").read_text())["project"]["version"] == version
    assert json.loads((root / "frontend/package.json").read_text())["version"] == version
