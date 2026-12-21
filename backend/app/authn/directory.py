"""Zugriff auf LDAP/Active Directory (AUTH-01).

Grundsätze:
- Ausschließlich verschlüsselte Verbindungen (LDAPS oder STARTTLS) mit Zertifikats- und Hostnamenprüfung.
  Eine Option zum Abschalten der Prüfung existiert nicht.
- Es wird nur gelesen. Passwörter werden nur für den Bind verwendet und nie gespeichert oder protokolliert.
- Die Mitgliedschaft in genau einer Zugangsgruppe ist Voraussetzung für die Anmeldung.
"""

from __future__ import annotations

import logging
import ssl
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from ldap3 import BASE, NONE, SIMPLE, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_bytes, escape_filter_chars

log = logging.getLogger("app.directory")

_AD_DISABLED = 0x2
_AD_NEVER_EXPIRES = {0, 0x7FFFFFFFFFFFFFFF}
_MATCHING_RULE_IN_CHAIN = "1.2.840.113556.1.4.1941"
# AD-Unterfehlercodes einer fehlgeschlagenen Bind-Operation ("data 52e" …)
_AD_BIND_CODES = {
    "52e": "invalid_credentials",
    "525": "user_not_found",
    "530": "logon_time_restricted",
    "531": "workstation_restricted",
    "532": "password_expired",
    "533": "account_disabled",
    "701": "account_expired",
    "773": "password_must_change",
    "775": "account_locked",
}


class DirectoryError(Exception):
    """Fachliche Ablehnung oder Konfigurationsfehler. `code` ist ein stabiler Grundschlüssel fürs Audit."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class DirectoryUnavailable(DirectoryError):
    """Verzeichnis nicht erreichbar bzw. Berechtigung nicht verifizierbar (Netzwerk, TLS, Dienstkonto)."""


class AuthRejected(DirectoryError):
    """Anmeldung abgewiesen (falsches Passwort, Konto deaktiviert, Gruppe fehlt …)."""


@dataclass(frozen=True)
class DirectorySettings:
    hosts: tuple[str, ...]
    port: int
    security: str  # ldaps | starttls
    base_dn: str
    bind_dn: str
    bind_password: str
    user_filter: str
    access_group_dn: str
    nested_groups: bool
    mode: str  # active_directory | generic
    active_filter: str | None
    attr_username: str
    attr_directory_id: str
    attr_first_name: str
    attr_last_name: str
    attr_email: str
    ca_certificates_pem: str
    timeout: int


@dataclass(frozen=True)
class DirectoryUser:
    dn: str
    directory_id: str
    username: str
    first_name: str
    last_name: str
    email: str | None


@dataclass(frozen=True)
class RevalidationResult:
    status: str  # ok | not_found | account_disabled | account_expired | not_in_group
    user: DirectoryUser | None = None


def _filetime_to_datetime(value: int) -> datetime:
    return datetime(1601, 1, 1, tzinfo=UTC) + timedelta(microseconds=value // 10)


class Directory:
    def __init__(self, cfg: DirectorySettings) -> None:
        if not cfg.hosts:
            raise DirectoryError("not_configured", "Kein LDAP-Server konfiguriert.")
        if cfg.security not in ("ldaps", "starttls"):
            raise DirectoryError("insecure_config", "Nur LDAPS oder STARTTLS sind zulässig.")
        if cfg.nested_groups and cfg.mode != "active_directory":
            raise DirectoryError("invalid_config", "Verschachtelte Gruppen werden nur im AD-Modus unterstützt.")
        self.cfg = cfg

    # ------------------------------------------------------------------ Verbindung
    def _tls(self, host: str) -> Tls:
        return Tls(
            validate=ssl.CERT_REQUIRED,
            version=ssl.PROTOCOL_TLS_CLIENT,
            ssl_options=[ssl.OP_NO_TLSv1, ssl.OP_NO_TLSv1_1],
            ca_certs_data=self.cfg.ca_certificates_pem or None,
            sni=host,
        )

    def _open(self, user: str | None, password: str | None) -> tuple[Connection, bool]:
        """Öffnet eine TLS-Verbindung zum ersten erreichbaren Server und führt einen Simple Bind aus."""
        last_error: DirectoryUnavailable | None = None
        for host in self.cfg.hosts:
            server = Server(
                host,
                port=self.cfg.port,
                use_ssl=self.cfg.security == "ldaps",
                tls=self._tls(host),
                get_info=NONE,
                connect_timeout=self.cfg.timeout,
            )
            conn = Connection(
                server,
                user=user,
                password=password,
                authentication=SIMPLE,
                auto_bind=False,
                read_only=True,
                receive_timeout=self.cfg.timeout,
                raise_exceptions=False,
            )
            try:
                conn.open()
                if self.cfg.security == "starttls" and not conn.start_tls():
                    raise DirectoryUnavailable("starttls_failed", f"STARTTLS auf {host} fehlgeschlagen")
                return conn, conn.bind()
            except DirectoryUnavailable as exc:
                last_error = exc
            except LDAPException as exc:
                text = str(exc)
                code = (
                    "certificate_error"
                    if ("certificate" in text.lower() or "CERTIFICATE" in text)
                    else "directory_unavailable"
                )
                last_error = DirectoryUnavailable(code, f"{host}: {type(exc).__name__}")
            except OSError as exc:
                last_error = DirectoryUnavailable("directory_unavailable", f"{host}: {type(exc).__name__}")
            try:
                conn.unbind()
            except Exception:  # noqa: BLE001, S110 – Aufräumen darf nie selbst fehlschlagen
                pass
        assert last_error is not None
        raise last_error

    def _service(self) -> Connection:
        if not self.cfg.bind_dn or not self.cfg.bind_password:
            raise DirectoryUnavailable("service_bind_missing", "Bind-DN oder Bind-Passwort fehlt.")
        conn, ok = self._open(self.cfg.bind_dn, self.cfg.bind_password)
        if not ok:
            conn.unbind()
            raise DirectoryUnavailable("service_bind_failed", "Anmeldung des Dienstkontos fehlgeschlagen.")
        return conn

    # ------------------------------------------------------------------ Hilfsfunktionen
    def _attributes(self) -> list[str]:
        attrs = {
            self.cfg.attr_username,
            self.cfg.attr_directory_id,
            self.cfg.attr_first_name,
            self.cfg.attr_last_name,
            self.cfg.attr_email,
        }
        if self.cfg.mode == "active_directory":
            attrs |= {"userAccountControl", "accountExpires"}
        return sorted(attrs)

    def _search_one(self, conn: Connection, flt: str) -> object | None:
        ok = conn.search(self.cfg.base_dn, flt, search_scope=SUBTREE, attributes=self._attributes(), size_limit=2)
        if not ok and conn.result.get("result") not in (0, 4):
            if conn.result.get("result") in (32,):  # noSuchObject: Base-DN falsch
                raise DirectoryUnavailable("base_dn_invalid", "Base-DN nicht gefunden.")
            if conn.closed or conn.result.get("result") is None:
                raise DirectoryUnavailable("directory_unavailable", "Suche fehlgeschlagen.")
        entries = [e for e in conn.entries]
        if len(entries) > 1:
            raise AuthRejected("ambiguous_user", "Mehrere Verzeichniseinträge passen auf den Benutzernamen.")
        return entries[0] if entries else None

    def _value(self, entry, attr: str) -> str:  # noqa: ANN001
        if attr not in entry.entry_attributes:
            return ""
        values = entry[attr].values
        return str(values[0]) if values else ""

    def _directory_id(self, entry) -> str:  # noqa: ANN001
        attr = self.cfg.attr_directory_id
        if attr not in entry.entry_attributes or not entry[attr].raw_values:
            raise AuthRejected("missing_directory_id", f"Attribut {attr} fehlt.")
        raw = entry[attr].raw_values[0]
        if attr.lower() == "objectguid":
            return str(uuid.UUID(bytes_le=raw))
        return raw.decode() if isinstance(raw, bytes) else str(raw)

    def _to_user(self, entry) -> DirectoryUser:  # noqa: ANN001
        return DirectoryUser(
            dn=entry.entry_dn,
            directory_id=self._directory_id(entry),
            username=self._value(entry, self.cfg.attr_username),
            first_name=self._value(entry, self.cfg.attr_first_name),
            last_name=self._value(entry, self.cfg.attr_last_name),
            email=self._value(entry, self.cfg.attr_email) or None,
        )

    def _account_status(self, conn: Connection, entry) -> str:  # noqa: ANN001
        if self.cfg.mode == "active_directory":
            uac_raw = entry["userAccountControl"].raw_values if "userAccountControl" in entry.entry_attributes else []
            if uac_raw and int(uac_raw[0]) & _AD_DISABLED:
                return "account_disabled"
            exp_raw = entry["accountExpires"].raw_values if "accountExpires" in entry.entry_attributes else []
            if exp_raw:
                exp = int(exp_raw[0])
                if exp not in _AD_NEVER_EXPIRES and _filetime_to_datetime(exp) <= datetime.now(UTC):
                    return "account_expired"
            return "ok"
        if self.cfg.active_filter:
            conn.search(entry.entry_dn, self.cfg.active_filter, search_scope=BASE, attributes=[])
            if not conn.entries:
                return "account_disabled"
        return "ok"

    def _in_group(self, conn: Connection, user_dn: str) -> bool:
        group = self.cfg.access_group_dn
        if not group:
            raise DirectoryUnavailable("group_missing", "Keine Zugangsgruppe konfiguriert.")
        if self.cfg.nested_groups:
            flt = f"(memberOf:{_MATCHING_RULE_IN_CHAIN}:={escape_filter_chars(group)})"
            conn.search(user_dn, flt, search_scope=BASE, attributes=[])
        else:
            dn = escape_filter_chars(user_dn)
            conn.search(group, f"(|(member={dn})(uniqueMember={dn}))", search_scope=BASE, attributes=[])
            if conn.result.get("result") == 32:
                raise DirectoryUnavailable("group_not_found", "Zugangsgruppe nicht gefunden.")
        return bool(conn.entries)

    def _user_filter(self, attr: str, value_filter: str) -> str:
        base = self.cfg.user_filter.strip() or "(objectClass=*)"
        if not base.startswith("("):
            base = f"({base})"
        return f"(&{base}({attr}={value_filter}))"

    # ------------------------------------------------------------------ Öffentliche Operationen
    def test_connection(self) -> dict:
        conn = self._service()
        try:
            ok = conn.search(self.cfg.base_dn, "(objectClass=*)", search_scope=BASE, attributes=[])
            tls_version = conn.socket.version() if hasattr(conn.socket, "version") else None
            return {"base_dn_found": bool(ok and conn.entries), "tls_version": tls_version, "server": conn.server.host}
        finally:
            conn.unbind()

    def lookup(self, username: str) -> tuple[DirectoryUser, str, bool]:
        """Sucht einen Benutzer (ohne Passwort). Rückgabe: Benutzer, Kontostatus, Gruppenmitgliedschaft."""
        conn = self._service()
        try:
            entry = self._search_one(conn, self._user_filter(self.cfg.attr_username, escape_filter_chars(username)))
            if entry is None:
                raise AuthRejected("user_not_found")
            user = self._to_user(entry)
            return user, self._account_status(conn, entry), self._in_group(conn, user.dn)
        finally:
            conn.unbind()

    def authenticate(self, username: str, password: str) -> DirectoryUser:
        if not username or not password:
            # Ein Simple Bind mit leerem Passwort wäre ein anonymer Bind und würde "erfolgreich" sein.
            raise AuthRejected("invalid_credentials")
        conn = self._service()
        try:
            entry = self._search_one(conn, self._user_filter(self.cfg.attr_username, escape_filter_chars(username)))
            if entry is None:
                raise AuthRejected("user_not_found")
            status = self._account_status(conn, entry)
            if status != "ok":
                raise AuthRejected(status)
            user = self._to_user(entry)
            user_conn, ok = self._open(user.dn, password)
            try:
                if not ok:
                    message = str(user_conn.result.get("message", ""))
                    code = next((v for k, v in _AD_BIND_CODES.items() if f"data {k}" in message), "invalid_credentials")
                    raise AuthRejected(code)
            finally:
                user_conn.unbind()
            if not self._in_group(conn, user.dn):
                raise AuthRejected("not_in_group")
            return user
        finally:
            conn.unbind()

    def revalidate(self, directory_id: str) -> RevalidationResult:
        conn = self._service()
        try:
            attr = self.cfg.attr_directory_id
            if attr.lower() == "objectguid":
                value = escape_bytes(uuid.UUID(directory_id).bytes_le)
            else:
                value = escape_filter_chars(directory_id)
            entry = self._search_one(conn, self._user_filter(attr, value))
            if entry is None:
                return RevalidationResult("not_found")
            user = self._to_user(entry)
            status = self._account_status(conn, entry)
            if status != "ok":
                return RevalidationResult(status, user)
            if not self._in_group(conn, user.dn):
                return RevalidationResult("not_in_group", user)
            return RevalidationResult("ok", user)
        finally:
            conn.unbind()
