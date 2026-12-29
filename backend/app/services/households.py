"""Haushalte (0.7.5, V-M-04, Entscheidungen I-2 und I-3).

Ein Haushalt fasst Kontakte ausdrücklich zusammen, z. B. „Familie Beispiel“, mit einer Rolle je Person
(Elternteil, Partner/in, Kind, sonstige). Ein Kontakt gehört höchstens einem Haushalt an. Beziehungen werden nie aus
Nachnamen oder Anschrift erraten. Beiträge bleiben je Person (I-3); der Haushalt beeinflusst keine Abrechnung.
Rundschreiben können je Haushalt nur einen Brief erzeugen (I-2). Jede Änderung steht in der Historie der
betroffenen Kontakte und im Audit-Protokoll.
"""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.models import Contact, Household, HouseholdMember, MemberStatusHistory
from app.services import audit
from app.services.audit import Actor

HISTORY_FIELD = "household"
ROLE_LABELS = {"parent": "Elternteil", "partner": "Partner/in", "child": "Kind", "other": "sonstige"}
#: Reihenfolge für Anzeige und für den Brief je Haushalt: erst Eltern bzw. Partner, dann Kinder
ROLE_ORDER = {"parent": 0, "partner": 1, "other": 2, "child": 3}
MAX_MEMBERS = 30
Role = Literal["parent", "partner", "child", "other"]


def _clean(v: object) -> object:
    return (v.strip() or None) if isinstance(v, str) else v


class HouseholdIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contact_id: uuid.UUID
    role: Role


def contact_label(c: Contact) -> str:
    name = " ".join(p for p in (c.first_name, c.last_name) if p) if c.kind == "person" else c.last_name
    return f"{name} ({c.number})" if c.number else (name or "")


def _history(db: Session, contact_id: uuid.UUID, old: str | None, new: str | None, actor: Actor) -> None:
    db.add(MemberStatusHistory(contact_id=contact_id, changed_by=actor.user_id, field=HISTORY_FIELD,
                               old_value=old, new_value=new))  # fmt: skip


def _describe(h: Household, role: str) -> str:
    return f"{h.name} ({ROLE_LABELS.get(role, role)})"


def get_household(db: Session, household_id: uuid.UUID) -> Household:
    h = db.get(Household, household_id)
    if h is None:
        raise not_found()
    return h


def of_contact(db: Session, contact_id: uuid.UUID) -> Household | None:
    return db.execute(
        select(Household).join(HouseholdMember).where(HouseholdMember.contact_id == contact_id)
    ).scalar_one_or_none()


def sorted_members(h: Household) -> list[HouseholdMember]:
    return sorted(h.members, key=lambda m: (ROLE_ORDER.get(m.role, 9), m.created_at))


def list_households(db: Session, q: str | None = None, limit: int = 200) -> list[Household]:
    stmt = select(Household).order_by(func.lower(Household.name), Household.created_at).limit(limit)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        member_match = (
            select(HouseholdMember.id)
            .join(Contact, Contact.id == HouseholdMember.contact_id)
            .where(
                HouseholdMember.household_id == Household.id,
                func.lower(func.concat(Contact.first_name, " ", Contact.last_name, " ", Contact.number)).like(like),
            )
            .exists()
        )
        stmt = stmt.where((func.lower(Household.name).like(like)) | member_match)
    return list(db.execute(stmt).scalars())


def _check_contact(db: Session, contact_id: uuid.UUID) -> Contact:
    c = db.get(Contact, contact_id)
    if c is None:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"contact_id": "Unbekannter Kontakt"})
    if c.anonymized_at is not None:
        raise bad_request("Ein anonymisierter Kontakt kann keinem Haushalt angehören.", {"contact_id": "Anonymisiert"})
    other = of_contact(db, c.id)
    if other is not None:
        raise bad_request(f"Der Kontakt gehört bereits dem Haushalt „{other.name}“ an.",
                          {"contact_id": "Bereits in einem Haushalt"})  # fmt: skip
    return c


def create_household(db: Session, body: HouseholdIn, first: MemberIn | None, actor: Actor) -> Household:
    h = Household(id=uuid7(), name=body.name.strip(), note=body.note, created_by=actor.user_id)
    if not h.name:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"name": "Pflichtfeld"})
    db.add(h)
    db.flush()
    audit.record(db, "members.household.created", actor, object_type="household", object_id=h.id)
    if first is not None:
        add_member(db, h, h.version, first, actor)
    return h


def update_household(db: Session, h: Household, version: int, body: HouseholdIn, actor: Actor) -> Household:
    if version != h.version:
        raise conflict()
    name = body.name.strip()
    if not name:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"name": "Pflichtfeld"})
    old_name = h.name
    h.name, h.note = name, body.note
    db.flush()
    if name != old_name:
        for m in h.members:
            _history(db, m.contact_id, _describe_name(old_name, m.role), _describe(h, m.role), actor)
    audit.record(db, "members.household.changed", actor, object_type="household", object_id=h.id)
    return h


def _describe_name(name: str, role: str) -> str:
    return f"{name} ({ROLE_LABELS.get(role, role)})"


def add_member(db: Session, h: Household, version: int, body: MemberIn, actor: Actor) -> HouseholdMember:
    if version != h.version:
        raise conflict()
    if len(h.members) >= MAX_MEMBERS:
        raise bad_request(f"Ein Haushalt umfasst höchstens {MAX_MEMBERS} Personen.")
    c = _check_contact(db, body.contact_id)
    m = HouseholdMember(id=uuid7(), household_id=h.id, contact_id=c.id, role=body.role, created_by=actor.user_id)
    h.members.append(m)
    _touch(h)  # Zusammensetzung ist Teil des Haushalts; parallele Änderungen fallen auf
    db.flush()
    _history(db, c.id, None, _describe(h, body.role), actor)
    audit.record(db, "members.household.member_added", actor, object_type="household", object_id=h.id,
                 details={"contact_id": str(c.id), "role": body.role})  # fmt: skip
    return m


def change_role(db: Session, h: Household, version: int, member_id: uuid.UUID, role: Role, actor: Actor) -> None:
    if version != h.version:
        raise conflict()
    m = _member(h, member_id)
    if m.role == role:
        return
    old = _describe(h, m.role)
    m.role = role
    _touch(h)
    db.flush()
    _history(db, m.contact_id, old, _describe(h, role), actor)
    audit.record(db, "members.household.role_changed", actor, object_type="household", object_id=h.id,
                 details={"contact_id": str(m.contact_id), "role": role})  # fmt: skip


def remove_member(db: Session, h: Household, version: int, member_id: uuid.UUID, actor: Actor) -> None:
    """Entfernt eine Person; der letzte Austritt löst den Haushalt auf."""
    if version != h.version:
        raise conflict()
    m = _member(h, member_id)
    _history(db, m.contact_id, _describe(h, m.role), None, actor)
    audit.record(db, "members.household.member_removed", actor, object_type="household", object_id=h.id,
                 details={"contact_id": str(m.contact_id)})  # fmt: skip
    h.members.remove(m)
    db.flush()
    if not h.members:
        audit.record(db, "members.household.deleted", actor, object_type="household", object_id=h.id)
        db.delete(h)
    else:
        _touch(h)


def delete_household(db: Session, h: Household, version: int, actor: Actor) -> None:
    if version != h.version:
        raise conflict()
    for m in h.members:
        _history(db, m.contact_id, _describe(h, m.role), None, actor)
    audit.record(db, "members.household.deleted", actor, object_type="household", object_id=h.id)
    db.delete(h)


def _touch(h: Household) -> None:
    """Erhöht die Version des Haushalts (version_id_col) bei Änderungen an der Zusammensetzung."""
    flag_modified(h, "name")


def _member(h: Household, member_id: uuid.UUID) -> HouseholdMember:
    for m in h.members:
        if m.id == member_id:
            return m
    raise not_found()


def remove_contact(db: Session, contact_id: uuid.UUID) -> int:
    """Beim Anonymisieren: Person aus ihrem Haushalt nehmen; ein leerer Haushalt entfällt. Ohne Historie."""
    h = of_contact(db, contact_id)
    if h is None:
        return 0
    for m in list(h.members):
        if m.contact_id == contact_id:
            h.members.remove(m)
    db.flush()
    if not h.members:
        db.delete(h)
    return 1
