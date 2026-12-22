"""Rollen und Berechtigungskatalog (AUTH-02)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.db.session import get_db
from app.models import Permission, Role, UserRoleAssignment
from app.schemas.admin import PermissionOut, RoleCreate, RoleOut, RoleUpdate
from app.schemas.common import Message
from app.services import roles as svc

router = APIRouter(prefix="/admin", tags=["Administration: Rollen"])
_roles = require_system("system.roles.manage")
_roles_view = require_any_system("system.roles.read", "system.roles.manage")


def _out(db: Session, role: Role) -> RoleOut:
    count = db.execute(
        select(func.count())
        .select_from(UserRoleAssignment)
        .where(UserRoleAssignment.role_id == role.id, UserRoleAssignment.revoked_at.is_(None))
    ).scalar_one()
    return RoleOut(
        id=role.id,
        key=role.key,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        version=role.version,
        permissions=sorted(role.permission_keys),
        active_assignments=count,
    )


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: Principal = Depends(_roles_view), db: Session = Depends(get_db)) -> list[Permission]:
    return list(db.execute(select(Permission).order_by(Permission.category, Permission.key)).scalars())


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: Principal = Depends(_roles_view), db: Session = Depends(get_db)) -> list[RoleOut]:
    roles = db.execute(select(Role).order_by(Role.is_system.desc(), Role.name)).scalars().all()
    return [_out(db, r) for r in roles]


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleCreate, actor: Principal = Depends(_roles), db: Session = Depends(get_db)) -> RoleOut:
    return _out(db, svc.create_role(db, actor, body.name, body.description, body.permissions))


@router.get("/roles/{role_id}", response_model=RoleOut)
def get_role(role_id: uuid.UUID, _: Principal = Depends(_roles_view), db: Session = Depends(get_db)) -> RoleOut:
    return _out(db, svc.get_role(db, role_id))


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: uuid.UUID, body: RoleUpdate, actor: Principal = Depends(_roles), db: Session = Depends(get_db)
) -> RoleOut:
    role = svc.update_role(
        db,
        actor,
        svc.get_role(db, role_id),
        body.version,
        name=body.name,
        description=body.description,
        permissions=body.permissions,
    )
    return _out(db, role)


@router.delete("/roles/{role_id}", response_model=Message)
def delete_role(role_id: uuid.UUID, actor: Principal = Depends(_roles), db: Session = Depends(get_db)) -> Message:
    svc.delete_role(db, actor, svc.get_role(db, role_id))
    return Message(message="Die Rolle wurde gelöscht.")
