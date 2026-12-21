"""Rollen und Einzelrechte (AUTH-02)."""

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authz.permissions import ADMIN_ONLY_LOCAL_MESSAGE, BY_KEY, admin_permissions
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import Role, RolePermission, User, UserRoleAssignment
from app.services import audit
from app.services.admin_guard import ensure_admin_remains


def _slug(name: str) -> str:
    s = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:80] or "rolle"


def get_role(db: Session, role_id: uuid.UUID) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise not_found("Rolle nicht gefunden.")
    return role


def _validate_permissions(keys: list[str]) -> set[str]:
    unknown = [k for k in keys if k not in BY_KEY]
    if unknown:
        raise bad_request(f"Unbekannte Rechte: {', '.join(unknown)}", {"permissions": "Unbekannt"})
    return set(keys)


def _holds_role(db: Session, principal: Principal, role_id: uuid.UUID) -> bool:
    return any(g.role_id == role_id for g in principal.grants)


def create_role(db: Session, actor: Principal, name: str, description: str, permissions: list[str]) -> Role:
    name = name.strip()
    if db.execute(select(Role.id).where(func.lower(Role.name) == name.lower())).first():
        raise bad_request("Eine Rolle mit diesem Namen existiert bereits.", {"name": "Bereits vergeben"})
    key = _slug(name)
    base, i = key, 2
    while db.execute(select(Role.id).where(Role.key == key)).first():
        key, i = f"{base}_{i}", i + 1
    perms = _validate_permissions(permissions)
    role = Role(
        key=key,
        name=name,
        description=description.strip(),
        is_system=False,
        permissions=[RolePermission(permission_key=p) for p in sorted(perms)],
    )
    db.add(role)
    db.flush()
    audit.record(
        db,
        "role.created",
        actor.actor,
        object_type="role",
        object_id=role.id,
        details={"key": key, "permissions": sorted(perms)},
    )
    db.commit()
    return role


def _ensure_only_local_holders(db: Session, role: Role) -> None:
    """Eine Rolle erhält Administrationsrechte nur, wenn sie keinem Domänenkonto zugewiesen ist (TA-P01)."""
    holders = db.execute(
        select(func.count())
        .select_from(UserRoleAssignment)
        .join(User, User.id == UserRoleAssignment.user_id)
        .where(
            UserRoleAssignment.role_id == role.id,
            UserRoleAssignment.revoked_at.is_(None),
            User.account_type != "local",
        )
    ).scalar_one()
    if holders:
        raise bad_request(
            f"{ADMIN_ONLY_LOCAL_MESSAGE} Die Rolle ist {holders} Domänenkonto/-konten zugewiesen; "
            "entziehen Sie diese Zuweisungen zuerst.",
            {"permissions": "Nur für lokale Konten"},
        )


def update_role(
    db: Session,
    actor: Principal,
    role: Role,
    expected_version: int,
    *,
    name: str | None,
    description: str | None,
    permissions: list[str] | None,
) -> Role:
    if role.version != expected_version:
        raise conflict(extra={"current_version": role.version})
    details: dict[str, object] = {}
    if name is not None and name.strip() != role.name:
        if db.execute(select(Role.id).where(func.lower(Role.name) == name.strip().lower(), Role.id != role.id)).first():
            raise bad_request("Eine Rolle mit diesem Namen existiert bereits.", {"name": "Bereits vergeben"})
        role.name = name.strip()
        details["name"] = role.name
    if description is not None:
        role.description = description.strip()
    if permissions is not None:
        new = _validate_permissions(permissions)
        old = role.permission_keys
        if new != old:
            if _holds_role(db, actor, role.id):
                raise forbidden("Sie können die Rechte einer Rolle, die Sie selbst innehaben, nicht ändern.")
            ensure_admin_remains(db, role_override=(role.id, new))
            if admin_permissions(new - old):
                _ensure_only_local_holders(db, role)
            role.permissions = [RolePermission(permission_key=p) for p in sorted(new)]
            details["added"] = sorted(new - old)
            details["removed"] = sorted(old - new)
    if details or description is not None:
        audit.record(db, "role.updated", actor.actor, object_type="role", object_id=role.id, details=details)
    db.commit()
    return role


def delete_role(db: Session, actor: Principal, role: Role) -> None:
    if role.is_system:
        raise bad_request("Standardrollen können nicht gelöscht werden.")
    in_use = db.execute(
        select(func.count()).select_from(UserRoleAssignment).where(UserRoleAssignment.role_id == role.id)
    ).scalar_one()
    if in_use:
        raise bad_request(
            "Die Rolle wurde bereits zugewiesen und kann nicht gelöscht werden. "
            "Entziehen Sie die Zuweisungen; die Historie bleibt erhalten."
        )
    audit.record(db, "role.deleted", actor.actor, object_type="role", object_id=role.id, details={"key": role.key})
    db.delete(role)
    db.commit()
