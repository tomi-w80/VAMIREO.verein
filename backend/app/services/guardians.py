"""Gesetzliche Vertretung minderjähriger Mitglieder (0.7.5, V-M-04, Entscheidung I-4).

Eine oder zwei Vertretungen je Kontakt: ein bestehender Kontakt (verknüpft) oder frei erfasst mit Name und
Erreichbarkeit. Dazu das Datum, an dem die Vertretung der Mitgliedschaft zugestimmt hat. Ein Mitglied unter 18 Jahren
ohne Vertretung erhält einen Hinweis und ist über einen Filter auffindbar. Aufnahmeanträge aus dem Portal legen die
Vertretung aus dem Antrag an (Zustimmung = Bestätigung des Antrags durch die Vertretung, W-6).
"""

import re
import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.models import Contact, LegalGuardian, MemberStatusHistory
from app.services import audit
from app.services.audit import Actor
from app.services.households import contact_label

MAX_GUARDIANS = 2
ADULT_AGE = 18
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _clean(v: object) -> object:
    return (v.strip() or None) if isinstance(v, str) else v


class GuardianIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    guardian_contact_id: uuid.UUID | None = None
    relation: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=300)
    street: str | None = Field(default=None, max_length=300)
    postal_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)

    @field_validator("relation", "name", "street", "postal_code", "city", "email", "phone", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent_on: date | None = None
    version: int


def age_on(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def is_minor(c: Contact, today: date | None = None) -> bool:
    return c.kind == "person" and c.birth_date is not None and age_on(c.birth_date, today or berlin_today()) < ADULT_AGE


def adult_birth_cutoff(today: date) -> date:
    """Wer nach diesem Tag geboren ist, ist heute minderjährig (29.02. → 28.02.)."""
    try:
        return today.replace(year=today.year - ADULT_AGE)
    except ValueError:
        return today.replace(year=today.year - ADULT_AGE, day=28)


def guardians_of(db: Session, contact_id: uuid.UUID) -> list[LegalGuardian]:
    return list(
        db.execute(
            select(LegalGuardian).where(LegalGuardian.contact_id == contact_id).order_by(LegalGuardian.created_at)
        ).scalars()
    )


def wards_of(db: Session, guardian_contact_id: uuid.UUID) -> list[Contact]:
    """Kontakte, für die der Kontakt als Vertretung eingetragen ist."""
    return list(
        db.execute(
            select(Contact)
            .join(LegalGuardian, LegalGuardian.contact_id == Contact.id)
            .where(LegalGuardian.guardian_contact_id == guardian_contact_id)
            .order_by(Contact.last_name, Contact.first_name)
        ).scalars()
    )


def label(db: Session, g: LegalGuardian) -> str:
    if g.guardian_contact_id is not None:
        c = db.get(Contact, g.guardian_contact_id)
        if c is not None:
            return contact_label(c)
    return g.name or "–"


def _describe(db: Session, g: LegalGuardian) -> str:
    return f"{label(db, g)} ({g.relation})" if g.relation else label(db, g)


def _history(db: Session, contact: Contact, field: str, old: str | None, new: str | None, actor: Actor) -> None:
    db.add(MemberStatusHistory(contact_id=contact.id, changed_by=actor.user_id, field=field, old_value=old,
                               new_value=new))  # fmt: skip


def _validate(db: Session, contact: Contact, body: GuardianIn) -> None:
    errors: dict[str, str] = {}
    if body.guardian_contact_id is not None:
        other = db.get(Contact, body.guardian_contact_id)
        if other is None:
            errors["guardian_contact_id"] = "Unbekannter Kontakt"
        elif other.id == contact.id:
            errors["guardian_contact_id"] = "Ein Kontakt kann nicht sich selbst vertreten"
        elif other.anonymized_at is not None:
            errors["guardian_contact_id"] = "Der Kontakt ist anonymisiert"
    elif body.name is None:
        errors["name"] = "Bitte einen Kontakt wählen oder den Namen angeben"
    if body.email and not _EMAIL.fullmatch(body.email):
        errors["email"] = "Keine gültige E-Mail-Adresse"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)


def _apply(g: LegalGuardian, body: GuardianIn) -> None:
    g.guardian_contact_id, g.relation = body.guardian_contact_id, body.relation
    linked = body.guardian_contact_id is not None
    # Bei Verknüpfung gelten die Angaben des Kontakts; freie Felder bleiben leer, damit nichts doppelt gepflegt wird
    g.name = None if linked else body.name
    g.street = None if linked else body.street
    g.postal_code = None if linked else body.postal_code
    g.city = None if linked else body.city
    g.email = None if linked else body.email
    g.phone = None if linked else body.phone


def add_guardian(db: Session, contact: Contact, body: GuardianIn, actor: Actor) -> LegalGuardian:
    if contact.anonymized_at is not None:
        raise bad_request("Der Kontakt ist anonymisiert.")
    existing = guardians_of(db, contact.id)
    if len(existing) >= MAX_GUARDIANS:
        raise bad_request(f"Höchstens {MAX_GUARDIANS} gesetzliche Vertretungen je Kontakt.")
    _validate(db, contact, body)
    if body.guardian_contact_id is not None and any(g.guardian_contact_id == body.guardian_contact_id
                                                    for g in existing):  # fmt: skip
        raise bad_request("Der Kontakt ist bereits als Vertretung eingetragen.", {"guardian_contact_id": "Doppelt"})
    g = LegalGuardian(id=uuid7(), contact_id=contact.id, created_by=actor.user_id)
    _apply(g, body)
    db.add(g)
    db.flush()
    _history(db, contact, "guardian", None, _describe(db, g), actor)
    audit.record(db, "members.guardian.added", actor, object_type="contact", object_id=contact.id,
                 details={"linked": g.guardian_contact_id is not None})  # fmt: skip
    return g


def update_guardian(
    db: Session, contact: Contact, g: LegalGuardian, version: int, body: GuardianIn, actor: Actor
) -> LegalGuardian:
    if version != g.version:
        raise conflict()
    _validate(db, contact, body)
    old = _describe(db, g)
    _apply(g, body)
    db.flush()
    db.refresh(g)
    new = _describe(db, g)
    if new != old:
        _history(db, contact, "guardian", old, new, actor)
    audit.record(db, "members.guardian.changed", actor, object_type="contact", object_id=contact.id)
    return g


def remove_guardian(db: Session, contact: Contact, g: LegalGuardian, version: int, actor: Actor) -> None:
    if version != g.version:
        raise conflict()
    _history(db, contact, "guardian", _describe(db, g), None, actor)
    audit.record(db, "members.guardian.removed", actor, object_type="contact", object_id=contact.id)
    db.delete(g)


def get_guardian(db: Session, contact: Contact, guardian_id: uuid.UUID) -> LegalGuardian:
    g = db.get(LegalGuardian, guardian_id)
    if g is None or g.contact_id != contact.id:
        raise not_found()
    return g


def set_consent(db: Session, contact: Contact, body: ConsentIn, actor: Actor) -> None:
    if body.version != contact.version:
        raise conflict()
    if body.consent_on is not None and body.consent_on > berlin_today():
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"consent_on": "Datum liegt in der Zukunft"})
    old = contact.guardian_consent_on
    if old == body.consent_on:
        return
    contact.guardian_consent_on, contact.updated_by = body.consent_on, actor.user_id
    db.flush()
    _history(db, contact, "guardian_consent_on", old.isoformat() if old else None,
             body.consent_on.isoformat() if body.consent_on else None, actor)  # fmt: skip
    audit.record(db, "members.guardian.consent_changed", actor, object_type="contact", object_id=contact.id)


def from_application(
    db: Session, contact: Contact, name: str, email: str | None, consent_on: date | None, actor: Actor
) -> LegalGuardian:
    """Vertretung aus einem Aufnahmeantrag (W-6): frei erfasst, Zustimmung am Tag der Bestätigung."""
    g = add_guardian(db, contact, GuardianIn(name=name, email=email), actor)
    if consent_on is not None:
        contact.guardian_consent_on = consent_on
        _history(db, contact, "guardian_consent_on", None, consent_on.isoformat(), actor)
    return g


def erase_for(db: Session, contact_id: uuid.UUID) -> int:
    """Beim Anonymisieren: eigene Vertretungen löschen. Verknüpfungen, in denen der Kontakt selbst Vertretung ist,
    bleiben und zeigen den anonymisierten Kontakt."""
    rows = guardians_of(db, contact_id)
    for g in rows:
        db.delete(g)
    return len(rows)
