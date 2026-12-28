"""Benutzerverwaltung und Rollenzuweisung (TA-A01–A05, TA-P01)."""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authn import passwords, sessions
from app.authz.permissions import (
    ADMIN_ONLY_LOCAL_MESSAGE,
    PERSONAL_DATA_PERMISSIONS,
    admin_permissions,
)
from app.authz.principal import Principal
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.time import berlin_today, utcnow
from app.models import Role, User, UserRoleAssignment
from app.services import audit
from app.services.admin_guard import ensure_admin_remains

ALLOWED_SCOPES = ("global",)  # ein Verein je Installation (V-R-01)


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("Benutzer nicht gefunden.")
    return user


def _check_version(obj, expected: int) -> None:  # noqa: ANN001
    if obj.version != expected:
        raise conflict(extra={"current_version": obj.version})


def create_local_user(
    db: Session, actor: Principal, *, username: str, first_name: str, last_name: str, email: str | None, password: str
) -> User:
    username = username.strip()
    if db.execute(select(User.id).where(User.username == username)).first():
        raise bad_request("Dieser Benutzername ist bereits vergeben.", {"username": "Bereits vergeben"})
    problems = passwords.policy_violations(password, username)
    if problems:
        raise bad_request(" ".join(problems), {"password": problems[0]})
    user = User(
        account_type="local",
        username=username,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email,
        is_active=True,
        password_hash=passwords.hash_password(password),
        must_change_password=True,
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()
    audit.record(
        db, "user.created", actor.actor, object_type="user", object_id=user.id, details={"account_type": "local"}
    )
    db.commit()
    return user


def update_user(
    db: Session,
    actor: Principal,
    user: User,
    expected_version: int,
    *,
    first_name: str | None,
    last_name: str | None,
    email: str | None,
    email_set: bool,
    is_active: bool | None,
    mfa_enforced: bool | None = None,
) -> User:
    _check_version(user, expected_version)
    changes: dict[str, object] = {}
    if user.account_type == "local":
        if first_name is not None and first_name != user.first_name:
            user.first_name, changes["first_name"] = first_name.strip(), True
        if last_name is not None and last_name != user.last_name:
            user.last_name, changes["last_name"] = last_name.strip(), True
        if email_set and email != user.email:
            user.email, changes["email"] = email, True
    elif any(v is not None for v in (first_name, last_name)) or email_set:
        raise bad_request("Profildaten von Domänenkonten werden aus dem Verzeichnisdienst übernommen.")
    if is_active is not None and is_active != user.is_active:
        if user.id == actor.user.id:
            raise forbidden("Sie können Ihr eigenes Konto nicht deaktivieren.")
        user.is_active = is_active
        changes["is_active"] = is_active
        if not is_active:
            db.flush()
            ensure_admin_remains(db)
            sessions.revoke_all_for_user(db, user.id, "user_deactivated")
    if mfa_enforced is not None and mfa_enforced != user.mfa_enforced:
        user.mfa_enforced = mfa_enforced
        changes["mfa_enforced"] = mfa_enforced
        if mfa_enforced and not user.mfa_enabled:
            # Laufende Anmeldungen ohne zweiten Faktor enden; die nächste Anmeldung verlangt die Einrichtung.
            sessions.revoke_all_for_user(db, user.id, "mfa_enforced")
    if changes:
        audit.record(
            db,
            "user.updated",
            actor.actor,
            object_type="user",
            object_id=user.id,
            details={
                "changed": sorted(changes),
                **({"is_active": is_active} if "is_active" in changes else {}),
                **({"mfa_enforced": mfa_enforced} if "mfa_enforced" in changes else {}),
            },
        )
    db.commit()
    return user


def reset_password(db: Session, actor: Principal, user: User, password: str) -> None:
    if user.account_type != "local":
        raise bad_request("Domänenkonten haben kein Passwort in VAMIREO.verein.")
    problems = passwords.policy_violations(password, user.username)
    if problems:
        raise bad_request(" ".join(problems), {"password": problems[0]})
    user.password_hash = passwords.hash_password(password)
    user.must_change_password = True
    user.password_changed_at = utcnow()
    user.failed_login_count = 0
    user.locked_until = None
    sessions.revoke_all_for_user(db, user.id, "password_reset")
    audit.record(db, "user.password_reset", actor.actor, object_type="user", object_id=user.id)
    db.commit()


def reset_mfa(db: Session, actor: Principal, user: User) -> None:
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    user.mfa_pending_secret_enc = None
    user.mfa_recovery_hashes = None
    user.mfa_last_step = None
    sessions.revoke_all_for_user(db, user.id, "mfa_reset")
    audit.record(db, "user.mfa_reset", actor.actor, object_type="user", object_id=user.id)
    db.commit()


def assign_role(
    db: Session,
    actor: Principal,
    user: User,
    *,
    role_id: uuid.UUID,
    scope_type: str = "global",
    valid_until: date | None,
    reason: str | None,
) -> UserRoleAssignment:
    if user.id == actor.user.id:
        raise forbidden("Sie können sich selbst keine Rollen zuweisen.")
    if scope_type not in ALLOWED_SCOPES:
        raise bad_request("Dieser Geltungsbereich ist noch nicht verfügbar.", {"scope_type": "Nicht verfügbar"})
    role = db.get(Role, role_id)
    if role is None:
        raise bad_request("Rolle nicht gefunden.", {"role_id": "Unbekannt"})
    perms = role.permission_keys
    if user.account_type != "local" and admin_permissions(perms):
        raise bad_request(ADMIN_ONLY_LOCAL_MESSAGE, {"role_id": "Nur für lokale Konten"})
    reason = (reason or "").strip() or None
    if perms & PERSONAL_DATA_PERMISSIONS and not reason:
        raise bad_request(
            "Für diese Rolle ist eine Begründung erforderlich (Zugriff auf Mitglieder- oder Finanzdaten).",
            {"reason": "Pflichtfeld"},
        )
    if valid_until and valid_until < berlin_today():
        raise bad_request("Das Ablaufdatum liegt in der Vergangenheit.", {"valid_until": "Ungültig"})
    duplicate = db.execute(
        select(UserRoleAssignment.id).where(
            UserRoleAssignment.user_id == user.id,
            UserRoleAssignment.role_id == role.id,
            UserRoleAssignment.scope_type == scope_type,
            UserRoleAssignment.revoked_at.is_(None),
        )
    ).first()
    if duplicate:
        raise bad_request("Diese Rollenzuweisung besteht bereits.")
    assignment = UserRoleAssignment(
        user_id=user.id,
        role_id=role.id,
        scope_type=scope_type,
        valid_until=valid_until,
        reason=reason,
        granted_by=actor.user.id,
    )
    db.add(assignment)
    db.flush()
    audit.record(
        db,
        "user.role.granted",
        actor.actor,
        object_type="user",
        object_id=user.id,
        details={
            "role": role.key,
            "scope_type": scope_type,
            "valid_until": valid_until.isoformat() if valid_until else None,
            "personal_data": bool(perms & PERSONAL_DATA_PERMISSIONS),
        },
    )
    db.commit()
    return assignment


def revoke_role(db: Session, actor: Principal, user: User, assignment_id: uuid.UUID) -> None:
    if user.id == actor.user.id:
        raise forbidden("Sie können Ihre eigenen Rollen nicht ändern.")
    assignment = db.get(UserRoleAssignment, assignment_id)
    if assignment is None or assignment.user_id != user.id or assignment.revoked_at is not None:
        raise not_found("Rollenzuweisung nicht gefunden.")
    ensure_admin_remains(db, exclude_assignment=assignment.id)
    assignment.revoked_at = utcnow()
    assignment.revoked_by = actor.user.id
    audit.record(
        db,
        "user.role.revoked",
        actor.actor,
        object_type="user",
        object_id=user.id,
        details={"role": assignment.role.key, "assignment_id": str(assignment.id)},
    )
    db.commit()


def change_own_password(db: Session, principal: Principal, current: str, new: str) -> None:
    user = principal.user
    if user.account_type != "local":
        raise bad_request("Das Passwort von Domänenkonten wird im Verzeichnisdienst geändert.")
    if not passwords.verify_password(user.password_hash, current):
        audit.record(db, "user.password_change.failed", principal.actor, object_type="user", object_id=user.id)
        db.commit()
        raise AppError(
            400, "invalid_password", "Das aktuelle Passwort ist nicht korrekt.", {"current_password": "Nicht korrekt"}
        )
    if current == new:
        raise bad_request("Das neue Passwort muss sich vom bisherigen unterscheiden.", {"new_password": "Unverändert"})
    problems = passwords.policy_violations(new, user.username)
    if problems:
        raise bad_request(" ".join(problems), {"new_password": problems[0]})
    user.password_hash = passwords.hash_password(new)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    audit.record(db, "user.password_changed", principal.actor, object_type="user", object_id=user.id)
    db.commit()
