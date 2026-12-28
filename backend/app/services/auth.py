"""Anmeldung mit lokalem Konto oder Domänenkonto (AUTH-01). Kein automatischer Rückfall zwischen den Kontotypen."""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authn import kerberos, passwords, sessions
from app.authn.directory import AuthRejected, DirectoryError, DirectoryUnavailable, DirectoryUser
from app.authz.permissions import MFA_SENSITIVE_PREFIX
from app.authz.principal import load_grants
from app.core.config import get_settings
from app.core.crypto import hmac_hex
from app.core.errors import AppError
from app.core.time import utcnow
from app.models import LoginAttempt, User, UserSession
from app.services import audit
from app.services.kerberos import get_kerberos_settings, register_token
from app.services.ldap_config import directory
from app.services.ldap_sessions import sync_profile
from app.services.settings import get_system_settings

log = logging.getLogger("app.auth")

GENERIC_FAILURE = "Anmeldung fehlgeschlagen. Bitte prüfen Sie Benutzername, Passwort und Kontotyp."
_WINDOW = timedelta(minutes=15)


@dataclass
class LoginResult:
    token: str
    session: UserSession
    user: User


def _fail(
    db: Session,
    account_type: str,
    username: str,
    ip: str | None,
    reason: str,
    user: User | None = None,
    status: int = 401,
    message: str = GENERIC_FAILURE,
) -> AppError:
    db.add(
        LoginAttempt(
            username_hash=hmac_hex("login-username", username.lower()),
            ip_hash=hmac_hex("login-ip", ip) if ip else None,
            account_type=account_type,
            success=False,
            reason_code=reason,
        )
    )
    audit.record(
        db,
        "auth.login.failed",
        audit.Actor(user.id if user else None, ip),
        object_type="user",
        object_id=user.id if user else None,
        details={"account_type": account_type, "reason": reason},
    )
    db.commit()
    return AppError(status, "login_failed" if status == 401 else reason, message)


def _rate_limited(db: Session, account_type: str, username: str, ip: str | None) -> str | None:
    settings = get_system_settings(db)
    since = utcnow() - _WINDOW
    if ip:
        ip_failures = db.execute(
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.ip_hash == hmac_hex("login-ip", ip),
                LoginAttempt.success.is_(False),
                LoginAttempt.created_at >= since,
            )
        ).scalar_one()
        if ip_failures >= settings.login_rate_limit_per_ip:
            return "rate_limited_ip"
    if account_type == "ldap":
        user_failures = db.execute(
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.username_hash == hmac_hex("login-username", username.lower()),
                LoginAttempt.success.is_(False),
                LoginAttempt.created_at >= since,
            )
        ).scalar_one()
        if user_failures >= settings.local_lockout_threshold:
            return "rate_limited_user"
    return None


def mfa_mandatory(db: Session, user: User) -> bool:
    """Zwei-Faktor-Anmeldung vorgeschrieben: bei Administrationsrechten immer (TA-P03), sonst je Konto (OE-34)."""
    if user.mfa_enforced:
        return True
    perms = {p for g in load_grants(db, user.id) for p in g.permissions}
    return any(p.startswith(MFA_SENSITIVE_PREFIX) for p in perms)


def _mfa_flags(db: Session, user: User) -> tuple[bool, bool]:
    if user.mfa_enabled:
        return True, False
    if mfa_mandatory(db, user):
        return False, True
    return False, False


def _success(
    db: Session, user: User, account_type: str, ip: str | None, user_agent: str | None, method: str | None = None
) -> LoginResult:
    mfa_required, mfa_setup_required = _mfa_flags(db, user)
    token, sess = sessions.create(
        db, user, account_type, mfa_required=mfa_required, mfa_setup_required=mfa_setup_required, user_agent=user_agent
    )
    user.last_login_at = utcnow()
    db.add(
        LoginAttempt(
            username_hash=hmac_hex("login-username", user.username.lower()),
            ip_hash=hmac_hex("login-ip", ip) if ip else None,
            account_type=account_type,
            success=True,
        )
    )
    audit.record(
        db,
        "auth.login.success",
        audit.Actor(user.id, ip),
        object_type="session",
        object_id=sess.id,
        details={
            "account_type": account_type,
            "method": method or account_type,
            "mfa_required": mfa_required,
            "mfa_setup_required": mfa_setup_required,
        },
    )
    db.commit()
    return LoginResult(token, sess, user)


def login(
    db: Session, account_type: str, username: str, password: str, ip: str | None, user_agent: str | None
) -> LoginResult:
    username = username.strip()
    limited = _rate_limited(db, account_type, username, ip)
    if limited:
        raise _fail(
            db,
            account_type,
            username,
            ip,
            limited,
            status=429,
            message="Zu viele fehlgeschlagene Anmeldeversuche. Bitte versuchen Sie es später erneut.",
        )
    if account_type == "local":
        return _login_local(db, username, password, ip, user_agent)
    return _login_ldap(db, username, password, ip, user_agent)


def _login_local(db: Session, username: str, password: str, ip: str | None, user_agent: str | None) -> LoginResult:
    settings = get_system_settings(db)
    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if user is None or user.account_type != "local":
        passwords.verify_password(None, password)  # gleiche Laufzeit wie bei existierendem Konto
        reason = "unknown_user" if user is None else "wrong_account_type"
        raise _fail(db, "local", username, ip, reason, user)
    now = utcnow()
    if user.locked_until and user.locked_until > now:
        raise _fail(
            db,
            "local",
            username,
            ip,
            "account_locked",
            user,
            status=429,
            message="Das Konto ist wegen zu vieler Fehlversuche vorübergehend gesperrt.",
        )
    if not passwords.verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.local_lockout_threshold:
            user.locked_until = now + timedelta(minutes=settings.local_lockout_minutes)
            user.failed_login_count = 0
            audit.record(db, "auth.account.locked", audit.Actor(None, ip), object_type="user", object_id=user.id)
        raise _fail(db, "local", username, ip, "invalid_credentials", user)
    if not user.is_active:
        raise _fail(db, "local", username, ip, "user_deactivated", user)
    user.failed_login_count = 0
    user.locked_until = None
    if user.password_hash and passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    return _success(db, user, "local", ip, user_agent)


def _login_ldap(db: Session, username: str, password: str, ip: str | None, user_agent: str | None) -> LoginResult:
    try:
        du = directory(db).authenticate(username, password)
    except DirectoryUnavailable as exc:
        log.warning("Verzeichnisdienst nicht verfügbar: %s", exc.code)
        raise _fail(
            db,
            "ldap",
            username,
            ip,
            exc.code,
            status=503,
            message="Der Verzeichnisdienst ist derzeit nicht erreichbar. Eine Anmeldung mit "
            "Domänenkonto ist momentan nicht möglich.",
        ) from exc
    except AuthRejected as exc:
        raise _fail(db, "ldap", username, ip, exc.code) from exc
    except DirectoryError as exc:
        raise _fail(db, "ldap", username, ip, exc.code) from exc

    user = _provision(db, du, username, ip, "ldap")
    return _success(db, user, "ldap", ip, user_agent)


def _provision(db: Session, du: DirectoryUser, username: str, ip: str | None, method: str) -> User:
    """Domänenbenutzer anlegen bzw. abgleichen – gemeinsam für Passwort- und Windows-Anmeldung."""
    user = db.execute(select(User).where(User.directory_id == du.directory_id)).scalar_one_or_none()
    if user is None:
        clash = db.execute(select(User).where(User.username == du.username)).scalar_one_or_none()
        if clash is not None:
            raise _fail(db, method, username, ip, "username_conflict", clash)
        user = User(
            account_type="ldap",
            username=du.username,
            directory_id=du.directory_id,
            directory_dn=du.dn,
            first_name=du.first_name,
            last_name=du.last_name,
            email=du.email,
            is_active=True,
            ldap_last_sync_at=utcnow(),
        )
        db.add(user)
        db.flush()
        # Neue Domänenbenutzer erhalten keine Rollen; Freischaltung durch die Administration (AT-49).
        audit.record(
            db,
            "user.provisioned",
            audit.Actor(user.id, ip),
            object_type="user",
            object_id=user.id,
            details={"account_type": "ldap", "method": method},
        )
    else:
        sync_profile(db, user, du)
    if not user.is_active:
        raise _fail(db, method, username, ip, "user_deactivated", user)
    return user


WINDOWS_FAILURE = "Die Windows-Anmeldung war nicht möglich. Bitte melden Sie sich mit Benutzername und Passwort an."


def login_kerberos(
    db: Session, token: bytes, ip: str | None, user_agent: str | None
) -> tuple[LoginResult, bytes | None]:
    """Windows-Anmeldung: Kerberos-Ticket prüfen, Benutzer im Verzeichnis nachschlagen, Sitzung anlegen."""
    cfg = get_kerberos_settings(db)
    if not (cfg.enabled and cfg.realm):
        raise AppError(404, "kerberos_disabled", "Die Windows-Anmeldung ist nicht eingeschaltet.")
    limited = _rate_limited(db, "kerberos", "", ip)
    if limited:
        raise _fail(
            db,
            "kerberos",
            "",
            ip,
            limited,
            status=429,
            message="Zu viele fehlgeschlagene Anmeldeversuche. Bitte versuchen Sie es später erneut.",
        )
    # Jedes Ticket nur einmal – zusätzlich zur Wiederholungssperre der Kerberos-Bibliothek.
    if not register_token(db, token):
        raise _fail(db, "kerberos", "", ip, "replayed_ticket", message=WINDOWS_FAILURE)
    app_settings = get_settings()
    try:
        result = kerberos.accept(
            token, app_settings.kerberos_keytab, app_settings.kerberos_service_principal, cfg.realm
        )
    except kerberos.KerberosRejected as exc:
        raise _fail(db, "kerberos", "", ip, exc.code, message=WINDOWS_FAILURE) from exc
    try:
        du, status, in_group = directory(db).lookup(result.username)
    except DirectoryUnavailable as exc:
        log.warning("Verzeichnisdienst nicht verfügbar: %s", exc.code)
        raise _fail(
            db,
            "kerberos",
            result.username,
            ip,
            exc.code,
            status=503,
            message="Der Verzeichnisdienst ist derzeit nicht erreichbar. Eine Anmeldung mit "
            "Domänenkonto ist momentan nicht möglich.",
        ) from exc
    except (AuthRejected, DirectoryError) as exc:
        raise _fail(db, "kerberos", result.username, ip, exc.code, message=WINDOWS_FAILURE) from exc
    if status != "ok":
        raise _fail(db, "kerberos", result.username, ip, status, message=WINDOWS_FAILURE)
    if not in_group:
        raise _fail(db, "kerberos", result.username, ip, "not_in_group", message=WINDOWS_FAILURE)
    user = _provision(db, du, result.username, ip, "kerberos")
    # Sitzungen aus der Windows-Anmeldung sind Domänensitzungen: gleiche LDAP-Nachprüfung wie bei Passwortanmeldung.
    return _success(db, user, "ldap", ip, user_agent, method="kerberos"), result.output_token


def logout(db: Session, sess: UserSession, ip: str | None) -> None:
    sessions.revoke(sess, "logout")
    audit.record(db, "auth.logout", audit.Actor(sess.user_id, ip), object_type="session", object_id=sess.id)
    db.commit()
