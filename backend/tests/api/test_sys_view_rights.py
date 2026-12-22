"""Getrennte Rechte „ansehen“ und „ändern“ je Sys-Seite (TA-S02, Entscheidung OE-12)."""

import uuid

import pytest

from tests.conftest import login, make_role, make_user

API = "/api/internal/v1/admin"
READ_RIGHTS = [
    "system.users.read",
    "system.roles.read",
    "system.org.read",
    "system.ldap.read",
    "system.smtp.read",
    "system.settings.read",
    "system.association.read",
    "config.templates.read",
]
VIEW_PAGES = [
    "/users",
    "/permissions",
    "/roles",
    "/organization",
    "/letterhead",
    "/ldap",
    "/kerberos",
    "/smtp",
    "/smtp/messages",
    "/settings",
    "/association",
    "/email-templates",
    "/user-options",
]
_ID = str(uuid.uuid4())
WRITES = [
    ("post", "/users"),
    ("patch", f"/users/{_ID}"),
    ("post", f"/users/{_ID}/password-reset"),
    ("post", f"/users/{_ID}/mfa-reset"),
    ("post", f"/users/{_ID}/roles"),
    ("delete", f"/users/{_ID}/roles/{_ID}"),
    ("post", "/roles"),
    ("patch", f"/roles/{_ID}"),
    ("delete", f"/roles/{_ID}"),
    ("put", "/organization"),
    ("put", "/organization/logo"),
    ("delete", "/organization/logo"),
    ("put", "/letterhead"),
    ("delete", "/letterhead"),
    ("put", "/letterhead/layout"),
    ("put", "/ldap"),
    ("post", "/ldap/test-connection"),
    ("post", "/ldap/test-user"),
    ("put", "/kerberos"),
    ("put", "/smtp"),
    ("post", "/smtp/test"),
    ("post", f"/smtp/messages/{_ID}/requeue"),
    ("put", "/settings"),
    ("put", "/association/custom-fields/1"),
    ("put", "/association/number-range"),
    ("put", "/association/document-numbers"),
    ("put", f"/email-templates/{_ID}"),
]


@pytest.fixture
def viewer(db, client_factory):  # noqa: ANN001, ANN201
    make_role(db, "sys_lesen", READ_RIGHTS)
    user = make_user(db, "nur.lesen", roles=["sys_lesen"], mfa=True)
    s = login(client_factory(), "nur.lesen", totp_secret=user.totp_secret_for_tests)
    assert s.me["session_stage"] == "full"
    return s


@pytest.mark.parametrize("path", VIEW_PAGES)
def test_read_right_allows_viewing(viewer, path):  # noqa: ANN001
    r = viewer.client.get(f"{API}{path}")
    assert r.status_code == 200, (path, r.status_code, r.text[:200])


@pytest.mark.parametrize(("method", "path"), WRITES)
def test_read_right_does_not_allow_changes(viewer, method, path):  # noqa: ANN001
    r = getattr(viewer.client, method)(f"{API}{path}", **({} if method == "delete" else {"json": {}}))
    assert r.status_code == 403, (method, path, r.status_code, r.text[:200])


def test_read_right_allows_template_preview_without_saving(db, viewer):  # noqa: ANN001
    templates = viewer.client.get(f"{API}/email-templates").json()
    first = templates["templates"][0]
    r = viewer.client.post(
        f"{API}/email-templates/{first['id']}/preview",
        json={"subject": first["subject"], "body_text": first["body_text"]},
    )
    assert r.status_code == 200, r.text


def test_manage_right_includes_viewing(db, client_factory):  # noqa: ANN001
    make_role(db, "org_aendern", ["system.org.manage"])
    user = make_user(db, "org.aendern", roles=["org_aendern"], mfa=True)
    s = login(client_factory(), "org.aendern", totp_secret=user.totp_secret_for_tests)
    assert s.client.get(f"{API}/organization").status_code == 200
    assert s.client.get(f"{API}/users").status_code == 403


def test_read_rights_are_admin_rights_and_in_admin_role():
    from app.authz.permissions import BY_KEY, DEFAULT_ROLES, admin_permissions

    admin_role = next(r for r in DEFAULT_ROLES if r.key == "administrator")
    for key in READ_RIGHTS:
        assert key in BY_KEY
        assert key in admin_role.permissions
    assert admin_permissions(set(READ_RIGHTS)) == {k for k in READ_RIGHTS if k.startswith("system.")}
