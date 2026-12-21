"""FastAPI-Abhängigkeiten für Authentifizierung und Autorisierung.

Jeder Endpunkt unter /api/internal muss genau eine dieser Abhängigkeiten verwenden. Der Test
tests/api/test_policy_coverage.py stellt das sicher (CLAUDE.md, Regel 3).
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Literal

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.authn import sessions
from app.authz.principal import Principal, load_principal
from app.core.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.time import utcnow
from app.db.session import get_db
from app.services import audit
from app.services.ldap_config import get_config
from app.services.ldap_sessions import RETRY_WHILE_SUSPENDED, revalidate

Stage = Literal["full", "any", "mfa_verify", "mfa_setup", "password"]
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _unauthenticated(code: str = "not_authenticated", message: str = "Bitte melden Sie sich an.") -> AppError:
    return AppError(401, code, message)


def _resolve(request: Request, db: Session, stage: Stage) -> Principal:
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        raise _unauthenticated()
    sess = sessions.lookup(db, token)
    if sess is None or sess.state in ("revoked", "expired"):
        raise _unauthenticated("session_invalid", "Ihre Sitzung ist beendet. Bitte melden Sie sich erneut an.")
    if sessions.is_expired(sess):
        sess.state = "expired"
        db.commit()
        raise _unauthenticated("session_expired", "Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an.")
    user = sess.user
    ip = client_ip(request)
    if not user.is_active:
        sessions.revoke(sess, "user_deactivated")
        audit.record(
            db,
            "auth.session.revoked",
            audit.SYSTEM,
            object_type="session",
            object_id=sess.id,
            details={"reason": "user_deactivated", "user_id": str(user.id)},
            system=True,
        )
        db.commit()
        raise _unauthenticated("session_invalid", "Ihr Konto ist deaktiviert.")

    if sess.auth_method == "ldap":
        now = utcnow()
        interval = timedelta(seconds=get_config(db).revalidate_interval_seconds)
        stale = sess.ldap_verified_at is None or now - sess.ldap_verified_at >= interval
        if stale or sess.state == "suspended":
            recently_tried = sess.ldap_last_attempt_at and now - sess.ldap_last_attempt_at < RETRY_WHILE_SUSPENDED
            if not (sess.state == "suspended" and recently_tried):
                outcome = revalidate(db, user, [sess], timeout_override=get_settings().ldap_request_timeout)
                db.commit()
                if outcome == "revoked":
                    raise _unauthenticated(
                        "session_invalid", "Ihre Zugangsberechtigung im Verzeichnisdienst besteht nicht mehr."
                    )
            if sess.state == "suspended":
                raise AppError(
                    423,
                    "session_suspended",
                    "Ihre Berechtigung kann derzeit nicht beim Verzeichnisdienst bestätigt werden. "
                    "Die Sitzung ist gesperrt, bis die Prüfung wieder möglich ist.",
                )

    if request.method not in _SAFE_METHODS and not sessions.check_csrf(token, request.headers.get("X-CSRF-Token")):
        raise AppError(403, "csrf_failed", "Die Anfrage konnte nicht bestätigt werden. Bitte laden Sie die Seite neu.")

    if stage != "any":
        if user.must_change_password and stage != "password":
            raise AppError(403, "password_change_required", "Bitte ändern Sie zunächst Ihr Passwort.")
        if sess.mfa_setup_required and not sess.mfa_passed and stage not in ("mfa_setup", "password"):
            raise AppError(
                403,
                "mfa_setup_required",
                "Für Ihr Konto ist eine Zwei-Faktor-Anmeldung vorgeschrieben. Bitte richten Sie sie ein.",
            )
        if sess.mfa_required and not sess.mfa_passed and stage != "mfa_verify":
            raise AppError(401, "mfa_required", "Bitte bestätigen Sie die Anmeldung mit Ihrem Einmalcode.")

    sessions.touch(db, sess)
    db.commit()
    request.state.session_token = token
    return load_principal(db, user, sess, ip)


def authenticated(stage: Stage = "full") -> Callable[..., Principal]:
    def dependency(request: Request, db: Session = Depends(get_db)) -> Principal:
        return _resolve(request, db, stage)

    dependency.__authz__ = f"authenticated:{stage}"  # type: ignore[attr-defined]
    return dependency


def require_system(*permissions: str) -> Callable[..., Principal]:
    """Systemrechte (objektunabhängig)."""
    base = authenticated()

    def dependency(principal: Principal = Depends(base)) -> Principal:
        if not all(principal.has_system(p) for p in permissions):
            raise forbidden()
        return principal

    dependency.__authz__ = f"system:{','.join(permissions)}"  # type: ignore[attr-defined]
    return dependency


def require_object_permission(permission: str) -> Callable[..., Principal]:
    """Die Person muss das Recht in mindestens einem Geltungsbereich halten; die Objektprüfung erfolgt
    zusätzlich über app.authz.policy bei jedem Zugriff."""
    base = authenticated()

    def dependency(principal: Principal = Depends(base)) -> Principal:
        if not principal.holds(permission):
            raise forbidden()
        return principal

    dependency.__authz__ = f"object:{permission}"  # type: ignore[attr-defined]
    return dependency


def public_endpoint() -> Callable[[], None]:
    """Kennzeichnet bewusst öffentliche Endpunkte (z. B. Anmeldung) für die Abdeckungsprüfung."""

    def dependency() -> None:
        return None

    dependency.__authz__ = "public"  # type: ignore[attr-defined]
    return dependency


def require_any_system(*permissions: str) -> Callable[..., Principal]:
    """Mindestens eines der genannten Systemrechte."""
    base = authenticated()

    def dependency(principal: Principal = Depends(base)) -> Principal:
        if not any(principal.has_system(p) for p in permissions):
            raise forbidden()
        return principal

    dependency.__authz__ = f"system_any:{','.join(permissions)}"  # type: ignore[attr-defined]
    return dependency


def require_any_object_permission(*permissions: str) -> Callable[..., Principal]:
    """Mindestens eines der Objektrechte in einem Geltungsbereich; Objektprüfung zusätzlich über app.authz.policy."""
    base = authenticated()

    def dependency(principal: Principal = Depends(base)) -> Principal:
        if not any(principal.holds(p) for p in permissions):
            raise forbidden()
        return principal

    dependency.__authz__ = f"object_any:{','.join(permissions)}"  # type: ignore[attr-defined]
    return dependency
