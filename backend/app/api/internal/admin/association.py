"""Sys → Vereinseinstellungen: Zusatzfelder INDIVIDUELL1–20, Mitgliedsnummernkreis (V-M-02, V-M-03) und
Dokumenttypen mit Nummernkreisen (0.3.3, Festlegungen S-1 und S-3).

Die Einstellungen enthalten keine Mitgliederdaten. Bei einem Typwechsel wird nur gezählt, wie viele
vorhandene Werte nicht zum neuen Typ passen; die Werte selbst werden nicht angezeigt.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.models import Contact, CustomFieldDef
from app.models.members import CUSTOM_FIELD_SLOTS, CUSTOM_FIELD_TYPES
from app.services import audit, documents
from app.services import members as svc

router = APIRouter(prefix="/admin/association", tags=["Administration: Vereinseinstellungen"])
_manage = require_system("system.association.manage")
_manage_view = require_any_system("system.association.read", "system.association.manage")


class CustomFieldOut(BaseModel):
    slot: int
    defined: bool
    label: str
    field_type: str
    required: bool
    choices: list[str]
    active: bool
    version: int


class CustomFieldIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 0  # 0 = noch nicht festgelegt
    label: str = Field(min_length=1, max_length=100)
    field_type: str
    required: bool = False
    choices: list[str] = Field(default_factory=list, max_length=100)
    active: bool = True

    @field_validator("field_type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in CUSTOM_FIELD_TYPES:
            raise ValueError("Unbekannter Feldtyp")
        return v

    @field_validator("choices")
    @classmethod
    def _choices(cls, v: list[str]) -> list[str]:
        cleaned = [c.strip() for c in v if c.strip()]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Auswahlwerte doppelt")
        if any(len(c) > 200 for c in cleaned):
            raise ValueError("Auswahlwert länger als 200 Zeichen")
        return cleaned


class NumberRangeOut(svc.NumberRange):
    version: int
    preview: str  # nächste automatisch vergebene Nummer
    highest_assigned: str | None  # höchste vergebene Nummer in dieser Schreibweise


class NumberRangeIn(svc.NumberRange):
    version: int


class DocumentNumbersOut(documents.DocumentNumbers):
    version: int
    #: nächste Nummer je Dokumenttyp im laufenden Jahr
    preview: dict[str, str]
    type_labels: dict[str, str]


class DocumentNumbersIn(documents.DocumentNumbers):
    version: int


class AssociationSettings(BaseModel):
    custom_fields: list[CustomFieldOut]
    number_range: NumberRangeOut
    custom_field_types: dict[str, str]
    document_numbers: DocumentNumbersOut


def _fields(db: Session) -> list[CustomFieldOut]:
    defs = svc.custom_defs(db)
    out = []
    for slot in range(1, CUSTOM_FIELD_SLOTS + 1):
        d = defs.get(slot)
        out.append(
            CustomFieldOut(
                slot=slot,
                defined=d is not None,
                label=d.label if d else f"Individuell {slot}",
                field_type=d.field_type if d else "text",
                required=d.required if d else False,
                choices=list(d.choices) if d else [],
                active=d.active if d else False,
                version=d.version if d else 0,
            )
        )
    return out


def _range(db: Session) -> NumberRangeOut:
    rng, version = svc.get_number_range(db)
    highest = svc.highest_number(db, rng)
    following = max(rng.next, highest + 1 if highest is not None else 1)
    return NumberRangeOut(
        **rng.model_dump(),
        version=version,
        preview=rng.format(following),
        highest_assigned=rng.format(highest) if highest is not None else None,
    )


def _documents(db: Session) -> DocumentNumbersOut:
    value, version = documents.get_document_numbers(db)
    year = berlin_today().year
    return DocumentNumbersOut(
        **value.model_dump(),
        version=version,
        preview={t: documents.peek_number(db, t, year) for t in documents.TYPE_LABELS},
        type_labels=documents.TYPE_LABELS,
    )


@router.get("", response_model=AssociationSettings)
def read(_: Principal = Depends(_manage_view), db: Session = Depends(get_db)) -> AssociationSettings:
    return AssociationSettings(
        custom_fields=_fields(db),
        number_range=_range(db),
        custom_field_types=svc.CUSTOM_TYPE_LABELS,
        document_numbers=_documents(db),
    )


@router.put("/custom-fields/{slot}", response_model=CustomFieldOut)
def write_field(
    slot: int, body: CustomFieldIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> CustomFieldOut:
    if not 1 <= slot <= CUSTOM_FIELD_SLOTS:
        raise bad_request("Unbekanntes Zusatzfeld")
    if body.field_type == "choice" and not body.choices:
        raise bad_request("Bitte Auswahlwerte angeben.", {"choices": "Pflichtfeld bei Typ Auswahl"})
    d = db.execute(select(CustomFieldDef).where(CustomFieldDef.slot == slot).with_for_update()).scalar_one_or_none()
    if (d.version if d else 0) != body.version:
        raise conflict()
    # Typwechsel validieren: vorhandene (auch importierte) Werte müssen zum neuen Typ passen
    key = str(slot)
    mismatches = 0
    for (values,) in db.execute(select(Contact.custom_values).where(Contact.custom_values.has_key(key))):
        if svc.custom_value_error(body.field_type, values.get(key, ""), body.choices) is not None:
            mismatches += 1
    if mismatches:
        raise bad_request(
            f"{mismatches} vorhandene Werte passen nicht zum Typ „{svc.CUSTOM_TYPE_LABELS[body.field_type]}“. "
            "Bitte zuerst die Werte bei den Mitgliedern anpassen oder einen anderen Typ wählen.",
            {"field_type": "Vorhandene Werte passen nicht"},
            code="type_mismatch",
        )
    old = None
    if d is None:
        d = CustomFieldDef(slot=slot)
        db.add(d)
    else:
        old = {"label": d.label, "field_type": d.field_type, "required": d.required, "active": d.active}
    d.label = body.label.strip()
    d.field_type = body.field_type
    d.required = body.required
    d.choices = body.choices if body.field_type == "choice" else []
    d.active = body.active
    db.flush()
    audit.record(
        db,
        "config.custom_field.updated",
        actor.actor,
        object_type="custom_field",
        object_id=slot,
        details={
            "old": old,
            "new": {"label": d.label, "field_type": d.field_type, "required": d.required, "active": d.active},
        },
    )
    db.commit()
    return next(f for f in _fields(db) if f.slot == slot)


@router.put("/number-range", response_model=NumberRangeOut)
def write_range(
    body: NumberRangeIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> NumberRangeOut:
    current, version = svc.get_number_range(db, lock=True)
    if version != body.version:
        raise conflict()
    new = svc.NumberRange.model_validate(body.model_dump(exclude={"version"}))
    svc.save_number_range(db, new, actor.user.id)
    audit.record(
        db,
        "config.member_numbers.updated",
        actor.actor,
        object_type="config",
        object_id="member_numbers",
        details={"old": current.model_dump(), "new": new.model_dump()},
    )
    db.commit()
    return _range(db)


@router.put("/document-numbers", response_model=DocumentNumbersOut)
def write_document_numbers(
    body: DocumentNumbersIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> DocumentNumbersOut:
    """Überschriften, Präfixe und Stellenzahl der Dokumenttypen. Bereits vergebene Nummern bleiben unverändert;
    die laufende Nummer eines Jahres zählt nach einer Änderung weiter."""
    current, version = documents.get_document_numbers(db, lock=True)
    if version != body.version:
        raise conflict()
    new = documents.DocumentNumbers.model_validate(body.model_dump(exclude={"version"}))
    if clashes := new.prefix_clashes():
        raise bad_request(
            "Jeder Dokumenttyp braucht ein eigenes Präfix, sonst wären die Nummern nicht eindeutig.",
            {f"{t}.prefix": "Präfix bereits vergeben" for t in clashes},
        )
    documents.save_document_numbers(db, new, actor.user.id)
    audit.record(
        db,
        "config.document_numbers.updated",
        actor.actor,
        object_type="config",
        object_id="document_numbers",
        details={"old": current.model_dump(), "new": new.model_dump()},
    )
    db.commit()
    return _documents(db)
