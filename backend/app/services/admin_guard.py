"""Schutz des letzten lokalen Administrators (Pflichtenheft §5.5, ROLLEN_RECHTE.md §7)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.models import Role, User, UserRoleAssignment

ADMIN_CORE = frozenset({"system.users.manage", "system.roles.manage"})


def admin_capable_local_users(
    db: Session,
    *,
    exclude_user: uuid.UUID | None = None,
    exclude_assignment: uuid.UUID | None = None,
    role_override: tuple[uuid.UUID, set[str]] | None = None,
) -> set[uuid.UUID]:
    rows = db.execute(
        select(UserRoleAssignment, User)
        .join(User, User.id == UserRoleAssignment.user_id)
        .where(
            UserRoleAssignment.revoked_at.is_(None),
            UserRoleAssignment.valid_until.is_(None),
            User.account_type == "local",
            User.is_active.is_(True),
        )
    ).all()
    result: set[uuid.UUID] = set()
    for assignment, user in rows:
        if user.id == exclude_user or assignment.id == exclude_assignment:
            continue
        role: Role = assignment.role
        perms = role_override[1] if role_override and role_override[0] == role.id else role.permission_keys
        if ADMIN_CORE <= set(perms):
            result.add(user.id)
    return result


def ensure_admin_remains(db: Session, **kwargs) -> None:  # noqa: ANN003
    if not admin_capable_local_users(db, **kwargs):
        raise bad_request(
            "Diese Änderung ist nicht möglich: Es muss mindestens ein aktives lokales Administratorkonto "
            "(unbefristet) mit Benutzer- und Rollenverwaltung bestehen bleiben.",
            code="last_admin",
        )
