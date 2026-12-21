"""Integrationstests gegen den Samba-AD-Testcontainer (Simulation, kein Kunden-AD).

Start:  deploy/test-ad/gen-certs.sh && docker compose -f compose.test.yaml up -d test-ad
Umgebungsvariablen (optional): VEREIN_TEST_LDAP_HOST (localhost), VEREIN_TEST_LDAP_PORT (16636),
VEREIN_TEST_LDAP_CA (deploy/test-ad/certs/ca.crt).

Alle Konten im Test-AD sind fiktiv. Ist der Container nicht erreichbar, werden die Tests als
übersprungen gemeldet – nie als bestanden.
"""

import os
import socket
import ssl
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
HOST = os.environ.get("VEREIN_TEST_LDAP_HOST", "localhost")
PORT = int(os.environ.get("VEREIN_TEST_LDAP_PORT", "16636"))
CA = Path(os.environ.get("VEREIN_TEST_LDAP_CA", ROOT / "deploy/test-ad/certs/ca.crt"))
FOREIGN_CA = CA.with_name("foreign-ca.crt")

DOMAIN_DN = "DC=testad,DC=vamireo,DC=test"
GROUP_DN = f"CN=VAMIREO-verein,CN=Users,{DOMAIN_DN}"
OTHER_GROUP_DN = f"CN=Andere-Anwendung,CN=Users,{DOMAIN_DN}"
USER_OU = f"OU=Mitarbeitende,{DOMAIN_DN}"
SERVICE_BIND = "svc-verein@testad.vamireo.test"
ADMIN_BIND = "Administrator@testad.vamireo.test"
ADMIN_PASSWORD = "Admin-Test-2026!"  # noqa: S105 – fiktives Testkonto im Wegwerf-Container
USER_PASSWORD = "Test-Passwort-2026!"  # noqa: S105

pytestmark = pytest.mark.ldap


def _reachable() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=2):
            return CA.is_file()
    except OSError:
        return False


@pytest.fixture(scope="session")
def ldap_available() -> None:
    if not _reachable():
        message = f"Test-AD unter {HOST}:{PORT} nicht erreichbar oder CA fehlt – LDAP-Tests nicht ausgeführt"
        # In der CI ist das Test-AD Pflicht: Überspringen würde fehlende Nachweise verdecken.
        if os.environ.get("VEREIN_TEST_REQUIRE_LDAP") == "1":
            pytest.fail(message)
        pytest.skip(message)


@pytest.fixture
def ldap_config(db, ldap_available):  # noqa: ANN001, ANN201
    """Konfiguriert die Anwendung für das Test-AD (wie über die Administrationsoberfläche)."""
    from app.services.ldap_config import get_config, set_bind_password

    cfg = get_config(db)
    cfg.enabled = True
    cfg.mode = "active_directory"
    cfg.server_hosts = [HOST]
    cfg.port = PORT
    cfg.security = "ldaps"
    cfg.base_dn = DOMAIN_DN
    cfg.bind_dn = SERVICE_BIND
    set_bind_password(cfg, USER_PASSWORD)
    cfg.access_group_dn = GROUP_DN
    cfg.nested_groups = True
    cfg.ca_certificates_pem = CA.read_text()
    cfg.revalidate_interval_seconds = 60
    cfg.timeout_seconds = 3
    db.commit()
    return cfg


class AdAdmin:
    """Änderungen im Test-AD mit automatischer Rücknahme nach dem Test."""

    def __init__(self) -> None:
        import ldap3

        tls = ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=str(CA))
        server = ldap3.Server(HOST, port=PORT, use_ssl=True, tls=tls, connect_timeout=3)
        self.conn = ldap3.Connection(server, ADMIN_BIND, ADMIN_PASSWORD, auto_bind=True, raise_exceptions=True)
        self._undo: list = []

    def dn(self, sam: str) -> str:
        self.conn.search(DOMAIN_DN, f"(sAMAccountName={sam})", attributes=["distinguishedName"])
        return self.conn.entries[0].entry_dn

    def remove_from_group(self, sam: str, group_dn: str = GROUP_DN) -> None:
        import ldap3

        dn = self.dn(sam)
        self.conn.modify(group_dn, {"member": [(ldap3.MODIFY_DELETE, [dn])]})
        self._undo.append(lambda: self.conn.modify(group_dn, {"member": [(ldap3.MODIFY_ADD, [dn])]}))

    def set_disabled(self, sam: str, disabled: bool) -> None:
        import ldap3

        dn = self.dn(sam)
        self.conn.search(dn, "(objectClass=*)", search_scope=ldap3.BASE, attributes=["userAccountControl"])
        old = int(self.conn.entries[0].userAccountControl.value)
        new = old | 2 if disabled else old & ~2
        self.conn.modify(dn, {"userAccountControl": [(ldap3.MODIFY_REPLACE, [str(new)])]})
        self._undo.append(lambda: self.conn.modify(dn, {"userAccountControl": [(ldap3.MODIFY_REPLACE, [str(old)])]}))

    def set_attr(self, sam: str, attr: str, value: str) -> None:
        import ldap3

        dn = self.dn(sam)
        self.conn.search(dn, "(objectClass=*)", search_scope=ldap3.BASE, attributes=[attr])
        old = self.conn.entries[0][attr].value
        self.conn.modify(dn, {attr: [(ldap3.MODIFY_REPLACE, [value])]})
        self._undo.append(lambda: self.conn.modify(dn, {attr: [(ldap3.MODIFY_REPLACE, [old])]}))

    def restore(self) -> None:
        for fn in reversed(self._undo):
            fn()
        self.conn.unbind()


@pytest.fixture
def ad(ldap_available):  # noqa: ANN001, ANN201
    a = AdAdmin()
    yield a
    a.restore()
