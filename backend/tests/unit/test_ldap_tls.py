"""Zertifikatsprüfung des LDAP-Clients gegen einen lokalen TLS-Server (ohne Verzeichnisdienst).

Ergänzt die Tests gegen das Test-AD (fremde CA, falscher Hostname) um den Fall eines abgelaufenen
Serverzertifikats (AT-56). Der lokale Server spricht kein LDAP: Mit gültigem Zertifikat scheitert die
Verbindung erst nach dem TLS-Handshake – das grenzt den Zertifikatsfehler eindeutig ab.
"""

import socket
import ssl
import threading
from pathlib import Path

import pytest

from app.authn.directory import Directory, DirectorySettings, DirectoryUnavailable
from tests.smtp_server import make_ca_and_cert


class _TlsServer:
    """Nimmt TLS-Verbindungen an und schließt sie nach dem Handshake wieder."""

    def __init__(self, cert: Path, key: Path) -> None:
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(cert, key)
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        self.sock.settimeout(0.2)
        while not self._stop:
            try:
                raw, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                with self.ctx.wrap_socket(raw, server_side=True) as tls:
                    tls.recv(1024)
            except (ssl.SSLError, OSError):
                pass
            finally:
                raw.close()

    def close(self) -> None:
        self._stop = True
        self.sock.close()
        self.thread.join(timeout=2)


def _directory(ca_pem: str, port: int) -> Directory:
    return Directory(
        DirectorySettings(
            hosts=("localhost",),
            port=port,
            security="ldaps",
            base_dn="DC=example,DC=test",
            bind_dn="svc@example.test",
            bind_password="nur-test",  # noqa: S106 – fiktiv, kein echter Server
            user_filter="(sAMAccountName={username})",
            access_group_dn="CN=Gruppe,DC=example,DC=test",
            nested_groups=False,
            mode="active_directory",
            active_filter=None,
            attr_username="sAMAccountName",
            attr_directory_id="objectGUID",
            attr_first_name="givenName",
            attr_last_name="sn",
            attr_email="mail",
            ca_certificates_pem=ca_pem,
            timeout=3,
        )
    )


@pytest.mark.at("AT-56")
def test_expired_server_certificate_is_rejected(tmp_path: Path) -> None:
    ca_pem, cert, key = make_ca_and_cert(tmp_path, "localhost", expired=True)
    server = _TlsServer(cert, key)
    try:
        with pytest.raises(DirectoryUnavailable) as exc:
            _directory(ca_pem, server.port).test_connection()
        assert exc.value.code == "certificate_error"
    finally:
        server.close()


def test_valid_certificate_passes_tls_and_fails_later(tmp_path: Path) -> None:
    """Gegenprobe: Mit gültigem Zertifikat ist der Fehler kein Zertifikatsfehler."""
    ca_pem, cert, key = make_ca_and_cert(tmp_path, "localhost")
    server = _TlsServer(cert, key)
    try:
        with pytest.raises(DirectoryUnavailable) as exc:
            _directory(ca_pem, server.port).test_connection()
        assert exc.value.code != "certificate_error"
    finally:
        server.close()
