"""Serverseitige Sitzungen. Im Browser liegt nur ein zufälliges Token; gespeichert wird dessen Hash."""

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session

from app.core.crypto import derive_key
from app.core.time import utcnow
from app.models import User, UserSession
from app.services.settings import get_system_settings

_TOUCH_INTERVAL = timedelta(seconds=30)


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def csrf_token_for(token: str) -> str:
    """CSRF-Token wird aus dem Sitzungstoken abgeleitet und muss nicht gespeichert werden."""
    return hmac.new(derive_key("csrf"), token.encode(), hashlib.sha256).hexdigest()


def check_csrf(token: str, presented: str | None) -> bool:
    return bool(presented) and hmac.compare_digest(csrf_token_for(token), presented or "")


def create(
    db: Session, user: User, auth_method: str, *, mfa_required: bool, mfa_setup_required: bool, user_agent: str | None
) -> tuple[str, UserSession]:
    settings = get_system_settings(db)
    now = utcnow()
    token = secrets.token_urlsafe(32)
    sess = UserSession(
        token_hash=_hash(token),
        user_id=user.id,
        auth_method=auth_method,
        state="active",
        mfa_required=mfa_required,
        mfa_setup_required=mfa_setup_required,
        mfa_passed=not (mfa_required or mfa_setup_required),
        last_seen_at=now,
        idle_expires_at=now + timedelta(minutes=settings.session_idle_minutes),
        absolute_expires_at=now + timedelta(hours=settings.session_absolute_hours),
        ldap_verified_at=now if auth_method == "ldap" else None,
        user_agent=(user_agent or "")[:300] or None,
    )
    db.add(sess)
    db.flush()
    return token, sess


def lookup(db: Session, token: str) -> UserSession | None:
    return db.execute(select(UserSession).where(UserSession.token_hash == _hash(token))).scalar_one_or_none()


def touch(db: Session, sess: UserSession) -> None:
    now = utcnow()
    if now - sess.last_seen_at < _TOUCH_INTERVAL:
        return
    settings = get_system_settings(db)
    sess.last_seen_at = now
    sess.idle_expires_at = min(now + timedelta(minutes=settings.session_idle_minutes), sess.absolute_expires_at)


def is_expired(sess: UserSession) -> bool:
    now = utcnow()
    return now >= sess.idle_expires_at or now >= sess.absolute_expires_at


def revoke(sess: UserSession, reason: str) -> None:
    sess.state = "revoked"
    sess.revoke_reason = reason


def revoke_all_for_user(db: Session, user_id, reason: str) -> int:  # noqa: ANN001
    result = db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.state.in_(("active", "suspended")))
        .values(state="revoked", revoke_reason=reason)
    )
    return cast("CursorResult[Any]", result).rowcount or 0
