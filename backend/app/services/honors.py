"""Ehrungen und Mitgliedsjubiläen (0.7.5, V-M-04, Entscheidungen I-5 bis I-7).

Ehrungsarten sind Stammdaten wie die Funktionen (Name, optional „ab X Jahren Mitgliedschaft“). Je Kontakt werden
Ehrungen mit Art, Datum der Verleihung und Bemerkung geführt; mehrere sind möglich, jede Änderung steht in der Historie.
Die Jubiläumsliste nennt Mitglieder, deren Mitgliedschaft im Zeitraum 10, 25, 40, 50 oder 60 Jahre (einstellbar) alt
wird. Grundlage ist das anrechenbare Eintrittsdatum, sonst das Eintrittsdatum.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.models import Contact, ContactHonor, HonorType, MemberStatusHistory, Setting
from app.services import audit
from app.services.audit import Actor
from app.services.member_lists import birthday_in, check_birthday_range, list_name

SETTINGS_KEY = "members.jubilees"
DEFAULT_JUBILEE_YEARS = [10, 25, 40, 50, 60]
MAX_JUBILEE_YEARS = 20


class HonorTypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    min_years: int | None = Field(default=None, ge=1, le=100)
    active: bool = True
    sort_order: int = Field(default=0, ge=0, le=9999)


class HonorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    honor_type_id: uuid.UUID
    awarded_on: date
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return (v.strip() or None) if isinstance(v, str) else v


class CreditedEntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credited_entry_date: date | None = None
    version: int


class JubileeSettings(BaseModel):
    years: list[int] = Field(default_factory=lambda: list(DEFAULT_JUBILEE_YEARS))


class JubileeSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    years: list[int] = Field(max_length=MAX_JUBILEE_YEARS)
    version: int

    @field_validator("years")
    @classmethod
    def _years(cls, v: list[int]) -> list[int]:
        if not v:
            raise ValueError("Mindestens ein Jubiläumsjahr")
        if any(y < 1 or y > 100 for y in v):
            raise ValueError("Jahre zwischen 1 und 100")
        return sorted(set(v))


# ------------------------------------------------------------------------------------------- Ehrungsarten


def list_types(db: Session) -> list[HonorType]:
    return list(db.execute(select(HonorType).order_by(HonorType.sort_order, func.lower(HonorType.name))).scalars())


def usage_counts(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(select(ContactHonor.honor_type_id, func.count()).group_by(ContactHonor.honor_type_id)).all()
    return {tid: n for tid, n in rows}


def save_type(db: Session, t: HonorType | None, version: int | None, body: HonorTypeIn, actor: Actor) -> HonorType:
    name = body.name.strip()
    if not name:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"name": "Pflichtfeld"})
    other = db.execute(select(HonorType).where(func.lower(HonorType.name) == name.lower())).scalar_one_or_none()
    if other is not None and (t is None or other.id != t.id):
        raise bad_request("Eine Ehrungsart mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"})
    if t is None:
        t = HonorType(id=uuid7(), created_by=actor.user_id)
        db.add(t)
        action = "members.honor_type.created"
    else:
        if version != t.version:
            raise conflict()
        action = "members.honor_type.changed"
    t.name, t.min_years, t.active, t.sort_order = name, body.min_years, body.active, body.sort_order
    db.flush()
    audit.record(db, action, actor, object_type="honor_type", object_id=t.id, details={"name": name})
    return t


def get_type(db: Session, type_id: uuid.UUID) -> HonorType:
    t = db.get(HonorType, type_id)
    if t is None:
        raise not_found()
    return t


def delete_type(db: Session, t: HonorType, version: int, actor: Actor) -> None:
    if version != t.version:
        raise conflict()
    if usage_counts(db).get(t.id):
        raise bad_request("Die Ehrungsart wurde bereits verliehen. Bitte stattdessen deaktivieren.")
    audit.record(db, "members.honor_type.deleted", actor, object_type="honor_type", object_id=t.id,
                 details={"name": t.name})  # fmt: skip
    db.delete(t)


# ---------------------------------------------------------------------------------------- Ehrungen am Kontakt


def describe(t: HonorType, awarded_on: date) -> str:
    return f"{t.name} ({awarded_on:%d.%m.%Y})"


def _history(db: Session, contact: Contact, field: str, old: str | None, new: str | None, actor: Actor) -> None:
    db.add(MemberStatusHistory(contact_id=contact.id, changed_by=actor.user_id, field=field, old_value=old,
                               new_value=new))  # fmt: skip


def contact_honors(db: Session, contact_id: uuid.UUID) -> list[ContactHonor]:
    return list(
        db.execute(
            select(ContactHonor)
            .where(ContactHonor.contact_id == contact_id)
            .order_by(ContactHonor.awarded_on.desc(), ContactHonor.created_at)
        ).scalars()
    )


def _validate(db: Session, body: HonorIn, current: ContactHonor | None) -> HonorType:
    t = db.get(HonorType, body.honor_type_id)
    errors: dict[str, str] = {}
    if t is None:
        errors["honor_type_id"] = "Unbekannte Ehrungsart"
    elif not t.active and (current is None or current.honor_type_id != t.id):
        errors["honor_type_id"] = "Die Ehrungsart ist deaktiviert"
    if body.awarded_on > berlin_today():
        errors["awarded_on"] = "Datum liegt in der Zukunft"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert t is not None
    return t


def add_honor(db: Session, contact: Contact, body: HonorIn, actor: Actor) -> ContactHonor:
    if contact.anonymized_at is not None:
        raise bad_request("Der Kontakt ist anonymisiert.")
    t = _validate(db, body, None)
    h = ContactHonor(id=uuid7(), contact_id=contact.id, honor_type_id=t.id, awarded_on=body.awarded_on,
                     note=body.note, created_by=actor.user_id)  # fmt: skip
    db.add(h)
    _history(db, contact, "honor", None, describe(t, body.awarded_on), actor)
    db.flush()
    audit.record(db, "members.honor.awarded", actor, object_type="contact", object_id=contact.id,
                 details={"honor": t.name})  # fmt: skip
    return h


def update_honor(
    db: Session, contact: Contact, h: ContactHonor, version: int, body: HonorIn, actor: Actor
) -> ContactHonor:
    if version != h.version:
        raise conflict()
    old = describe(h.honor_type, h.awarded_on)
    t = _validate(db, body, h)
    h.honor_type_id, h.awarded_on, h.note = t.id, body.awarded_on, body.note
    db.flush()
    db.refresh(h)
    new = describe(t, h.awarded_on)
    if new != old:
        _history(db, contact, "honor", old, new, actor)
    audit.record(db, "members.honor.changed", actor, object_type="contact", object_id=contact.id,
                 details={"honor": t.name})  # fmt: skip
    return h


def remove_honor(db: Session, contact: Contact, h: ContactHonor, version: int, actor: Actor) -> None:
    if version != h.version:
        raise conflict()
    _history(db, contact, "honor", describe(h.honor_type, h.awarded_on), None, actor)
    audit.record(db, "members.honor.removed", actor, object_type="contact", object_id=contact.id,
                 details={"honor": h.honor_type.name})  # fmt: skip
    db.delete(h)


def get_honor(db: Session, contact: Contact, honor_id: uuid.UUID) -> ContactHonor:
    h = db.get(ContactHonor, honor_id)
    if h is None or h.contact_id != contact.id:
        raise not_found()
    return h


def set_credited_entry(db: Session, contact: Contact, body: CreditedEntryIn, actor: Actor) -> None:
    """Anrechenbares Eintrittsdatum (I-7), z. B. bei Wiedereintritt nach Unterbrechung."""
    if body.version != contact.version:
        raise conflict()
    if body.credited_entry_date is not None and body.credited_entry_date > berlin_today():
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.",
                          {"credited_entry_date": "Datum liegt in der Zukunft"})  # fmt: skip
    old = contact.credited_entry_date
    if old == body.credited_entry_date:
        return
    contact.credited_entry_date, contact.updated_by = body.credited_entry_date, actor.user_id
    db.flush()
    _history(db, contact, "credited_entry_date", old.isoformat() if old else None,
             body.credited_entry_date.isoformat() if body.credited_entry_date else None, actor)  # fmt: skip
    audit.record(db, "members.credited_entry_changed", actor, object_type="contact", object_id=contact.id)


# --------------------------------------------------------------------------------------------- Jubiläen


def get_settings(db: Session) -> JubileeSettings:
    row = db.get(Setting, SETTINGS_KEY)
    if row is None or not isinstance(row.value, dict):
        return JubileeSettings()
    return JubileeSettings.model_validate(row.value)


def settings_version(db: Session) -> int:
    row = db.get(Setting, SETTINGS_KEY)
    return row.version if row is not None else 0


def save_settings(db: Session, body: JubileeSettingsIn, actor: Actor) -> None:
    row = db.execute(select(Setting).where(Setting.key == SETTINGS_KEY).with_for_update()).scalar_one_or_none()
    if (row.version if row else 0) != body.version:
        raise conflict("Die Einstellungen wurden inzwischen geändert. Bitte neu laden.")
    before = get_settings(db).years
    value = JubileeSettings(years=body.years).model_dump()
    if row is None:
        db.add(Setting(key=SETTINGS_KEY, value=value, updated_by=actor.user_id))
    else:
        row.value, row.updated_by = value, actor.user_id
    db.flush()
    audit.record(db, "members.jubilee_settings_changed", actor, object_type="setting",
                 details={"before": before, "after": body.years})  # fmt: skip


def membership_start(c: Contact) -> date | None:
    return c.credited_entry_date or c.entry_date


@dataclass
class JubileeRow:
    day: date
    contact: Contact
    years: int
    honors: list[str]
    #: aktive Ehrungsarten, deren Mindestdauer erreicht ist und die die Person noch nicht hat
    possible: list[str]


def default_range(today: date) -> tuple[date, date]:
    return date(today.year, 1, 1), date(today.year, 12, 31)


def jubilee_rows(
    db: Session, contacts: Sequence[Contact], date_from: date, date_to: date, years: Sequence[int]
) -> list[JubileeRow]:
    """Jubiläen im Zeitraum (höchstens 366 Tage). Es zählen nur Mitglieder, die am Jubiläumstag Mitglied sind."""
    check_birthday_range(date_from, date_to)
    wanted = set(years)
    found: list[tuple[date, Contact, int]] = []
    for c in contacts:
        start = membership_start(c)
        if not c.is_member or start is None:
            continue
        for year in range(date_from.year, date_to.year + 1):
            n = year - start.year
            day = birthday_in(start, year)
            if n in wanted and date_from <= day <= date_to and (c.exit_date is None or c.exit_date >= day):
                found.append((day, c, n))
    found.sort(key=lambda r: (r[0], r[1].last_name.lower(), (r[1].first_name or "").lower()))
    ids = [c.id for _, c, _ in found]
    awarded: dict[uuid.UUID, list[ContactHonor]] = {}
    if ids:
        for h in db.execute(
            select(ContactHonor).where(ContactHonor.contact_id.in_(ids)).order_by(ContactHonor.awarded_on)
        ).scalars():
            awarded.setdefault(h.contact_id, []).append(h)
    types = [t for t in list_types(db) if t.active and t.min_years is not None]
    out = []
    for day, c, n in found:
        own = awarded.get(c.id, [])
        have = {h.honor_type_id for h in own}
        out.append(JubileeRow(
            day, c, n, [describe(h.honor_type, h.awarded_on) for h in own],
            [t.name for t in types if t.min_years is not None and t.min_years <= n and t.id not in have],
        ))  # fmt: skip
    return out


def jubilee_table(rows: Sequence[JubileeRow]) -> tuple[list[str], list[list[str]]]:
    headers = ["Jubiläum am", "Jahre", "Name", "Nr.", "Verliehene Ehrungen", "Mögliche Ehrung"]
    return headers, [
        [r.day.strftime("%d.%m.%Y"), str(r.years), list_name(r.contact), r.contact.number or "",
         "; ".join(r.honors), ", ".join(r.possible)]
        for r in rows
    ]  # fmt: skip


@dataclass
class HonorRow:
    honor: ContactHonor
    contact: Contact


def honor_rows(
    db: Session,
    contacts: Sequence[Contact],
    honor_type_id: uuid.UUID | None,
    date_from: date | None,
    date_to: date | None,
) -> list[HonorRow]:
    by_id = {c.id: c for c in contacts}
    if not by_id:
        return []
    stmt = select(ContactHonor).where(ContactHonor.contact_id.in_(list(by_id)))
    if honor_type_id is not None:
        stmt = stmt.where(ContactHonor.honor_type_id == honor_type_id)
    if date_from is not None:
        stmt = stmt.where(ContactHonor.awarded_on >= date_from)
    if date_to is not None:
        stmt = stmt.where(ContactHonor.awarded_on <= date_to)
    rows = [HonorRow(h, by_id[h.contact_id]) for h in db.execute(stmt).scalars()]
    rows.sort(key=lambda r: (r.honor.awarded_on, r.contact.last_name.lower(), (r.contact.first_name or "").lower()))
    return rows


def honor_table(rows: Sequence[HonorRow]) -> tuple[list[str], list[list[str]]]:
    headers = ["Verliehen am", "Ehrung", "Name", "Nr.", "Bemerkung"]
    return headers, [
        [r.honor.awarded_on.strftime("%d.%m.%Y"), r.honor.honor_type.name, list_name(r.contact),
         r.contact.number or "", r.honor.note or ""]
        for r in rows
    ]  # fmt: skip
