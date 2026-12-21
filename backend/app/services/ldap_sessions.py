"""Revalidierung bestehender LDAP-Sitzungen (AUTH-01 §5.3, AT-51, AT-52, AT-53)."""

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authn.directory import DirectoryError, DirectoryUnavailable, DirectoryUser
from app.core.time import utcnow
from app.models import User, UserSession
from app.services import audit
from app.services.ldap_config import directory, get_config

log = logging.getLogger("app.ldap_sessions")

RETRY_WHILE_SUSPENDED = timedelta(seconds=30)


def sync_profile(db: Session, user: User, du: DirectoryUser) -> None:
    """Übernimmt nur Profilattribute. Rollen, Organisationszuordnungen und Rechte bleiben unberührt (AT-58)."""
    user.first_name = du.first_name or user.first_name
    user.last_name = du.last_name or user.last_name
    user.email = du.email
    user.directory_dn = du.dn
    if du.username and du.username.lower() != user.username.lower():
        clash = db.execute(select(User.id).where(User.username == du.username, User.id != user.id)).first()
        if clash is None:
            user.username = du.username
        else:
            audit.record(
                db, "user.ldap_sync.username_conflict", audit.SYSTEM, object_type="user", object_id=user.id, system=True
            )
    user.ldap_last_sync_at = utcnow()


def revalidate(db: Session, user: User, sessions: list[UserSession], *, timeout_override: int | None = None) -> str:
    """Prüft Konto und Gruppenmitgliedschaft. Rückgabe: ok | revoked | unavailable."""
    now = utcnow()
    interval = timedelta(seconds=get_config(db).revalidate_interval_seconds)
    try:
        result = directory(db, timeout_override).revalidate(user.directory_id or "")
    except DirectoryUnavailable as exc:
        for s in sessions:
            s.ldap_last_attempt_at = now
            if s.state == "active" and (s.ldap_verified_at is None or now - s.ldap_verified_at >= interval):
                s.state = "suspended"
                audit.record(
                    db,
                    "auth.session.suspended",
                    audit.SYSTEM,
                    object_type="session",
                    object_id=s.id,
                    details={"reason": exc.code, "user_id": str(user.id)},
                    system=True,
                )
        return "unavailable"
    except DirectoryError as exc:  # z. B. LDAP-Anmeldung deaktiviert → Sitzungen beenden
        _revoke(db, user, sessions, f"ldap_{exc.code}")
        return "revoked"

    if result.status != "ok":
        _revoke(db, user, sessions, f"ldap_{result.status}")
        return "revoked"
    if result.user:
        sync_profile(db, user, result.user)
    for s in sessions:
        if s.state == "suspended":
            audit.record(
                db,
                "auth.session.resumed",
                audit.SYSTEM,
                object_type="session",
                object_id=s.id,
                details={"user_id": str(user.id)},
                system=True,
            )
        s.state = "active"
        s.ldap_verified_at = now
        s.ldap_last_attempt_at = now
    return "ok"


def _revoke(db: Session, user: User, sessions: list[UserSession], reason: str) -> None:
    for s in sessions:
        if s.state in ("active", "suspended"):
            s.state = "revoked"
            s.revoke_reason = reason[:100]
            audit.record(
                db,
                "auth.session.revoked",
                audit.SYSTEM,
                object_type="session",
                object_id=s.id,
                details={"reason": reason, "user_id": str(user.id)},
                system=True,
            )


def revalidate_due_sessions(db: Session, lead_seconds: int = 60) -> dict[str, int]:
    """Hintergrundjob: prüft alle LDAP-Sitzungen, deren Prüfintervall in Kürze abläuft."""
    interval = timedelta(seconds=get_config(db).revalidate_interval_seconds)
    threshold = utcnow() - interval + timedelta(seconds=lead_seconds)
    rows = (
        db.execute(
            select(UserSession)
            .where(
                UserSession.auth_method == "ldap",
                UserSession.state.in_(("active", "suspended")),
                UserSession.ldap_verified_at <= threshold,
            )
            .with_for_update(skip_locked=True, of=UserSession)
        )
        .scalars()
        .all()
    )
    by_user: dict = {}
    for s in rows:
        by_user.setdefault(s.user_id, []).append(s)
    counts = {"ok": 0, "revoked": 0, "unavailable": 0}
    for user_id, sessions in by_user.items():
        user = db.get(User, user_id)
        if user is None:
            continue
        counts[revalidate(db, user, sessions)] += 1
    db.commit()
    return counts
