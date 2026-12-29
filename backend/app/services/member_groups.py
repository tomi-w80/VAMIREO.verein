"""Gruppen und Abteilungen (0.7.5, V-M-04, Entscheidung I-1).

Eine Liste für Gruppen und Abteilungen: Name, Art (freie Bezeichnung), optional eine übergeordnete Gruppe und die
Leitung als Hinweis. Ein Kontakt kann mehreren Gruppen angehören, jeweils mit Zeitraum (offene Grenzen =
unbefristet); beendete Zugehörigkeiten bleiben als Verlauf. Der Filter „Gruppe (heute)“ umfasst auch die
untergeordneten Gruppen. Jede Änderung steht in der Historie des Kontakts und im Audit-Protokoll.
"""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.models import Contact, ContactGroup, MemberGroup, MemberStatusHistory
from app.services import audit
from app.services.audit import Actor
from app.services.member_functions import describe

HISTORY_FIELD = "group"
MAX_DEPTH = 5


def _clean(v: object) -> object:
    return (v.strip() or None) if isinstance(v, str) else v


class GroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    kind: str | None = Field(default=None, max_length=50)
    parent_id: uuid.UUID | None = None
    leader: str | None = Field(default=None, max_length=200)
    active: bool = True
    sort_order: int = Field(default=0, ge=0, le=10_000)

    @field_validator("kind", "leader", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)


class ContactGroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_id: uuid.UUID
    valid_from: date | None = None
    valid_to: date | None = None


def list_groups(db: Session, *, include_inactive: bool = True) -> list[MemberGroup]:
    stmt = select(MemberGroup).order_by(MemberGroup.sort_order, func.lower(MemberGroup.name))
    if not include_inactive:
        stmt = stmt.where(MemberGroup.active.is_(True))
    return list(db.execute(stmt).scalars())


def usage_counts(db: Session, today: date) -> dict[uuid.UUID, int]:
    """Anzahl der heute zugehörigen Kontakte je Gruppe (ohne Untergruppen)."""
    rows = db.execute(
        select(ContactGroup.group_id, func.count(func.distinct(ContactGroup.contact_id)))
        .where(*current_conditions(today))
        .group_by(ContactGroup.group_id)
    )
    return {gid: n for gid, n in rows.all()}


def assignment_counts(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(select(ContactGroup.group_id, func.count()).group_by(ContactGroup.group_id))
    return {gid: n for gid, n in rows.all()}


def current_conditions(today: date) -> list[ColumnElement[bool]]:
    return [
        or_(ContactGroup.valid_from.is_(None), ContactGroup.valid_from <= today),
        or_(ContactGroup.valid_to.is_(None), ContactGroup.valid_to >= today),
    ]


def descendants(db: Session, group_id: uuid.UUID) -> set[uuid.UUID]:
    """Die Gruppe selbst und alle untergeordneten Gruppen."""
    children: dict[uuid.UUID, list[uuid.UUID]] = {}
    for gid, parent in db.execute(select(MemberGroup.id, MemberGroup.parent_id)).all():
        if parent is not None:
            children.setdefault(parent, []).append(gid)
    out, todo = {group_id}, [group_id]
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in out:
                out.add(child)
                todo.append(child)
    return out


def path(db: Session, group: MemberGroup) -> str:
    """„Abteilung Sport › Schwimmen“."""
    names, seen, g = [group.name], {group.id}, group
    while g.parent_id is not None and g.parent_id not in seen and len(names) < MAX_DEPTH + 1:
        parent = db.get(MemberGroup, g.parent_id)
        if parent is None:
            break
        names.insert(0, parent.name)
        seen.add(parent.id)
        g = parent
    return " › ".join(names)


def _depth(db: Session, parent_id: uuid.UUID) -> int:
    depth, g = 1, db.get(MemberGroup, parent_id)
    while g is not None and g.parent_id is not None and depth <= MAX_DEPTH:
        depth += 1
        g = db.get(MemberGroup, g.parent_id)
    return depth


def find_by_name(db: Session, name: str) -> MemberGroup | None:
    return db.execute(
        select(MemberGroup).where(func.lower(MemberGroup.name) == name.strip().lower())
    ).scalar_one_or_none()


def save_group(db: Session, g: MemberGroup | None, version: int | None, body: GroupIn, actor: Actor) -> MemberGroup:
    name = body.name.strip()
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Pflichtfeld"
    other = find_by_name(db, name) if name else None
    if other is not None and (g is None or other.id != g.id):
        errors["name"] = "Bereits vergeben"
    if body.parent_id is not None:
        parent = db.get(MemberGroup, body.parent_id)
        if parent is None:
            errors["parent_id"] = "Unbekannte Gruppe"
        elif g is not None and body.parent_id in descendants(db, g.id):
            errors["parent_id"] = "Eine Gruppe kann nicht unter sich selbst oder einer ihrer Untergruppen stehen"
        elif _depth(db, body.parent_id) >= MAX_DEPTH:
            errors["parent_id"] = f"Höchstens {MAX_DEPTH} Ebenen"
    if errors:
        msg = (
            "Eine Gruppe mit dieser Bezeichnung besteht bereits." if errors.get("name") == "Bereits vergeben" else None
        )
        raise bad_request(msg or "Bitte prüfen Sie die markierten Eingaben.", errors)
    if g is None:
        g = MemberGroup(id=uuid7(), created_by=actor.user_id)
        db.add(g)
        action = "members.group.created"
    else:
        if version != g.version:
            raise conflict()
        action = "members.group.changed"
    g.name, g.kind, g.parent_id, g.leader = name, body.kind, body.parent_id, body.leader
    g.active, g.sort_order = body.active, body.sort_order
    db.flush()
    audit.record(db, action, actor, object_type="member_group", object_id=g.id, details={"name": name})
    return g


def delete_group(db: Session, g: MemberGroup, version: int, actor: Actor) -> None:
    if version != g.version:
        raise conflict()
    if assignment_counts(db).get(g.id):
        raise bad_request("Der Gruppe sind Kontakte zugeordnet. Bitte stattdessen deaktivieren.")
    if db.execute(select(MemberGroup.id).where(MemberGroup.parent_id == g.id).limit(1)).first():
        raise bad_request("Die Gruppe hat Untergruppen. Bitte diese zuerst verschieben oder löschen.")
    audit.record(db, "members.group.deleted", actor, object_type="member_group", object_id=g.id,
                 details={"name": g.name})  # fmt: skip
    db.delete(g)


def contact_groups(db: Session, contact_id: uuid.UUID) -> list[ContactGroup]:
    return list(
        db.execute(
            select(ContactGroup)
            .where(ContactGroup.contact_id == contact_id)
            .order_by(ContactGroup.valid_from.desc().nulls_last(), ContactGroup.created_at)
        ).scalars()
    )


def is_current(cg: ContactGroup, today: date | None = None) -> bool:
    day = today or berlin_today()
    return (cg.valid_from is None or cg.valid_from <= day) and (cg.valid_to is None or cg.valid_to >= day)


def current_group_names(db: Session, contact_id: uuid.UUID, today: date) -> list[str]:
    return [cg.group.name for cg in contact_groups(db, contact_id) if is_current(cg, today)]


def _validate(db: Session, body: ContactGroupIn, current: ContactGroup | None) -> MemberGroup:
    errors: dict[str, str] = {}
    g = db.get(MemberGroup, body.group_id)
    if g is None:
        errors["group_id"] = "Unbekannte Gruppe"
    elif not g.active and (current is None or current.group_id != g.id):
        errors["group_id"] = "Die Gruppe ist deaktiviert"
    if body.valid_from and body.valid_to and body.valid_to < body.valid_from:
        errors["valid_to"] = "„Bis“ liegt vor „Von“"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert g is not None
    return g


def _history(db: Session, contact: Contact, old: str | None, new: str | None, actor: Actor) -> None:
    db.add(MemberStatusHistory(contact_id=contact.id, changed_by=actor.user_id, field=HISTORY_FIELD,
                               old_value=old, new_value=new))  # fmt: skip


def add_contact_group(db: Session, contact: Contact, body: ContactGroupIn, actor: Actor) -> ContactGroup:
    g = _validate(db, body, None)
    cg = ContactGroup(id=uuid7(), contact_id=contact.id, group_id=g.id, valid_from=body.valid_from,
                      valid_to=body.valid_to, created_by=actor.user_id)  # fmt: skip
    db.add(cg)
    _history(db, contact, None, describe(g.name, body.valid_from, body.valid_to), actor)
    db.flush()
    audit.record(db, "members.group.assigned", actor, object_type="contact", object_id=contact.id,
                 details={"group": g.name})  # fmt: skip
    return cg


def update_contact_group(
    db: Session, contact: Contact, cg: ContactGroup, version: int, body: ContactGroupIn, actor: Actor
) -> ContactGroup:
    if version != cg.version:
        raise conflict()
    old = describe(cg.group.name, cg.valid_from, cg.valid_to)
    g = _validate(db, body, cg)
    cg.group_id, cg.valid_from, cg.valid_to = g.id, body.valid_from, body.valid_to
    db.flush()
    db.refresh(cg)
    new = describe(g.name, cg.valid_from, cg.valid_to)
    if new != old:
        _history(db, contact, old, new, actor)
        audit.record(db, "members.group.changed_for_contact", actor, object_type="contact", object_id=contact.id,
                     details={"group": g.name})  # fmt: skip
    return cg


def remove_contact_group(db: Session, contact: Contact, cg: ContactGroup, version: int, actor: Actor) -> None:
    """Entfernt eine irrtümlich erfasste Zugehörigkeit. Eine beendete bekommt stattdessen ein Bis-Datum."""
    if version != cg.version:
        raise conflict()
    _history(db, contact, describe(cg.group.name, cg.valid_from, cg.valid_to), None, actor)
    audit.record(db, "members.group.removed", actor, object_type="contact", object_id=contact.id,
                 details={"group": cg.group.name})  # fmt: skip
    db.delete(cg)


def get_contact_group(db: Session, contact: Contact, cg_id: uuid.UUID) -> ContactGroup:
    cg = db.get(ContactGroup, cg_id)
    if cg is None or cg.contact_id != contact.id:
        raise not_found()
    return cg
