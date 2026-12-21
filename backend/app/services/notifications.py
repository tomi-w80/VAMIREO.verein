"""Benachrichtigungen der Glocke (TA-BN01–BN03) und Ermittlung der Empfänger."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.time import berlin_today
from app.models import Notification, Role, RolePermission, User, UserRoleAssignment


def notify(
    db: Session, user_ids: list[uuid.UUID], *, type: str, text: str, dedup_key: str, link: str | None = None
) -> None:
    """Legt je Person höchstens eine Benachrichtigung je `dedup_key` an (wiederholte Läufe erzeugen keine Dubletten)."""
    for uid in user_ids:
        db.execute(
            insert(Notification)
            .values(id=uuid.uuid4(), user_id=uid, type=type, text=text, dedup_key=dedup_key, link=link)
            .on_conflict_do_nothing(constraint="uq_notifications_dedup")
        )


def users_with_permission(db: Session, permission: str) -> list[User]:
    """Aktive Personen, die das Recht über eine gültige Rollenzuweisung halten.

    Administrationsrechte (``system.*``) wirken nur bei lokalen Konten (TA-P01); AD-Konten werden dafür
    nicht berücksichtigt.
    """
    today = berlin_today()
    stmt = (
        select(User)
        .join(UserRoleAssignment, UserRoleAssignment.user_id == User.id)
        .join(Role, Role.id == UserRoleAssignment.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .where(
            User.is_active.is_(True),
            RolePermission.permission_key == permission,
            UserRoleAssignment.revoked_at.is_(None),
            or_(UserRoleAssignment.valid_until.is_(None), UserRoleAssignment.valid_until >= today),
        )
        .distinct()
        .order_by(User.id)
    )
    if permission.startswith("system."):
        stmt = stmt.where(User.account_type == "local")
    return list(db.execute(stmt).scalars())
