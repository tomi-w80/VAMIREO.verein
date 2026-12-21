"""LDAP/AD-Anbindung (AT-18, AT-19, AT-46 bis AT-56, AT-58) gegen das Samba-Test-AD (Simulation)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from tests.conftest import login
from tests.ldap.conftest import FOREIGN_CA, OTHER_GROUP_DN, USER_PASSWORD

pytestmark = pytest.mark.ldap
LOGIN = "/api/internal/v1/auth/login"
ME = "/api/internal/v1/auth/me"
AUDIT = "/api/internal/v1/admin/audit"


def _ldap_login(client, username, password=USER_PASSWORD):
    return client.post(LOGIN, json={"account_type": "ldap", "username": username, "password": password})


def _user(db, username):
    from app.models import User

    db.expire_all()
    return db.execute(select(User).where(User.username == username)).scalar_one_or_none()


def _age_ldap_sessions(db, seconds=3600):
    """Simuliert den Ablauf des Prüfintervalls (statt real zu warten)."""
    from app.core.time import utcnow
    from app.models import UserSession

    for s in db.execute(select(UserSession).where(UserSession.auth_method == "ldap")).scalars():
        s.ldap_verified_at = utcnow() - timedelta(seconds=seconds)
        s.ldap_last_attempt_at = None
    db.commit()


@pytest.mark.at("AT-46")
def test_connection_test_is_encrypted_and_successful(ldap_config, admin):
    r = admin.client.post("/api/internal/v1/admin/ldap/test-connection").json()
    assert r["success"] is True, r
    assert r["details"].get("tls") or "verschlüsselt" in r["message"]


def test_user_test_checks_group(ldap_config, admin):
    ok = admin.client.post("/api/internal/v1/admin/ldap/test-user", json={"username": "erika.musterfrau"}).json()
    assert ok["success"] is True, ok
    no = admin.client.post("/api/internal/v1/admin/ldap/test-user", json={"username": "ohne.gruppe"}).json()
    assert no["success"] is False and no["details"]["in_access_group"] is False


@pytest.mark.at("AT-47")
@pytest.mark.at("AT-49")
def test_first_login_creates_profile_without_rights(ldap_config, db, client):
    r = _ldap_login(client, "erika.musterfrau")
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["session_stage"] == "full"
    assert me["permissions"] == [] and me["grants"] == []
    user = _user(db, "erika.musterfrau")
    assert user.account_type == "ldap" and user.first_name == "Erika" and user.directory_id
    assert user.password_hash is None
    assert user.role_assignments == []


@pytest.mark.at("AT-18")
@pytest.mark.at("AT-50")
def test_ldap_login_with_internal_role(ldap_config, db, admin, client_factory):
    """Rollen werden in der Anwendung vergeben, nicht aus AD-Gruppen abgeleitet (TA-A03, TA-SSO08)."""
    c = client_factory()
    assert _ldap_login(c, "max.mustermann").status_code == 200
    c.headers["X-CSRF-Token"] = c.get(ME).json()["csrf_token"]
    assert c.get(AUDIT).status_code == 403
    uid = _user(db, "max.mustermann").id
    role = admin.client.post(
        "/api/internal/v1/admin/roles", json={"name": "Protokoll lesen", "permissions": ["audit.read"]}
    ).json()
    r = admin.client.post(f"/api/internal/v1/admin/users/{uid}/roles", json={"role_id": role["id"], "reason": "Test"})
    assert r.status_code == 201, r.text
    # Keine zusätzliche AD-Gruppe nötig; Recht wirkt bei der nächsten Anfrage
    assert c.get(AUDIT).status_code == 200


@pytest.mark.at("AT-48")
def test_user_without_group_is_rejected(ldap_config, db, client):
    r = _ldap_login(client, "ohne.gruppe")
    assert r.status_code == 401
    assert _user(db, "ohne.gruppe") is None


@pytest.mark.at("AT-19")
def test_disabled_ad_account_is_rejected(ldap_config, db, client):
    r = _ldap_login(client, "gesperrt.konto")
    assert r.status_code == 401
    assert _user(db, "gesperrt.konto") is None


def test_wrong_password_and_empty_password(ldap_config, client):
    assert _ldap_login(client, "erika.musterfrau", "falsches-Passwort-1").status_code == 401
    r = client.post(LOGIN, json={"account_type": "ldap", "username": "erika.musterfrau", "password": " "})
    assert r.status_code == 401


def test_nested_group_membership(ldap_config, db, client_factory):
    assert _ldap_login(client_factory(), "verschachtelt.konto").status_code == 200
    ldap_config.nested_groups = False
    db.commit()
    assert _ldap_login(client_factory(), "verschachtelt.konto").status_code == 401


def test_local_and_ldap_accounts_are_separate(ldap_config, db, client):
    """Gleichnamiges lokales Konto: LDAP-Anmeldung darf es nicht übernehmen."""
    from tests.conftest import make_user

    make_user(db, "lena.beispiel")
    r = _ldap_login(client, "lena.beispiel")
    assert r.status_code in (401, 409)
    assert _user(db, "lena.beispiel").account_type == "local"


@pytest.mark.at("AT-51")
def test_removed_from_group_loses_access_after_interval(ldap_config, db, ad, client):
    s = login(client, "lena.beispiel", USER_PASSWORD, account_type="ldap")
    assert s.me["session_stage"] == "full"
    ad.remove_from_group("lena.beispiel")
    assert client.get(ME).status_code == 200  # innerhalb des Prüfintervalls noch gültig
    _age_ldap_sessions(db)
    r = client.get(ME)
    assert r.status_code == 401 and r.json()["code"] == "session_invalid"
    assert _ldap_login(client, "lena.beispiel").status_code == 401


def test_background_job_revokes_sessions(ldap_config, db, ad, client):
    from app.models import UserSession
    from app.services.ldap_sessions import revalidate_due_sessions

    login(client, "lena.beispiel", USER_PASSWORD, account_type="ldap")
    ad.remove_from_group("lena.beispiel")
    _age_ldap_sessions(db)
    counts = revalidate_due_sessions(db)
    assert counts["revoked"] == 1
    db.expire_all()
    assert db.execute(select(UserSession.state)).scalar_one() == "revoked"


@pytest.mark.at("AT-52")
def test_disabled_account_new_login_denied_and_session_ended(ldap_config, db, ad, client_factory):
    c = client_factory()
    login(c, "max.mustermann", USER_PASSWORD, account_type="ldap")
    ad.set_disabled("max.mustermann", True)
    assert _ldap_login(client_factory(), "max.mustermann").status_code == 401
    _age_ldap_sessions(db)
    assert c.get(ME).status_code == 401


@pytest.mark.at("AT-53")
def test_ldap_unreachable(ldap_config, db, admin, client_factory):
    """Lokaler Admin weiter möglich; LDAP-Anmeldung und bestehende LDAP-Sitzungen gesperrt."""
    c = client_factory()
    login(c, "erika.musterfrau", USER_PASSWORD, account_type="ldap")
    ldap_config.port = 1  # nicht erreichbar
    ldap_config.timeout_seconds = 1
    db.commit()
    r = _ldap_login(client_factory(), "erika.musterfrau")
    assert r.status_code == 503
    _age_ldap_sessions(db)
    r = c.get(ME)
    assert r.status_code == 423 and r.json()["code"] == "session_suspended"
    # Lokaler Administrator kann sich weiterhin anmelden
    assert admin.client.get("/api/internal/v1/admin/users").status_code == 200
    from tests.conftest import make_user

    second = make_user(db, "zweit.admin", roles=[("administrator", "global", None)], mfa=True)
    assert (
        login(client_factory(), "zweit.admin", totp_secret=second.totp_secret_for_tests).me["session_stage"] == "full"
    )
    # Server wieder erreichbar: Sitzung wird nach erfolgreicher Prüfung freigegeben
    from tests.ldap.conftest import PORT

    ldap_config.port = PORT
    ldap_config.timeout_seconds = 3
    db.commit()
    _age_ldap_sessions(db)
    assert c.get(ME).status_code == 200


@pytest.mark.at("AT-54")
def test_config_change_takes_effect_without_restart(ldap_config, db, admin, client_factory):
    cfg = admin.client.get("/api/internal/v1/admin/ldap").json()
    body = {k: v for k, v in cfg.items() if k not in ("bind_password_set", "ca_certificates", "updated_at")}
    body["access_group_dn"] = OTHER_GROUP_DN
    assert admin.client.put("/api/internal/v1/admin/ldap", json=body).status_code == 200
    assert _ldap_login(client_factory(), "ohne.gruppe").status_code == 200
    assert _ldap_login(client_factory(), "erika.musterfrau").status_code == 401


@pytest.mark.at("AT-55")
def test_ldap_login_needs_no_other_vamireo_application(ldap_config, client):
    """In dieser Testumgebung laufen weder ERP noch Doku; die Anmeldung erfolgt direkt gegen das AD."""
    assert _ldap_login(client, "erika.musterfrau").status_code == 200


@pytest.mark.at("AT-56")
def test_untrusted_certificate_is_rejected(ldap_config, db, admin, client):
    ldap_config.ca_certificates_pem = FOREIGN_CA.read_text()
    db.commit()
    r = admin.client.post("/api/internal/v1/admin/ldap/test-connection").json()
    assert r["success"] is False and r["details"]["code"] == "certificate_error"
    assert _ldap_login(client, "erika.musterfrau").status_code == 503


def test_hostname_mismatch_is_rejected(ldap_config, db, admin):
    ldap_config.server_hosts = ["127.0.0.1"]  # Zertifikat gilt nur für test-ad/localhost
    db.commit()
    r = admin.client.post("/api/internal/v1/admin/ldap/test-connection").json()
    assert r["success"] is False and r["details"]["code"] == "certificate_error"


@pytest.mark.at("AT-58")
def test_attribute_sync_keeps_internal_roles(ldap_config, db, ad, client_factory):
    from app.models import UserRoleAssignment
    from tests.conftest import make_role

    assert _ldap_login(client_factory(), "erika.musterfrau").status_code == 200
    user = _user(db, "erika.musterfrau")
    role_id = make_role(db, "protokoll", ["audit.read"]).id
    db.add(UserRoleAssignment(user_id=user.id, role_id=role_id, scope_type="global", reason="Test"))
    db.commit()
    ad.set_attr("erika.musterfrau", "sn", "Musterfrau-Neu")
    ad.set_attr("erika.musterfrau", "mail", "erika.neu@testad.vamireo.test")
    r = _ldap_login(client_factory(), "erika.musterfrau")
    assert r.status_code == 200
    assert "audit.read" in r.json()["permissions"]
    user = _user(db, "erika.musterfrau")
    assert user.last_name == "Musterfrau-Neu" and user.email == "erika.neu@testad.vamireo.test"
    assert [a.role_id for a in user.role_assignments] == [role_id]


def test_internal_deactivation_beats_ad_group(ldap_config, db, client):
    """AT-61 für LDAP-Konten: intern deaktiviert, obwohl in der AD-Gruppe."""
    assert _ldap_login(client, "erika.musterfrau").status_code == 200
    user = _user(db, "erika.musterfrau")
    user.is_active = False
    db.commit()
    assert client.get(ME).status_code == 401
    assert _ldap_login(client, "erika.musterfrau").status_code == 401
