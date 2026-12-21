"""Windows-Anmeldung (Kerberos/SPNEGO) mit echten Tickets vom Samba-Test-AD (Simulation, kein Kunden-AD).

Das Test-AD ist zugleich Kerberos-Server (KDC, Port 16088) und legt das Dienstkonto svc-verein-http mit
dem Prinzipal HTTP/verein.testad.vamireo.test an. Die Keytab wird aus dem Container kopiert:
    docker cp <test-ad>:/var/lib/samba/http.keytab deploy/test-ad/certs/http.keytab
Die Tickets holen sich die Tests wie ein Windows-Client mit Benutzername und Passwort eines fiktiven Kontos.
"""

import base64
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from tests.conftest import login
from tests.ldap.conftest import CA, USER_PASSWORD

pytestmark = pytest.mark.ldap

KERBEROS = "/api/internal/v1/auth/kerberos"
ME = "/api/internal/v1/auth/me"
REALM = "TESTAD.VAMIREO.TEST"
SPN_HOST = "verein.testad.vamireo.test"
KDC = os.environ.get("VEREIN_TEST_KDC", "127.0.0.1:16088")
KEYTAB = Path(os.environ.get("VEREIN_TEST_KEYTAB", CA.with_name("http.keytab")))
HEADERS = {"X-VAMIREO-Login": "1"}


@pytest.fixture
def kerberos(ldap_config, db, tmp_path, monkeypatch):  # noqa: ANN001, ANN201
    """Windows-Anmeldung einschalten: Keytab, Realm, krb5.conf für das Test-AD."""
    if not KEYTAB.is_file() or KEYTAB.stat().st_size == 0:
        message = f"Keytab {KEYTAB} fehlt – Kerberos-Tests nicht ausgeführt"
        if os.environ.get("VEREIN_TEST_REQUIRE_LDAP") == "1":
            pytest.fail(message)
        pytest.skip(message)
    pytest.importorskip("gssapi")
    conf = tmp_path / "krb5.conf"
    conf.write_text(
        "[libdefaults]\n"
        f"  default_realm = {REALM}\n"
        "  dns_lookup_realm = false\n  dns_lookup_kdc = false\n"
        "  dns_canonicalize_hostname = false\n  rdns = false\n  udp_preference_limit = 1\n"
        f"[realms]\n  {REALM} = {{\n    kdc = {KDC}\n  }}\n"
    )
    monkeypatch.setenv("KRB5_CONFIG", str(conf))
    monkeypatch.setenv("KRB5RCACHEDIR", str(tmp_path))
    monkeypatch.setenv("KRB5CCNAME", "MEMORY:verein-tests")
    from app.core.config import get_settings
    from app.services.kerberos import KerberosSettings, save_kerberos_settings

    monkeypatch.setattr(get_settings(), "kerberos_keytab", KEYTAB)
    save_kerberos_settings(db, KerberosSettings(enabled=True, realm=REALM, auto_login=True), None)
    db.commit()
    return REALM


def ticket(user: str, password: str = USER_PASSWORD, host: str = SPN_HOST) -> bytes:
    """SPNEGO-Token wie vom Browser auf einem Domänenrechner."""
    import gssapi
    from gssapi.raw import acquire_cred_with_password

    krb5 = gssapi.OID.from_int_seq("1.2.840.113554.1.2.2")
    spnego = gssapi.OID.from_int_seq("1.3.6.1.5.5.2")
    name = gssapi.Name(f"{user}@{REALM}", gssapi.NameType.kerberos_principal)
    creds = acquire_cred_with_password(name, password.encode(), usage="initiate", mechs=[krb5, spnego]).creds
    target = gssapi.Name(f"HTTP@{host}", gssapi.NameType.hostbased_service)
    ctx = gssapi.SecurityContext(name=target, creds=gssapi.Credentials(creds), usage="initiate", mech=spnego)
    return ctx.step()


def _negotiate(client, token: bytes):  # noqa: ANN001, ANN202
    return client.post(KERBEROS, headers={**HEADERS, "Authorization": "Negotiate " + base64.b64encode(token).decode()})


def _user(db, username):  # noqa: ANN001, ANN202
    from app.models import User

    db.expire_all()
    return db.execute(select(User).where(User.username == username)).scalar_one_or_none()


def _last_failure(db) -> str | None:  # noqa: ANN001
    from app.models import LoginAttempt

    db.expire_all()
    row = db.execute(
        select(LoginAttempt).where(LoginAttempt.success.is_(False)).order_by(LoginAttempt.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    return row.reason_code if row else None


def test_challenge_without_ticket(kerberos, client):  # noqa: ANN001
    r = client.post(KERBEROS, headers=HEADERS)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Negotiate"


def test_requires_same_origin_header(kerberos, client):  # noqa: ANN001
    r = client.post(KERBEROS)
    assert r.status_code == 400
    assert "www-authenticate" not in r.headers


def test_windows_login_creates_domain_user_without_rights(kerberos, db, client):  # noqa: ANN001
    r = _negotiate(client, ticket("max.mustermann"))
    assert r.status_code == 200, r.text
    assert r.json()["user"]["username"] == "max.mustermann"
    assert r.json()["permissions"] == []
    user = _user(db, "max.mustermann")
    assert user.account_type == "ldap"
    assert client.get(ME).status_code == 200

    from app.models import AuditEntry, UserSession

    sess = db.execute(select(UserSession).where(UserSession.user_id == user.id)).scalar_one()
    assert sess.auth_method == "ldap"  # gleiche LDAP-Nachprüfung wie nach Passwortanmeldung
    entry = db.execute(
        select(AuditEntry).where(AuditEntry.action == "auth.login.success").order_by(AuditEntry.id.desc()).limit(1)
    ).scalar_one()
    assert entry.details["method"] == "kerberos"


def test_replayed_ticket_is_rejected(kerberos, db, client_factory):  # noqa: ANN001
    token = ticket("max.mustermann")
    assert _negotiate(client_factory(), token).status_code == 200
    r = _negotiate(client_factory(), token)
    assert r.status_code == 401
    assert "www-authenticate" not in r.headers  # keine Endlosschleife im Browser
    assert _last_failure(db) == "replayed_ticket"


def test_user_outside_access_group_is_rejected(kerberos, db, client):  # noqa: ANN001
    assert _negotiate(client, ticket("ohne.gruppe")).status_code == 401
    assert _user(db, "ohne.gruppe") is None
    assert _last_failure(db) == "not_in_group"


def test_account_disabled_after_ticket_issue_is_rejected(kerberos, db, ad, client):  # noqa: ANN001
    token = ticket("max.mustermann")
    ad.set_disabled("max.mustermann", True)
    assert _negotiate(client, token).status_code == 401
    assert _last_failure(db) == "account_disabled"


def test_ntlm_and_garbage_are_rejected(kerberos, db, client_factory):  # noqa: ANN001
    ntlm = b"NTLMSSP\x00\x01\x00\x00\x00" + b"\x00" * 24
    assert _negotiate(client_factory(), ntlm).status_code == 401
    assert _last_failure(db) == "ntlm_not_allowed"
    assert _negotiate(client_factory(), b"\x60\x03\x06\x01\x00").status_code == 401
    assert _last_failure(db) == "invalid_ticket"


def test_ticket_for_other_service_is_rejected(kerberos, db, client):  # noqa: ANN001
    import gssapi

    # Ein Ticket für einen anderen Dienst (hier den LDAP-Dienst des DC) passt nicht zur Keytab.
    try:
        token = ticket("max.mustermann", host="test-ad.testad.vamireo.test")
    except gssapi.exceptions.GSSError:
        pytest.skip("KDC kennt den Vergleichsdienst nicht")
    assert _negotiate(client, token).status_code == 401
    assert _last_failure(db) == "invalid_ticket"


def test_foreign_realm_setting_rejects(kerberos, db, client):  # noqa: ANN001
    from app.services.kerberos import KerberosSettings, save_kerberos_settings

    token = ticket("max.mustermann")
    save_kerberos_settings(db, KerberosSettings(enabled=True, realm="ANDERE.DOMAENE", auto_login=True), None)
    db.commit()
    # Keytab passt nicht zum Realm → Windows-Anmeldung gilt als nicht eingerichtet.
    assert _negotiate(client, token).status_code == 404


def test_disabled_setting_hides_windows_login(kerberos, db, client):  # noqa: ANN001
    from app.services.kerberos import KerberosSettings, save_kerberos_settings

    assert client.get("/api/public/v1/branding").json()["windows_login"] is True
    save_kerberos_settings(db, KerberosSettings(enabled=False, realm=REALM), None)
    db.commit()
    assert client.get("/api/public/v1/branding").json()["windows_login"] is False
    assert _negotiate(client, b"x").status_code == 404


def test_admin_sees_keytab_status_without_secrets(kerberos, admin):  # noqa: ANN001
    r = admin.client.get("/api/internal/v1/admin/kerberos")
    assert r.status_code == 200
    body = r.json()
    assert body["active"] is True and body["problems"] == []
    principals = {e["principal"] for e in body["keytab_entries"]}
    assert f"HTTP/{SPN_HOST}@{REALM}" in principals
    assert all(e["strong"] for e in body["keytab_entries"])
    assert "key" not in str(body).lower().replace("keytab", "")


def test_admin_saves_settings_with_version_check(kerberos, db, admin):  # noqa: ANN001
    cur = admin.client.get("/api/internal/v1/admin/kerberos").json()
    r = admin.client.put(
        "/api/internal/v1/admin/kerberos",
        json={"enabled": True, "realm": "testad.vamireo.test", "auto_login": False, "version": cur["version"]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["realm"] == REALM and r.json()["auto_login"] is False
    stale = admin.client.put(
        "/api/internal/v1/admin/kerberos",
        json={"enabled": False, "realm": REALM, "auto_login": True, "version": cur["version"]},
    )
    assert stale.status_code == 409


def test_domain_account_cannot_use_admin_api(kerberos, db, client):  # noqa: ANN001
    assert _negotiate(client, ticket("max.mustermann")).status_code == 200
    assert client.get("/api/internal/v1/admin/kerberos").status_code == 403


def test_password_login_still_works_alongside(kerberos, client):  # noqa: ANN001
    s = login(client, "max.mustermann", USER_PASSWORD, account_type="ldap")
    assert s.me["user"]["username"] == "max.mustermann"
