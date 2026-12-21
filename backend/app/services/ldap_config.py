"""LDAP-Konfiguration: Laden, Validieren, Speichern. Änderungen wirken ohne Neustart (AT-54)."""

import uuid

from cryptography import x509
from sqlalchemy.orm import Session

from app.authn.directory import Directory, DirectoryError, DirectorySettings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.errors import bad_request
from app.models import LdapConfig

_CTX = "ldap.bind_password"


def get_config(db: Session) -> LdapConfig:
    cfg = db.get(LdapConfig, 1)
    if cfg is None:
        cfg = LdapConfig(id=1)
        db.add(cfg)
        db.flush()
    return cfg


def validate_ca_pem(pem: str) -> list[dict]:
    """Prüft PEM-Zertifikate und liefert eine kurze Übersicht (Subjekt, Gültigkeit)."""
    if not pem.strip():
        return []
    try:
        certs = x509.load_pem_x509_certificates(pem.encode())
    except ValueError as exc:
        raise bad_request(
            "Die CA-Zertifikate sind kein gültiges PEM.", {"ca_certificates_pem": "Ungültiges PEM"}
        ) from exc
    return [{"subject": c.subject.rfc4514_string(), "not_after": c.not_valid_after_utc.isoformat()} for c in certs]


def set_bind_password(cfg: LdapConfig, password: str | None) -> None:
    cfg.bind_password_enc = encrypt_secret(password, _CTX) if password else None


def to_settings(cfg: LdapConfig, timeout_override: int | None = None) -> DirectorySettings:
    return DirectorySettings(
        hosts=tuple(h.strip() for h in cfg.server_hosts if h.strip()),
        port=cfg.port,
        security=cfg.security,
        base_dn=cfg.base_dn,
        bind_dn=cfg.bind_dn,
        bind_password=decrypt_secret(cfg.bind_password_enc, _CTX) if cfg.bind_password_enc else "",
        user_filter=cfg.user_filter,
        access_group_dn=cfg.access_group_dn,
        nested_groups=cfg.nested_groups,
        mode=cfg.mode,
        active_filter=cfg.active_filter,
        attr_username=cfg.attr_username,
        attr_directory_id=cfg.attr_directory_id,
        attr_first_name=cfg.attr_first_name,
        attr_last_name=cfg.attr_last_name,
        attr_email=cfg.attr_email,
        ca_certificates_pem=cfg.ca_certificates_pem,
        timeout=min(cfg.timeout_seconds, timeout_override) if timeout_override else cfg.timeout_seconds,
    )


def directory(db: Session, timeout_override: int | None = None) -> Directory:
    cfg = get_config(db)
    if not cfg.enabled:
        raise DirectoryError("ldap_disabled", "Die LDAP-Anmeldung ist deaktiviert.")
    return Directory(to_settings(cfg, timeout_override))


def directory_for_test(cfg: LdapConfig) -> Directory:
    """Verzeichnis für Verbindungstests – unabhängig davon, ob die Anmeldung bereits aktiviert ist."""
    return Directory(to_settings(cfg))


__all__ = ["get_config", "validate_ca_pem", "set_bind_password", "directory", "directory_for_test", "uuid"]
