"""Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (0.7.5, V-M-04, I-1 bis I-8).

Rechte (I-8, wie bei den Funktionen):
* Stammdaten (Gruppen, Ehrungsarten, Jubiläumsjahre) ansehen: ``members.read``; pflegen: ``members.functions``.
* Zuordnungen am Kontakt (Gruppen, Haushalt, Vertretung, Ehrungen) ansehen: ``members.read``; ändern:
  ``members.write``.
* Listen (Jubiläen, Ehrungen, Haushalte) herunterladen: ``members.export``.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today
from app.db.session import get_db
from app.models import Contact, ContactGroup, MemberGroup
from app.services import member_groups as grpsvc
from app.services import members as svc

router = APIRouter(tags=["Mitglieder"])
_read = require_object_permission("members.read")
_write = require_object_permission("members.write")
_master = require_object_permission("members.functions")

UNIQUE_MESSAGES = {
    "uq_member_groups_name": ("Eine Gruppe mit dieser Bezeichnung besteht bereits.", "name"),
    "uq_honor_types_name": ("Eine Ehrungsart mit dieser Bezeichnung besteht bereits.", "name"),
    "uq_household_members_contact": ("Der Kontakt gehört bereits einem Haushalt an.", "contact_id"),
}


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        for key, (msg, field) in UNIQUE_MESSAGES.items():
            if key in str(exc.orig):
                raise bad_request(msg, {field: "Bereits vergeben"}) from None
        raise conflict() from None


def _contact(db: Session, principal: Principal, contact_id: uuid.UUID, permission: str) -> Contact:
    return visible_or_404(principal, permission, svc.get_contact(db, contact_id))


# ------------------------------------------------------------------------------------------------ Gruppen


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str | None
    parent_id: uuid.UUID | None
    path: str
    leader: str | None
    active: bool
    sort_order: int
    #: heute zugehörige Kontakte (ohne Untergruppen)
    current: int
    #: Zuordnungen insgesamt, einschließlich beendeter
    used: int
    version: int


class GroupSave(grpsvc.GroupIn):
    version: int | None = None


class ContactGroupOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    name: str
    path: str
    valid_from: date | None
    valid_to: date | None
    current: bool
    version: int


class ContactGroupSave(grpsvc.ContactGroupIn):
    version: int


def _group_out(db: Session, g: MemberGroup, current: dict[uuid.UUID, int], used: dict[uuid.UUID, int]) -> GroupOut:
    return GroupOut(
        id=g.id, name=g.name, kind=g.kind, parent_id=g.parent_id, path=grpsvc.path(db, g), leader=g.leader,
        active=g.active, sort_order=g.sort_order, current=current.get(g.id, 0), used=used.get(g.id, 0),
        version=g.version,
    )  # fmt: skip


def _cg_out(db: Session, cg: ContactGroup) -> ContactGroupOut:
    return ContactGroupOut(
        id=cg.id, group_id=cg.group_id, name=cg.group.name, path=grpsvc.path(db, cg.group),
        valid_from=cg.valid_from, valid_to=cg.valid_to, current=grpsvc.is_current(cg), version=cg.version,
    )  # fmt: skip


def _group(db: Session, group_id: uuid.UUID) -> MemberGroup:
    g = db.get(MemberGroup, group_id)
    if g is None:
        raise not_found()
    return g


def _groups_out(db: Session, groups: list[MemberGroup]) -> list[GroupOut]:
    current, used = grpsvc.usage_counts(db, berlin_today()), grpsvc.assignment_counts(db)
    return [_group_out(db, g, current, used) for g in groups]


@router.get("/member-groups", response_model=list[GroupOut])
def list_groups(
    include_inactive: bool = True, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[GroupOut]:
    return _groups_out(db, grpsvc.list_groups(db, include_inactive=include_inactive))


@router.post("/member-groups", response_model=GroupOut, status_code=201)
def create_group(
    body: grpsvc.GroupIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> GroupOut:
    g = grpsvc.save_group(db, None, None, body, principal.actor)
    _commit(db)
    return _groups_out(db, [g])[0]


@router.put("/member-groups/{group_id}", response_model=GroupOut)
def update_group(
    group_id: uuid.UUID, body: GroupSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> GroupOut:
    g = _group(db, group_id)
    data = grpsvc.GroupIn.model_validate(body.model_dump(exclude={"version"}))
    grpsvc.save_group(db, g, body.version, data, principal.actor)
    _commit(db)
    return _groups_out(db, [g])[0]


@router.delete("/member-groups/{group_id}", status_code=204, response_class=Response)
def delete_group(
    group_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> Response:
    grpsvc.delete_group(db, _group(db, group_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.get("/members/{contact_id}/groups", response_model=list[ContactGroupOut])
def contact_groups(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[ContactGroupOut]:
    contact = _contact(db, principal, contact_id, "members.read")
    return [_cg_out(db, cg) for cg in grpsvc.contact_groups(db, contact.id)]


@router.post("/members/{contact_id}/groups", response_model=ContactGroupOut, status_code=201)
def add_contact_group(
    contact_id: uuid.UUID,
    body: grpsvc.ContactGroupIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactGroupOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cg = grpsvc.add_contact_group(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(cg)
    return _cg_out(db, cg)


@router.put("/members/{contact_id}/groups/{cg_id}", response_model=ContactGroupOut)
def update_contact_group(
    contact_id: uuid.UUID,
    cg_id: uuid.UUID,
    body: ContactGroupSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactGroupOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cg = grpsvc.get_contact_group(db, contact, cg_id)
    data = grpsvc.ContactGroupIn.model_validate(body.model_dump(exclude={"version"}))
    grpsvc.update_contact_group(db, contact, cg, body.version, data, principal.actor)
    _commit(db)
    db.refresh(cg)
    return _cg_out(db, cg)


@router.delete("/members/{contact_id}/groups/{cg_id}", status_code=204, response_class=Response)
def remove_contact_group(
    contact_id: uuid.UUID,
    cg_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.write")
    grpsvc.remove_contact_group(db, contact, grpsvc.get_contact_group(db, contact, cg_id), version,
                                principal.actor)  # fmt: skip
    _commit(db)
    return Response(status_code=204)
