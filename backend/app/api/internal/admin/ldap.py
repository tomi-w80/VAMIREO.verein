"""LDAP-/AD-Konfiguration und Tests (AUTH-01 §5.1). Änderungen wirken ohne Neustart."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authn.directory import AuthRejected, DirectoryError, DirectoryUnavailable
from app.authz.principal import Principal
from app.core.errors import conflict
from app.db.session import get_db
from app.models import LdapConfig
from app.schemas.admin import LdapConfigIn, LdapConfigOut, LdapTestResult, LdapTestUser
from app.services import audit
from app.services.ldap_config import directory_for_test, get_config, set_bind_password, validate_ca_pem

router = APIRouter(prefix="/admin/ldap", tags=["Administration: LDAP"])
_ldap = require_system("system.ldap.manage")
_ldap_view = require_any_system("system.ldap.read", "system.ldap.manage")

_MESSAGES = {
    "certificate_error": "Das Serverzertifikat ist nicht vertrauenswürdig oder passt nicht zum Hostnamen.",
    "directory_unavailable": "Der Server ist nicht erreichbar.",
    "starttls_failed": "STARTTLS konnte nicht aufgebaut werden.",
    "service_bind_failed": "Das Dienstkonto (Bind-DN/Passwort) wurde abgewiesen.",
    "service_bind_missing": "Bind-DN oder Bind-Passwort fehlt.",
    "base_dn_invalid": "Der Base-DN wurde nicht gefunden.",
    "group_missing": "Es ist keine Zugangsgruppe konfiguriert.",
    "group_not_found": "Die Zugangsgruppe wurde nicht gefunden.",
    "user_not_found": "Der Benutzer wurde nicht gefunden (Suchfilter/Base-DN prüfen).",
    "ambiguous_user": "Mehrere Verzeichniseinträge passen auf den Benutzernamen.",
    "invalid_credentials": "Benutzername oder Passwort falsch.",
    "account_disabled": "Das Konto ist im Verzeichnis deaktiviert.",
    "account_expired": "Das Konto ist im Verzeichnis abgelaufen.",
    "account_locked": "Das Konto ist im Verzeichnis gesperrt.",
    "password_expired": "Das Passwort ist abgelaufen.",
    "not_in_group": "Der Benutzer ist nicht Mitglied der Zugangsgruppe.",
    "missing_directory_id": "Das Attribut für die stabile Verzeichnis-ID fehlt.",
    "not_configured": "Es ist kein Server konfiguriert.",
    "invalid_config": "Die Konfiguration ist ungültig.",
}


def _out(cfg: LdapConfig) -> LdapConfigOut:
    return LdapConfigOut(
        enabled=cfg.enabled,
        mode=cfg.mode,
        server_hosts=list(cfg.server_hosts),
        port=cfg.port,
        security=cfg.security,
        base_dn=cfg.base_dn,
        bind_dn=cfg.bind_dn,
        bind_password_set=cfg.bind_password_enc is not None,
        user_filter=cfg.user_filter,
        access_group_dn=cfg.access_group_dn,
        nested_groups=cfg.nested_groups,
        active_filter=cfg.active_filter,
        attr_username=cfg.attr_username,
        attr_directory_id=cfg.attr_directory_id,
        attr_first_name=cfg.attr_first_name,
        attr_last_name=cfg.attr_last_name,
        attr_email=cfg.attr_email,
        ca_certificates_pem=cfg.ca_certificates_pem,
        ca_certificates=validate_ca_pem(cfg.ca_certificates_pem),
        revalidate_interval_seconds=cfg.revalidate_interval_seconds,
        timeout_seconds=cfg.timeout_seconds,
        version=cfg.version,
        updated_at=cfg.updated_at,
    )


def _error(exc: DirectoryError) -> LdapTestResult:
    return LdapTestResult(
        success=False, message=_MESSAGES.get(exc.code, "Der Test ist fehlgeschlagen."), details={"code": exc.code}
    )


@router.get("", response_model=LdapConfigOut)
def get_ldap(_: Principal = Depends(_ldap_view), db: Session = Depends(get_db)) -> LdapConfigOut:
    cfg = get_config(db)
    db.commit()
    return _out(cfg)


@router.put("", response_model=LdapConfigOut)
def save_ldap(body: LdapConfigIn, actor: Principal = Depends(_ldap), db: Session = Depends(get_db)) -> LdapConfigOut:
    cfg = get_config(db)
    if cfg.version != body.version:
        raise conflict(extra={"current_version": cfg.version})
    validate_ca_pem(body.ca_certificates_pem)
    data = body.model_dump(exclude={"version", "bind_password"})
    data["server_hosts"] = [h.strip() for h in body.server_hosts if h.strip()]
    data["active_filter"] = (body.active_filter or "").strip() or None
    changed = sorted(k for k, v in data.items() if getattr(cfg, k) != v)
    for k, v in data.items():
        setattr(cfg, k, v)
    if body.bind_password is not None:
        set_bind_password(cfg, body.bind_password)
        changed.append("bind_password")
    cfg.updated_by = actor.user.id
    db.flush()
    # Geheimnisse erscheinen nie im Audit-Log, nur der Feldname.
    audit.record(
        db,
        "config.ldap.updated",
        actor.actor,
        object_type="config",
        object_id="ldap",
        details={"changed": changed, "enabled": cfg.enabled},
    )
    db.commit()
    return _out(cfg)


@router.post("/test-connection", response_model=LdapTestResult)
def test_connection(actor: Principal = Depends(_ldap), db: Session = Depends(get_db)) -> LdapTestResult:
    cfg = get_config(db)
    try:
        info = directory_for_test(cfg).test_connection()
        result = LdapTestResult(
            success=bool(info["base_dn_found"]),
            message="Verbindung erfolgreich (verschlüsselt, Zertifikat geprüft)."
            if info["base_dn_found"]
            else "Verbunden, aber der Base-DN wurde nicht gefunden.",
            details=info,
        )
    except DirectoryError as exc:
        result = _error(exc)
    audit.record(
        db,
        "config.ldap.tested",
        actor.actor,
        object_type="config",
        object_id="ldap",
        details={"test": "connection", "success": result.success, "code": result.details.get("code")},
    )
    db.commit()
    return result


@router.post("/test-user", response_model=LdapTestResult)
def test_user(body: LdapTestUser, actor: Principal = Depends(_ldap), db: Session = Depends(get_db)) -> LdapTestResult:
    """Ohne Passwort: Suche und Kontostatus. Mit Passwort: vollständige Anmeldung inklusive Gruppenprüfung."""
    cfg = get_config(db)
    try:
        d = directory_for_test(cfg)
        if body.password:
            user = d.authenticate(body.username, body.password)
            result = LdapTestResult(
                success=True,
                message="Anmeldung erfolgreich; Mitglied der Zugangsgruppe.",
                details={
                    "dn": user.dn,
                    "directory_id": user.directory_id,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                },
            )
        else:
            user, status, in_group = d.lookup(body.username)
            ok = status == "ok" and in_group
            msg = (
                "Benutzer gefunden, Konto aktiv, Mitglied der Zugangsgruppe."
                if ok
                else _MESSAGES.get(status if status != "ok" else "not_in_group", "Nicht zugelassen.")
            )
            result = LdapTestResult(
                success=ok,
                message=msg,
                details={
                    "dn": user.dn,
                    "directory_id": user.directory_id,
                    "account_status": status,
                    "in_access_group": in_group,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                },
            )
    except (AuthRejected, DirectoryUnavailable, DirectoryError) as exc:
        result = _error(exc)
    audit.record(
        db,
        "config.ldap.tested",
        actor.actor,
        object_type="config",
        object_id="ldap",
        details={
            "test": "user_auth" if body.password else "user_lookup",
            "success": result.success,
            "code": result.details.get("code"),
        },
    )
    db.commit()
    return result
