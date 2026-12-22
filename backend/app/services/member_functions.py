"""Funktionen im Verein (V-M-04, Vorgabe des Vereins vom 22.12.2026).

Der Verein pflegt eine Liste der Funktionen (z. B. Vorstand, Ehrenmitglied, Mitglied). Ein Kontakt kann mehrere
Funktionen gleichzeitig haben, jeweils mit Zeitraum (von/bis, offene Grenzen = unbefristet). Abgelaufene
Funktionen bleiben als Verlauf erhalten. Jede Änderung steht in der Historie des Kontakts und im Audit-Protokoll.
"""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.models import Contact, ContactFunction, MemberFunction, MemberStatusHistory
from app.services import audit
from app.services.audit import Actor


class FunctionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    active: bool = True
    sort_order: int = Field(default=0, ge=0, le=10_000)


class ContactFunctionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    function_id: uuid.UUID
    valid_from: date | None = None
    valid_to: date | None = None


def list_functions(db: Session, *, include_inactive: bool = True) -> list[MemberFunction]:
    stmt = select(MemberFunction).order_by(MemberFunction.sort_order, func.lower(MemberFunction.name))
    if not include_inactive:
        stmt = stmt.where(MemberFunction.active.is_(True))
    return list(db.execute(stmt).scalars())


def usage_counts(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(select(ContactFunction.function_id, func.count()).group_by(ContactFunction.function_id))
    return {fid: n for fid, n in rows.all()}


def find_by_name(db: Session, name: str) -> MemberFunction | None:
    return db.execute(
        select(MemberFunction).where(func.lower(MemberFunction.name) == name.strip().lower())
    ).scalar_one_or_none()


def save_function(
    db: Session, fn: MemberFunction | None, version: int | None, body: FunctionIn, actor: Actor
) -> MemberFunction:
    name = body.name.strip()
    if not name:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"name": "Pflichtfeld"})
    other = find_by_name(db, name)
    if other is not None and (fn is None or other.id != fn.id):
        raise bad_request("Eine Funktion mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"})
    if fn is None:
        fn = MemberFunction(id=uuid7(), created_by=actor.user_id)
        db.add(fn)
        action = "members.function.created"
    else:
        if version != fn.version:
            raise conflict()
        action = "members.function.changed"
    fn.name, fn.active, fn.sort_order = name, body.active, body.sort_order
    db.flush()
    audit.record(db, action, actor, object_type="member_function", object_id=fn.id, details={"name": name})
    return fn


def delete_function(db: Session, fn: MemberFunction, version: int, actor: Actor) -> None:
    if version != fn.version:
        raise conflict()
    if usage_counts(db).get(fn.id):
        raise bad_request("Die Funktion ist Mitgliedern zugeordnet. Bitte stattdessen deaktivieren.")
    audit.record(db, "members.function.deleted", actor, object_type="member_function", object_id=fn.id,
                 details={"name": fn.name})  # fmt: skip
    db.delete(fn)


def contact_functions(db: Session, contact_id: uuid.UUID) -> list[ContactFunction]:
    return list(
        db.execute(
            select(ContactFunction)
            .where(ContactFunction.contact_id == contact_id)
            .order_by(ContactFunction.valid_from.desc().nulls_last(), ContactFunction.created_at)
        ).scalars()
    )


def is_current(cf: ContactFunction, today: date | None = None) -> bool:
    day = today or berlin_today()
    return (cf.valid_from is None or cf.valid_from <= day) and (cf.valid_to is None or cf.valid_to >= day)


def describe(name: str, valid_from: date | None, valid_to: date | None) -> str:
    """Kurzform für die Historie, z. B. „Vorstand (2022-01-01 bis 2026-12-31)“."""
    if valid_from is None and valid_to is None:
        return name
    return f"{name} ({valid_from.isoformat() if valid_from else '…'} bis {valid_to.isoformat() if valid_to else '…'})"


def _validate(db: Session, body: ContactFunctionIn, current: ContactFunction | None) -> MemberFunction:
    errors: dict[str, str] = {}
    fn = db.get(MemberFunction, body.function_id)
    if fn is None:
        errors["function_id"] = "Unbekannte Funktion"
    elif not fn.active and (current is None or current.function_id != fn.id):
        errors["function_id"] = "Die Funktion ist deaktiviert"
    if body.valid_from and body.valid_to and body.valid_to < body.valid_from:
        errors["valid_to"] = "„Bis“ liegt vor „Von“"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert fn is not None
    return fn


def _history(db: Session, contact: Contact, old: str | None, new: str | None, actor: Actor, **kw: object) -> None:
    db.add(
        MemberStatusHistory(
            contact_id=contact.id, changed_by=actor.user_id, field="function", old_value=old, new_value=new, **kw
        )
    )


def add_contact_function(
    db: Session,
    contact: Contact,
    body: ContactFunctionIn,
    actor: Actor,
    *,
    import_batch_id: uuid.UUID | None = None,
) -> ContactFunction:
    fn = _validate(db, body, None)
    cf = ContactFunction(
        id=uuid7(),
        contact_id=contact.id,
        function_id=fn.id,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        created_by=actor.user_id,
    )
    db.add(cf)
    _history(db, contact, None, describe(fn.name, body.valid_from, body.valid_to), actor,
             import_batch_id=import_batch_id)  # fmt: skip
    db.flush()
    audit.record(db, "members.function.assigned", actor, object_type="contact", object_id=contact.id,
                 details={"function": fn.name})  # fmt: skip
    return cf


def update_contact_function(
    db: Session, contact: Contact, cf: ContactFunction, version: int, body: ContactFunctionIn, actor: Actor
) -> ContactFunction:
    if version != cf.version:
        raise conflict()
    old = describe(cf.function.name, cf.valid_from, cf.valid_to)
    fn = _validate(db, body, cf)
    cf.function_id, cf.valid_from, cf.valid_to = fn.id, body.valid_from, body.valid_to
    db.flush()
    db.refresh(cf)
    new = describe(fn.name, cf.valid_from, cf.valid_to)
    if new != old:
        _history(db, contact, old, new, actor)
        audit.record(db, "members.function.changed_for_contact", actor, object_type="contact",
                     object_id=contact.id, details={"function": fn.name})  # fmt: skip
    return cf


def remove_contact_function(db: Session, contact: Contact, cf: ContactFunction, version: int, actor: Actor) -> None:
    """Entfernt eine irrtümlich erfasste Funktion. Eine beendete Funktion bekommt stattdessen ein Bis-Datum."""
    if version != cf.version:
        raise conflict()
    _history(db, contact, describe(cf.function.name, cf.valid_from, cf.valid_to), None, actor)
    audit.record(db, "members.function.removed", actor, object_type="contact", object_id=contact.id,
                 details={"function": cf.function.name})  # fmt: skip
    db.delete(cf)


def get_contact_function(db: Session, contact: Contact, cf_id: uuid.UUID) -> ContactFunction:
    cf = db.get(ContactFunction, cf_id)
    if cf is None or cf.contact_id != contact.id:
        raise not_found()
    return cf
