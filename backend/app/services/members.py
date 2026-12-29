"""Kontakte und Mitglieder: Anlage, Änderung, Nummernvergabe, Status, Historie (V-M-01 bis V-M-03).

Grundsätze:

* Nummern sind eindeutig und werden nie wiederverwendet (``number_history``). Eine Nummer gehört für immer
  zu dem Kontakt, dem sie zuerst gegeben wurde.
* Der Status eines Mitglieds wird nur aus Eintritt, Austritt und Archivierung berechnet. AKTIVVON und
  AKTIVBIS sind als Datum gespeichert, historisiert, filter- und exportierbar, damit sie später
  ausgewertet werden können (OE-05); auf den Status wirken sie nicht.
* FAMILIENSTATUS ist ein Schlüssel aus WISO (0–4, ``MARITAL_STATUS_LABELS``). Importierte unbekannte
  Werte bleiben erhalten; in der Anwendung sind nur die Schlüssel wählbar.
* Zusatzfelder (INDIVIDUELL1–20) werden als Text gehalten. Geprüft werden nur Werte, die in der Anwendung
  geändert werden; importierte Originalwerte bleiben unverändert erhalten.
* Archivieren statt Löschen (V-M-03). Archivierte Kontakte sind schreibgeschützt.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, and_, case, extract, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.models import (
    Contact,
    ContactFunction,
    ContactGroup,
    ContactHonor,
    ContactPerson,
    CustomFieldDef,
    HouseholdMember,
    LegalGuardian,
    MemberGroup,
    MemberStatusHistory,
    NumberHistory,
    Setting,
)
from app.models.members import CUSTOM_FIELD_SLOTS
from app.services import audit
from app.services.audit import Actor

# ------------------------------------------------------------------------------------------ Felder

#: Textfelder des Kontakts mit der zugehörigen WISO-Spalte (V-I-02)
CONTACT_TEXT_FIELDS: tuple[tuple[str, str], ...] = (
    ("NUMMER", "number"),
    ("DEBITORENNUMMER", "debtor_number"),
    ("ART", "art_raw"),
    ("ANREDE", "salutation"),
    ("TITEL", "title"),
    ("NACHNAMEFIRMA", "last_name"),
    ("VORNAME", "first_name"),
    ("ZUSATZ", "name_addition"),
    ("STRASSE", "street"),
    ("LAND", "country"),
    ("PLZ", "postal_code"),
    ("ORT", "city"),
    ("TELEFON1", "phone1"),
    ("TELEFON2", "phone2"),
    ("FAX", "fax"),
    ("MOBILTELEFON", "mobile"),
    ("EMAIL", "email"),
    ("WEBSEITE", "website"),
    ("FAMILIENSTATUS", "marital_status"),
)
CONTACT_DATE_FIELDS: tuple[tuple[str, str], ...] = (
    ("GEBURTSTAG", "birth_date"),
    ("EINTRITTSDATUM", "entry_date"),
    ("AUSTRITTSDATUM", "exit_date"),
    ("AKTIVVON", "active_from"),
    ("AKTIVBIS", "active_to"),
)
PERSON_FIELDS: tuple[tuple[str, str], ...] = (
    ("ANSPRECHPARTNER ANREDE", "salutation"),
    ("ANSPRECHPARTNER TITEL", "title"),
    ("ANSPRECHPARTNER NACHNAME", "last_name"),
    ("ANSPRECHPARTNER VORNAME", "first_name"),
    ("ANSPRECHPARTNER POSITION", "function"),
    ("ANSPRECHPARTNER TELEFON1", "phone1"),
    ("ANSPRECHPARTNER TELEFON2", "phone2"),
    ("ANSPRECHPARTNER FAX", "fax"),
    ("ANSPRECHPARTNER MOBILTELEFON", "mobile"),
    ("ANSPRECHPARTNER EMAIL", "email"),
)
PERSON_ATTRS = tuple(a for _, a in PERSON_FIELDS)
EDITABLE_TEXT = (
    *(a for _, a in CONTACT_TEXT_FIELDS if a not in ("number", "art_raw")),
    "district",
    # E-Rechnung (0.3.8): Käuferreferenz bzw. Leitweg-ID und Empfangsadresse
    "einvoice_buyer_reference",
    "einvoice_email",
)
EDITABLE_DATES = tuple(a for _, a in CONTACT_DATE_FIELDS)
#: Mitgliedschaftsangaben mit fachlicher Historie (member_status_history)
TRACKED = ("is_member", "kind", "number", "entry_date", "exit_date", "active_from", "active_to")


def max_length(model: type, attr: str) -> int | None:
    return getattr(model.__table__.c[attr].type, "length", None)  # type: ignore[attr-defined]


#: WISO FAMILIENSTATUS (Angabe des Vereins vom 21.12.2026, OE-05)
MARITAL_STATUS_LABELS: dict[str, str] = {
    "0": "keine Angabe",
    "1": "ledig",
    "2": "verheiratet",
    "3": "geschieden",
    "4": "verwitwet",
}

# ------------------------------------------------------------------------------------------ Status

STATUSES = ("active", "future", "exited", "unknown", "archived", "contact")
STATUS_LABELS = {
    "active": "aktiv",
    "future": "zukünftig",
    "exited": "ausgetreten",
    "unknown": "ohne Eintrittsdatum",
    "archived": "archiviert",
    "contact": "Kontakt (kein Mitglied)",
}


def status_of(c: Contact, today: date | None = None) -> str:
    today = today or berlin_today()
    if c.archived_at is not None:
        return "archived"
    if not c.is_member:
        return "contact"
    if c.exit_date is not None and c.exit_date < today:
        return "exited"
    if c.entry_date is None:
        return "unknown"
    if c.entry_date > today:
        return "future"
    return "active"


def status_expr(today: date) -> ColumnElement[str]:
    return case(
        (Contact.archived_at.is_not(None), "archived"),
        (Contact.is_member.is_(False), "contact"),
        (and_(Contact.exit_date.is_not(None), Contact.exit_date < today), "exited"),
        (Contact.entry_date.is_(None), "unknown"),
        (Contact.entry_date > today, "future"),
        else_="active",
    )


# ------------------------------------------------------------------------------------- Nummernkreis

NUMBER_SETTING = "member_numbers"


def _group(digits: str) -> str:
    """Tausenderpunkte von rechts: ``10081`` → ``10.081``."""
    parts: list[str] = []
    while len(digits) > 3:
        parts.insert(0, digits[-3:])
        digits = digits[:-3]
    parts.insert(0, digits)
    return ".".join(parts)


class NumberRange(BaseModel):
    """Mitgliedsnummernkreis (V-M-03).

    Entscheidung OE-08 (21.12.2026): Die Nummern behalten die Schreibweise aus WISO mit Tausenderpunkt
    („10.081“). Ob Nummern automatisch oder von Hand vergeben werden, legt der Verein in sys →
    Vereinseinstellungen fest; voreingestellt ist die Vergabe von Hand.
    """

    model_config = ConfigDict(extra="forbid")
    auto: bool = False
    prefix: str = Field(default="", max_length=10, pattern=r"^[A-Za-z0-9-]*$")
    next: int = Field(default=1, ge=1, le=999_999_999)
    width: int = Field(default=0, ge=0, le=12)
    grouping: bool = True  # Tausenderpunkt wie in WISO MeinVerein

    def format(self, n: int) -> str:
        digits = str(n).zfill(self.width)
        return f"{self.prefix}{_group(digits) if self.grouping else digits}"

    def parse(self, number: str) -> int | None:
        """Zahlenwert einer Nummer in der Schreibweise dieses Nummernkreises, sonst ``None``."""
        if not number.startswith(self.prefix):
            return None
        rest = number[len(self.prefix) :]
        pattern = r"\d{1,3}(?:\.\d{3})*" if self.grouping else r"\d+"
        return int(rest.replace(".", "")) if re.fullmatch(pattern, rest) else None

    def highest(self, numbers: Iterable[str]) -> int | None:
        values = [v for n in numbers if (v := self.parse(n)) is not None]
        return max(values) if values else None


def get_number_range(db: Session, *, lock: bool = False) -> tuple[NumberRange, int]:
    stmt = select(Setting).where(Setting.key == NUMBER_SETTING)
    row = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    if row is None or not isinstance(row.value, dict):
        return NumberRange(), 0
    return NumberRange.model_validate(row.value), row.version


def save_number_range(db: Session, value: NumberRange, user_id: uuid.UUID | None) -> None:
    row = db.get(Setting, NUMBER_SETTING)
    if row is None:
        db.add(Setting(key=NUMBER_SETTING, value=value.model_dump(), updated_by=user_id))
    else:
        row.value = value.model_dump()
        row.updated_by = user_id
    db.flush()


def highest_number(db: Session, rng: NumberRange) -> int | None:
    """Höchste je vergebene Nummer in der Schreibweise des Nummernkreises (auch importierte)."""
    stmt = select(NumberHistory.number)
    if rng.prefix:
        stmt = stmt.where(NumberHistory.number.startswith(rng.prefix, autoescape=True))
    return rng.highest(db.execute(stmt).scalars())


def next_free_number(db: Session) -> str:
    """Nächste Nummer oberhalb der höchsten vergebenen Nummer (frühestens „nächste Nummer“ der Einstellung).

    Lücken werden nicht aufgefüllt, Nummern nie wiederverwendet. Sperrt die Einstellung bis zum Ende der
    Transaktion, damit gleichzeitige Vergaben nicht dieselbe Nummer erhalten.
    """
    rng, _ = get_number_range(db, lock=True)
    if not rng.auto:
        raise bad_request("Die automatische Nummernvergabe ist nicht eingeschaltet.")
    highest = highest_number(db, rng)
    n = max(rng.next, highest + 1 if highest is not None else 1)
    while db.get(NumberHistory, rng.format(n)) is not None:
        n += 1
    number = rng.format(n)
    save_number_range(db, rng.model_copy(update={"next": n + 1}), None)
    return number


def number_owner(db: Session, number: str) -> uuid.UUID | None:
    hist = db.get(NumberHistory, number)
    return hist.contact_id if hist else None


def set_number(db: Session, contact: Contact, number: str | None, source: str) -> None:
    """Nummer setzen; bereits (auch früher) an andere Kontakte vergebene Nummern werden abgelehnt."""
    if number == contact.number:
        return
    if number is not None:
        owner = number_owner(db, number)
        if owner is not None and owner != contact.id:
            raise bad_request(
                f"Die Nummer {number} wurde bereits vergeben und wird nicht wiederverwendet.",
                {"number": "Nummer bereits vergeben"},
                code="number_taken",
            )
        if owner is None:
            db.flush()  # Kontakt vor dem Nummernnachweis schreiben (Fremdschlüssel)
            db.add(NumberHistory(number=number, contact_id=contact.id, source=source))
    contact.number = number


# ------------------------------------------------------------------------------------- Zusatzfelder

CUSTOM_TYPE_LABELS = {"text": "Text", "date": "Datum", "number": "Zahl", "choice": "Auswahl", "bool": "Ja/Nein"}
_NUMBER = re.compile(r"-?\d{1,15}(,\d{1,6})?")
_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")


def custom_value_error(field_type: str, value: str, choices: Sequence[str]) -> str | None:
    """Prüft einen Zusatzfeldwert gegen seinen Typ. Leere Werte sind immer zulässig (Pflicht separat)."""
    if value == "":
        return None
    if field_type == "date":
        m = _DATE.fullmatch(value)
        if not m:
            return "Datum im Format TT.MM.JJJJ erwartet"
        try:
            date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return "Kein gültiges Kalenderdatum"
    elif field_type == "number" and not _NUMBER.fullmatch(value):
        return "Zahl erwartet (Dezimalkomma, z. B. 12,50)"
    elif field_type == "choice" and value not in choices:
        return "Wert ist keine der festgelegten Auswahlmöglichkeiten"
    elif field_type == "bool" and value not in ("Ja", "Nein"):
        return "„Ja“ oder „Nein“ erwartet"
    return None


def custom_defs(db: Session) -> dict[int, CustomFieldDef]:
    return {d.slot: d for d in db.execute(select(CustomFieldDef).order_by(CustomFieldDef.slot)).scalars()}


def check_custom_values(db: Session, new: dict[str, str], old: dict[str, str]) -> dict[str, str]:
    """Geänderte Zusatzfeldwerte prüfen; Pflichtfelder müssen gefüllt sein. Gibt die bereinigten Werte zurück."""
    allowed = {str(i) for i in range(1, CUSTOM_FIELD_SLOTS + 1)}
    unknown = set(new) - allowed
    if unknown:
        raise bad_request("Unbekannte Zusatzfelder: " + ", ".join(sorted(unknown)))
    defs = custom_defs(db)
    errors: dict[str, str] = {}
    result = {k: v for k, v in new.items() if v != ""}
    for slot_s in sorted(allowed, key=int):
        d = defs.get(int(slot_s))
        value = new.get(slot_s, "")
        if d is None or not d.active:
            continue
        if value != old.get(slot_s, "") and (msg := custom_value_error(d.field_type, value, d.choices)):
            errors[f"custom_values.{slot_s}"] = msg
        if d.required and value.strip() == "":
            errors[f"custom_values.{slot_s}"] = "Pflichtfeld"
    for slot_s, value in new.items():
        if len(value) > 2000 and value != old.get(slot_s):
            errors[f"custom_values.{slot_s}"] = "Höchstens 2000 Zeichen"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Zusatzfelder.", errors)
    return result


# ------------------------------------------------------------------------------------ Eingabemodell


class ContactPersonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_primary: bool = False
    salutation: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    last_name: str | None = Field(default=None, max_length=500)
    first_name: str | None = Field(default=None, max_length=500)
    function: str | None = Field(default=None, max_length=500)
    phone1: str | None = Field(default=None, max_length=200)
    phone2: str | None = Field(default=None, max_length=200)
    fax: str | None = Field(default=None, max_length=200)
    mobile: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=500)


class ContactIn(BaseModel):
    """Vollständige Angaben eines Kontakts aus der Maske. Leere Zeichenketten werden zu „nicht angegeben“."""

    model_config = ConfigDict(extra="forbid")
    kind: str = Field(default="person", pattern="^(person|organization)$")
    is_member: bool = True
    number: str | None = Field(default=None, max_length=50)
    assign_number: bool = False  # Nummer aus dem Nummernkreis vergeben
    debtor_number: str | None = Field(default=None, max_length=50)
    salutation: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    last_name: str = Field(min_length=1, max_length=500)
    first_name: str | None = Field(default=None, max_length=500)
    name_addition: str | None = Field(default=None, max_length=500)
    street: str | None = Field(default=None, max_length=500)
    country: str | None = Field(default=None, max_length=200)
    postal_code: str | None = Field(default=None, max_length=50)
    city: str | None = Field(default=None, max_length=500)
    district: str | None = Field(default=None, max_length=200)
    # E-Rechnung (0.3.8, S-5): Vorgabe für Rechnungen über Erlöse an diesen Kontakt
    #: „default“ = Vorgabe des Vereins (OE-22); None = keine E-Rechnung
    einvoice_format: Literal["xrechnung", "zugferd", "default"] | None = None
    einvoice_buyer_reference: str | None = Field(default=None, max_length=200)
    einvoice_email: str | None = Field(default=None, max_length=320)
    phone1: str | None = Field(default=None, max_length=200)
    phone2: str | None = Field(default=None, max_length=200)
    fax: str | None = Field(default=None, max_length=200)
    mobile: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=500)
    website: str | None = Field(default=None, max_length=500)
    birth_date: date | None = None
    marital_status: str | None = Field(default=None, max_length=200)
    entry_date: date | None = None
    exit_date: date | None = None
    active_from: date | None = None
    active_to: date | None = None
    notes: str | None = Field(default=None, max_length=20_000)
    custom_values: dict[str, str] = Field(default_factory=dict)
    contact_persons: list[ContactPersonIn] = Field(default_factory=list, max_length=20)


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip()
    return v or None


def _validate(body: ContactIn) -> dict[str, str]:
    errors: dict[str, str] = {}
    if body.email and _clean(body.email) and not _EMAIL.fullmatch(body.email.strip()):
        errors["email"] = "Keine gültige E-Mail-Adresse"
    if body.einvoice_email and _clean(body.einvoice_email) and not _EMAIL.fullmatch(body.einvoice_email.strip()):
        errors["einvoice_email"] = "Keine gültige E-Mail-Adresse"
    if body.entry_date and body.exit_date and body.exit_date < body.entry_date:
        errors["exit_date"] = "Austritt liegt vor dem Eintritt"
    if body.active_from and body.active_to and body.active_to < body.active_from:
        errors["active_to"] = "„Aktiv bis“ liegt vor „Aktiv von“"
    if body.birth_date and body.birth_date > berlin_today():
        errors["birth_date"] = "Geburtsdatum liegt in der Zukunft"
    if sum(1 for p in body.contact_persons if p.is_primary) > 1:
        errors["contact_persons"] = "Höchstens ein primärer Ansprechpartner"
    for i, p in enumerate(body.contact_persons):
        if p.email and _clean(p.email) and not _EMAIL.fullmatch(p.email.strip()):
            errors[f"contact_persons.{i}.email"] = "Keine gültige E-Mail-Adresse"
    if body.number and body.assign_number:
        errors["number"] = "Entweder eine Nummer eingeben oder automatisch vergeben"
    if not _clean(body.last_name):
        errors["last_name"] = "Pflichtfeld"
    return errors


def _snapshot(c: Contact) -> dict[str, Any]:
    return {a: getattr(c, a) for a in TRACKED} | {"archived": c.archived_at is not None}


def _fmt(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "ja" if v else "nein"
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def record_history(
    db: Session,
    contact: Contact,
    before: dict[str, Any],
    user_id: uuid.UUID | None,
    *,
    reason: str | None = None,
    import_batch_id: uuid.UUID | None = None,
) -> list[str]:
    after = _snapshot(contact)
    changed = [k for k in after if before.get(k) != after[k]]
    for k in changed:
        db.add(
            MemberStatusHistory(
                contact_id=contact.id,
                changed_by=user_id,
                field=k,
                old_value=_fmt(before.get(k)),
                new_value=_fmt(after[k]),
                reason=reason,
                import_batch_id=import_batch_id,
            )
        )
    return changed


def _apply_persons(db: Session, contact: Contact, persons: list[ContactPersonIn]) -> None:
    if contact.contact_persons:
        # Alte Einträge zuerst entfernen: der eindeutige Index „ein primärer Ansprechpartner“ gilt sofort
        contact.contact_persons.clear()
        db.flush()
    has_primary = any(p.is_primary for p in persons)
    for i, p in enumerate(persons):
        values = {a: _clean(getattr(p, a)) for a in PERSON_ATTRS}
        if not any(values.values()):
            continue
        contact.contact_persons.append(
            ContactPerson(position=i, is_primary=p.is_primary or (not has_primary and i == 0), **values)
        )


_COMPARED = (
    *EDITABLE_TEXT,
    *EDITABLE_DATES,
    "kind",
    "is_member",
    "notes",
    "number",
    "custom_values",
    "einvoice_format",
)


def _persons_key(contact: Contact) -> list[tuple]:
    return [(p.is_primary, *(getattr(p, a) for a in PERSON_ATTRS)) for p in contact.contact_persons]


def _apply(db: Session, contact: Contact, body: ContactIn, actor: Actor) -> list[str]:
    """Übernimmt die Angaben; gibt die geänderten Felder zurück (nur Namen, keine Werte)."""
    errors = _validate(body)
    marital = _clean(body.marital_status)
    if marital is not None and marital != contact.marital_status and marital not in MARITAL_STATUS_LABELS:
        errors["marital_status"] = "Unzulässiger Familienstatus"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    before = {a: getattr(contact, a) for a in _COMPARED}
    persons_before = _persons_key(contact)
    contact.custom_values = check_custom_values(db, body.custom_values, dict(contact.custom_values or {}))
    contact.kind = body.kind
    contact.is_member = body.is_member
    for a in EDITABLE_TEXT:
        setattr(contact, a, _clean(getattr(body, a)))
    for a in EDITABLE_DATES:
        setattr(contact, a, getattr(body, a))
    contact.notes = _clean(body.notes)
    contact.einvoice_format = body.einvoice_format
    _apply_persons(db, contact, body.contact_persons)
    contact.updated_by = actor.user_id
    if contact not in db:
        db.add(contact)
    if body.assign_number:
        set_number(db, contact, next_free_number(db), "auto")
    else:
        set_number(db, contact, _clean(body.number), "manual")
    changed = [a for a in _COMPARED if getattr(contact, a) != before[a]]
    if _persons_key(contact) != persons_before:
        changed.append("contact_persons")
    return changed


def create_contact(db: Session, body: ContactIn, actor: Actor) -> Contact:
    contact = Contact(id=uuid7(), created_by=actor.user_id, custom_values={}, last_name="")
    before = {a: None for a in TRACKED} | {"archived": False, "is_member": False}
    _apply(db, contact, body, actor)
    db.flush()
    record_history(db, contact, before, actor.user_id)
    audit.record(
        db,
        "member.created" if contact.is_member else "contact.created",
        actor,
        object_type="contact",
        object_id=contact.id,
    )
    return contact


def get_contact(db: Session, contact_id: uuid.UUID, *, for_update: bool = False) -> Contact:
    stmt = select(Contact).where(Contact.id == contact_id)
    contact = db.execute(stmt.with_for_update() if for_update else stmt).scalar_one_or_none()
    if contact is None:
        raise not_found()
    return contact


def update_contact(db: Session, contact: Contact, version: int, body: ContactIn, actor: Actor) -> list[str]:
    if contact.version != version:
        raise conflict()
    if contact.archived_at is not None:
        raise bad_request("Archivierte Kontakte können nicht geändert werden. Bitte zuerst wiederherstellen.")
    before = _snapshot(contact)
    changed = _apply(db, contact, body, actor)
    if not changed:
        return []
    db.flush()
    record_history(db, contact, before, actor.user_id)
    audit.record(db, "contact.updated", actor, object_type="contact", object_id=contact.id, details={"fields": changed})
    return changed


def archive_contact(db: Session, contact: Contact, version: int, reason: str, actor: Actor) -> None:
    if contact.version != version:
        raise conflict()
    if contact.archived_at is not None:
        raise bad_request("Der Kontakt ist bereits archiviert.")
    before = _snapshot(contact)
    contact.archived_at = utcnow()
    contact.archived_by = actor.user_id
    contact.archive_reason = reason
    contact.updated_by = actor.user_id
    db.flush()
    record_history(db, contact, before, actor.user_id, reason=reason)
    audit.record(db, "contact.archived", actor, object_type="contact", object_id=contact.id)


def restore_contact(db: Session, contact: Contact, version: int, reason: str, actor: Actor) -> None:
    if contact.version != version:
        raise conflict()
    if contact.archived_at is None:
        raise bad_request("Der Kontakt ist nicht archiviert.")
    if contact.anonymized_at is not None:
        raise bad_request("Anonymisierte Kontakte lassen sich nicht wiederherstellen.")
    before = _snapshot(contact)
    contact.archived_at = None
    contact.archived_by = None
    contact.archive_reason = None
    contact.updated_by = actor.user_id
    db.flush()
    record_history(db, contact, before, actor.user_id, reason=reason)
    audit.record(db, "contact.restored", actor, object_type="contact", object_id=contact.id)


# ------------------------------------------------------------------------------------------- Liste

SORTS = {
    "name": (Contact.last_name, Contact.first_name),
    # Reine Nummern („9.999“ vor „10.000“) vor Nummern in anderer Schreibweise
    "number": (
        case((Contact.number.regexp_match(r"^[0-9.]+$"), 0), else_=1),
        func.length(Contact.number),
        Contact.number,
    ),
    "entry_date": (Contact.entry_date,),
    "birth_date": (Contact.birth_date,),
    "city": (Contact.city, Contact.last_name),
    "postal_code": (Contact.postal_code, Contact.last_name),
}
MISSING = {
    "email": or_(Contact.email.is_(None), Contact.email == ""),
    "address": or_(Contact.street.is_(None), Contact.postal_code.is_(None), Contact.city.is_(None)),
    "birth_date": Contact.birth_date.is_(None),
    "entry_date": and_(Contact.is_member.is_(True), Contact.entry_date.is_(None)),
    "number": Contact.number.is_(None),
}
SCOPES = ("members", "contacts", "all")


@dataclass
class ListFilter:
    q: str | None = None
    scope: str = "members"
    statuses: Sequence[str] = ()
    missing: Sequence[str] = ()
    birthday_month: int | None = None
    entry_from: date | None = None
    entry_to: date | None = None
    #: Austrittsdatum von/bis (ab 0.7.2, Sprung aus der Übersicht)
    exit_from: date | None = None
    exit_to: date | None = None
    include_archived: bool = False
    ids: Sequence[uuid.UUID] = ()
    active_on: date | None = None  # AKTIVVON ≤ Stichtag ≤ AKTIVBIS (offene Grenzen gelten als erfüllt)
    active_dates: str | None = None  # "any": AKTIVVON oder AKTIVBIS angegeben, "none": keines von beiden
    function_id: uuid.UUID | None = None  # Funktion, die am heutigen Tag gilt
    #: Gruppe (heute), einschließlich ihrer Untergruppen (0.7.5, I-1)
    group_id: uuid.UUID | None = None
    #: Haushalt: "any" = gehört einem Haushalt an, "none" = keinem (0.7.5, I-2)
    household: str | None = None
    #: Person unter 18 Jahren ohne gesetzliche Vertretung (0.7.5, I-4)
    minor_without_guardian: bool = False
    #: Ehrung erhalten (Art) (0.7.5, I-5)
    honor_type_id: uuid.UUID | None = None


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_conditions(f: ListFilter, today: date) -> list[ColumnElement[bool]]:
    conds: list[ColumnElement[bool]] = []
    if f.scope == "members":
        conds.append(Contact.is_member.is_(True))
    elif f.scope == "contacts":
        conds.append(Contact.is_member.is_(False))
    status = status_expr(today)
    if f.statuses:
        conds.append(status.in_(list(f.statuses)))
    elif not f.include_archived:
        conds.append(Contact.archived_at.is_(None))
    if f.q:
        like = f"%{_escape_like(f.q.strip())}%"
        conds.append(
            or_(
                Contact.last_name.ilike(like, escape="\\"),
                Contact.first_name.ilike(like, escape="\\"),
                Contact.number.ilike(like, escape="\\"),
                Contact.email.ilike(like, escape="\\"),
                Contact.city.ilike(like, escape="\\"),
                Contact.district.ilike(like, escape="\\"),
                Contact.debtor_number.ilike(like, escape="\\"),
                func.concat(Contact.first_name, " ", Contact.last_name).ilike(like, escape="\\"),
            )
        )
    for m in f.missing:
        conds.append(MISSING[m])
    if f.birthday_month:
        conds.append(extract("month", Contact.birth_date) == f.birthday_month)
    if f.entry_from:
        conds.append(Contact.entry_date >= f.entry_from)
    if f.entry_to:
        conds.append(Contact.entry_date <= f.entry_to)
    if f.exit_from:
        conds.append(Contact.exit_date >= f.exit_from)
    if f.exit_to:
        conds.append(Contact.exit_date <= f.exit_to)
    if f.ids:
        conds.append(Contact.id.in_(list(f.ids)))
    if f.active_on:
        conds.append(or_(Contact.active_from.is_(None), Contact.active_from <= f.active_on))
        conds.append(or_(Contact.active_to.is_(None), Contact.active_to >= f.active_on))
        conds.append(or_(Contact.active_from.is_not(None), Contact.active_to.is_not(None)))
    if f.active_dates == "any":
        conds.append(or_(Contact.active_from.is_not(None), Contact.active_to.is_not(None)))
    elif f.active_dates == "none":
        conds.append(and_(Contact.active_from.is_(None), Contact.active_to.is_(None)))
    if f.function_id:
        conds.append(
            select(ContactFunction.id)
            .where(
                ContactFunction.contact_id == Contact.id,
                ContactFunction.function_id == f.function_id,
                or_(ContactFunction.valid_from.is_(None), ContactFunction.valid_from <= today),
                or_(ContactFunction.valid_to.is_(None), ContactFunction.valid_to >= today),
            )
            .exists()
        )
    if f.household in ("any", "none"):
        in_household = select(HouseholdMember.id).where(HouseholdMember.contact_id == Contact.id).exists()
        conds.append(in_household if f.household == "any" else ~in_household)
    if f.minor_without_guardian:
        try:
            cutoff = today.replace(year=today.year - 18)
        except ValueError:  # 29.02.
            cutoff = today.replace(year=today.year - 18, day=28)
        conds.append(Contact.kind == "person")
        conds.append(Contact.birth_date > cutoff)
        conds.append(~select(LegalGuardian.id).where(LegalGuardian.contact_id == Contact.id).exists())
    if f.honor_type_id:
        conds.append(
            select(ContactHonor.id)
            .where(ContactHonor.contact_id == Contact.id, ContactHonor.honor_type_id == f.honor_type_id)
            .exists()
        )
    if f.group_id:
        tree = select(MemberGroup.id).where(MemberGroup.id == f.group_id).cte("group_tree", recursive=True)
        tree = tree.union_all(select(MemberGroup.id).where(MemberGroup.parent_id == tree.c.id))
        conds.append(
            select(ContactGroup.id)
            .where(
                ContactGroup.contact_id == Contact.id,
                ContactGroup.group_id.in_(select(tree.c.id)),
                or_(ContactGroup.valid_from.is_(None), ContactGroup.valid_from <= today),
                or_(ContactGroup.valid_to.is_(None), ContactGroup.valid_to >= today),
            )
            .exists()
        )
    return conds


def list_contacts(
    db: Session, f: ListFilter, *, sort: str = "name", desc: bool = False, offset: int = 0, limit: int | None = 50
) -> tuple[list[Contact], int]:
    today = berlin_today()
    conds = list_conditions(f, today)
    total = db.execute(select(func.count()).select_from(Contact).where(*conds)).scalar_one()
    order = [c.desc().nulls_last() if desc else c.asc().nulls_last() for c in SORTS[sort]]
    stmt = select(Contact).where(*conds).order_by(*order, Contact.id).offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars()), total


def integrity_conflict() -> AppError:
    """Gleichzeitige Vergabe derselben Nummer o. Ä.: verständliche Meldung statt Datenbankfehler."""
    return conflict(
        "Die Nummer oder ein anderer eindeutiger Wert wurde gerade anderweitig vergeben. Bitte erneut speichern."
    )
