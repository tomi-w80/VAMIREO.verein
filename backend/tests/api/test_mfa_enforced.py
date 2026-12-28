"""Zwei-Faktor-Anmeldung je Konto verlangen (OE-34, Version 0.6.4)."""

import pyotp
from sqlalchemy import select

from app.models import AuditEntry
from tests.conftest import PASSWORD, login, make_role, make_user, totp_now

API = "/api/internal/v1/admin"
AUTH = "/api/internal/v1/auth"


def _enforce(admin, user_id, value: bool) -> dict:  # noqa: ANN001
    detail = admin.client.get(f"{API}/users/{user_id}").json()
    r = admin.client.patch(f"{API}/users/{user_id}", json={"version": detail["version"], "mfa_enforced": value})
    assert r.status_code == 200, r.text
    return r.json()


def test_enforced_account_must_set_up_second_factor(db, admin, client_factory):
    make_role(db, "mitglieder", ["members.read"])
    user = make_user(db, "kasse.person", roles=["mitglieder"])
    running = login(client_factory(), "kasse.person")
    assert running.me["session_stage"] == "full"
    assert running.me["user"]["mfa_mandatory"] is False

    detail = _enforce(admin, user.id, True)
    assert detail["mfa_enforced"] is True and detail["mfa_mandatory"] is True
    # Die laufende Anmeldung ohne zweiten Faktor endet sofort.
    assert running.client.get(f"{AUTH}/me").status_code == 401
    entry = db.execute(
        select(AuditEntry).where(AuditEntry.action == "user.updated", AuditEntry.object_id == str(user.id))
    ).scalar_one()
    assert entry.details["mfa_enforced"] is True

    s = login(client_factory(), "kasse.person")
    assert s.me["session_stage"] == "mfa_setup_required"
    assert s.client.get("/api/internal/v1/members").json()["code"] == "mfa_setup_required"
    secret = s.client.post(f"{AUTH}/mfa/setup").json()["secret"]
    r = s.client.post(f"{AUTH}/mfa/enable", json={"code": pyotp.TOTP(secret).now()})
    assert r.status_code == 200, r.text
    assert s.client.get("/api/internal/v1/members").status_code == 200
    me = s.client.get(f"{AUTH}/me").json()
    assert me["user"]["mfa_enabled"] is True and me["user"]["mfa_mandatory"] is True

    # Ab jetzt verlangt jede Anmeldung den Code.
    again = login(client_factory(), "kasse.person")
    assert again.me["session_stage"] == "mfa_required"
    # Selbst abschalten geht nicht, solange die Administration ihn verlangt.
    r = s.client.post(f"{AUTH}/mfa/disable", json={"code": pyotp.TOTP(secret).now()})
    assert r.status_code == 400 and "vorgeschrieben" in r.json()["message"]


def test_lifting_requirement_restores_previous_behaviour(db, admin, client_factory):
    user = make_user(db, "frei.person", mfa=True)
    _enforce(admin, user.id, True)
    detail = _enforce(admin, user.id, False)
    assert detail["mfa_enforced"] is False and detail["mfa_mandatory"] is False
    s = login(client_factory(), "frei.person", totp_secret=user.totp_secret_for_tests)
    assert s.me["session_stage"] == "full"
    r = s.client.post(f"{AUTH}/mfa/disable", json={"code": totp_now(user.totp_secret_for_tests, 1)})
    assert r.status_code == 200, r.text
    assert login(client_factory(), "frei.person").me["session_stage"] == "full"


def test_enforcing_with_existing_second_factor_keeps_sessions(db, admin, client_factory):
    user = make_user(db, "hat.faktor", mfa=True)
    s = login(client_factory(), "hat.faktor", totp_secret=user.totp_secret_for_tests)
    _enforce(admin, user.id, True)
    assert s.client.get(f"{AUTH}/me").status_code == 200


def test_reset_of_enforced_account_requires_new_setup(db, admin, client_factory):
    user = make_user(db, "zurueck.person", mfa=True)
    _enforce(admin, user.id, True)
    assert admin.client.post(f"{API}/users/{user.id}/mfa-reset").status_code == 200
    assert login(client_factory(), "zurueck.person").me["session_stage"] == "mfa_setup_required"


def test_domain_account_can_be_enforced(db, admin):
    user = make_user(db, "domaene.person", account_type="ldap")
    detail = _enforce(admin, user.id, True)
    assert detail["mfa_enforced"] is True and detail["account_type"] == "ldap"
    listed = {u["username"]: u for u in admin.client.get(f"{API}/users").json()}
    assert listed["domaene.person"]["mfa_enforced"] is True


def test_only_user_managers_can_enforce(db, admin, client_factory):
    target = make_user(db, "ziel.person")
    make_role(db, "sysleser", ["system.users.read"])
    reader = make_user(db, "sys.leser", roles=["sysleser"], mfa=True)
    s = login(client_factory(), "sys.leser", totp_secret=reader.totp_secret_for_tests)
    version = s.client.get(f"{API}/users/{target.id}").json()["version"]
    r = s.client.patch(f"{API}/users/{target.id}", json={"version": version, "mfa_enforced": True})
    assert r.status_code == 403
    make_role(db, "fach", ["members.read"])
    make_user(db, "fach.person", roles=["fach"])
    f = login(client_factory(), "fach.person", PASSWORD)
    r = f.client.patch(f"{API}/users/{target.id}", json={"version": version, "mfa_enforced": True})
    assert r.status_code == 403
    assert admin.client.get(f"{API}/users/{target.id}").json()["mfa_enforced"] is False


def test_admin_accounts_are_always_mandatory(db, admin):
    detail = admin.client.get(f"{API}/users/{admin.user.id}").json()
    assert detail["mfa_enforced"] is False and detail["mfa_mandatory"] is True
    assert admin.me["user"]["mfa_mandatory"] is True
