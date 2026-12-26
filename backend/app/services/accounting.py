"""Klassifikation und Buchungen mit Teilpositionen (Phase 0.5.0, docs/KONZEPT_PHASE_0.5.md §2 und §3).

Stammdaten: Kategorie → Kosten-/Erlösart → Verwendung (V-K-02) und Projekte (P-3). Benutzte Werte werden nur
deaktiviert, nie gelöscht; Umbenennungen landen in ``class_name_history``. Die Vorschlagsliste aus der
Entscheidungsvorlage (P-1) lässt sich einmalig einspielen, solange noch keine Kategorie besteht.

Buchungen: Je Umsatz bzw. Kassenbuchung höchstens eine Buchung mit beliebig vielen Teilpositionen (V-K-03). Die
Teilbeträge tragen das Vorzeichen des Umsatzes; ihre Summe darf den Umsatz nicht übersteigen. Status: offen (keine
Teilposition), teilweise (Restdifferenz), vollständig (Summe = Umsatzbetrag). Umbuchungen, stornierte Buchungen und
Storno-Buchungen sind neutral und werden nicht klassifiziert (V-A-01).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.errors import bad_request, conflict
from app.models import (
    AccountTransaction,
    AccountTransfer,
    Booking,
    BookingSplit,
    ClassCategory,
    ClassNameHistory,
    ClassPurpose,
    ClassType,
    FinanceAccount,
    Invoice,
    Project,
)
from app.models.accounting import DIRECTIONS, SPHERES
from app.services import audit, periods
from app.services.audit import Actor

CENT = Decimal("0.01")
MAX_SPLITS = 100
NEUTRAL_REASONS = {
    "transfer": "Umbuchung zwischen Vereinskonten",
    "reversed": "storniert",
    "reversal": "Storno-Buchung",
}
SPHERE_LABELS = {
    "ideell": "ideeller Bereich",
    "vermoegen": "Vermögensverwaltung",
    "zweck": "Zweckbetrieb",
    "wirtschaft": "wirtschaftlicher Geschäftsbetrieb",
}
DIRECTION_LABELS = {"income": "Einnahme", "expense": "Ausgabe", "both": "Einnahme und Ausgabe"}

Direction = Literal["income", "expense", "both"]
Sphere = Literal["ideell", "vermoegen", "zweck", "wirtschaft"]
assert set(DIRECTIONS) == set(DIRECTION_LABELS) and set(SPHERES) == set(SPHERE_LABELS)


def _clean(v: str | None) -> str | None:
    v = " ".join((v or "").split())
    return v or None


def _code(v: str) -> str:
    v = "".join(v.split())
    if not v:
        raise ValueError("Pflichtfeld")
    return v


def _valid_on(obj: ClassCategory | ClassType | ClassPurpose, day: date) -> bool:
    return (obj.valid_from is None or obj.valid_from <= day) and (obj.valid_to is None or obj.valid_to >= day)


def _fits(direction: str, amount: Decimal) -> bool:
    return direction == "both" or direction == ("income" if amount > 0 else "expense")


def _check_validity(valid_from: date | None, valid_to: date | None) -> None:
    if valid_from and valid_to and valid_from > valid_to:
        raise bad_request("„Gültig bis“ liegt vor „Gültig ab“.", {"valid_to": "Vor dem Beginn"})


def _remember_name(db: Session, kind: str, obj_id: uuid.UUID, code: str, name: str, actor: Actor) -> None:
    db.add(ClassNameHistory(object_type=kind, object_id=obj_id, code=code, name=name, replaced_by=actor.user_id))


# ---------------------------------------------------------------------------------------------------- Stammdaten


class _MasterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    sort_order: int = Field(default=0, ge=0, le=99999)
    active: bool = True

    _c = field_validator("code")(_code)

    @field_validator("name")
    @classmethod
    def _n(cls, v: str) -> str:
        v = _clean(v) or ""
        if not v:
            raise ValueError("Pflichtfeld")
        return v


class CategoryIn(_MasterIn):
    direction: Direction
    valid_from: date | None = None
    valid_to: date | None = None


class TypeIn(_MasterIn):
    category_id: uuid.UUID
    direction: Direction
    default_sphere: Sphere | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class PurposeIn(_MasterIn):
    type_id: uuid.UUID
    project_id: uuid.UUID | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class ProjectIn(_MasterIn):
    is_funding: bool = False
    starts_on: date | None = None
    ends_on: date | None = None
    description: str | None = Field(default=None, max_length=500)

    @field_validator("description")
    @classmethod
    def _d(cls, v: str | None) -> str | None:
        return _clean(v)


def category_used(db: Session, cat_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(exists().where(BookingSplit.category_id == cat_id)))
        or db.scalar(select(exists().where(ClassType.category_id == cat_id)))
    )


def type_used(db: Session, type_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(exists().where(BookingSplit.type_id == type_id)))
        or db.scalar(select(exists().where(ClassPurpose.type_id == type_id)))
    )


def purpose_used(db: Session, purpose_id: uuid.UUID) -> bool:
    return bool(db.scalar(select(exists().where(BookingSplit.purpose_id == purpose_id))))


def project_used(db: Session, project_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(exists().where(BookingSplit.project_id == project_id)))
        or db.scalar(select(exists().where(ClassPurpose.project_id == project_id)))
    )


def _splits_with(db: Session, column, value: uuid.UUID) -> bool:  # noqa: ANN001 – Spalte
    return bool(db.scalar(select(exists().where(column == value))))


def _unique_code(db: Session, model, code: str, own_id: uuid.UUID | None, *extra) -> None:  # noqa: ANN001
    stmt = select(model.id).where(func.lower(model.code) == code.lower(), *extra)
    if own_id is not None:
        stmt = stmt.where(model.id != own_id)
    if db.scalar(stmt) is not None:
        raise bad_request("Dieser Code ist bereits vergeben.", {"code": "Bereits vergeben"})


def _apply_common(db: Session, kind: str, obj, body: _MasterIn, actor: Actor, created: bool) -> None:  # noqa: ANN001
    if not created and (obj.code != body.code or obj.name != body.name):
        _remember_name(db, kind, obj.id, obj.code, obj.name, actor)
    obj.code, obj.name, obj.sort_order, obj.active = body.code, body.name, body.sort_order, body.active


def _audit(db: Session, kind: str, obj, created: bool, actor: Actor, **details: object) -> None:  # noqa: ANN001
    audit.record(
        db,
        f"accounting.{kind}.{'created' if created else 'updated'}",
        actor,
        object_type=f"class_{kind}" if kind != "project" else "project",
        object_id=obj.id,
        details={"code": obj.code, "name": obj.name, "active": obj.active, **details},
    )


def save_category(
    db: Session, cat: ClassCategory | None, version: int | None, body: CategoryIn, actor: Actor
) -> ClassCategory:
    _check_validity(body.valid_from, body.valid_to)
    _unique_code(db, ClassCategory, body.code, cat.id if cat else None)
    created = cat is None
    if cat is None:
        cat = ClassCategory()
        db.add(cat)
    else:
        if version != cat.version:
            raise conflict()
        if body.direction != cat.direction and body.direction != "both":
            clash = db.scalar(
                select(ClassType.code).where(ClassType.category_id == cat.id, ClassType.direction != body.direction)
            )
            if clash:
                raise bad_request(
                    f"Die Kosten-/Erlösart {clash} passt nicht zur neuen Richtung. Bitte zuerst die Arten anpassen.",
                    {"direction": "Passt nicht zu den Arten"},
                )
            if _splits_with(db, BookingSplit.category_id, cat.id) and _wrong_direction_splits(
                db, BookingSplit.category_id, cat.id, body.direction
            ):
                raise bad_request(
                    "Die Kategorie ist an Buchungen der anderen Richtung verwendet.", {"direction": "Bereits verwendet"}
                )
    _apply_common(db, "category", cat, body, actor, created)
    cat.direction, cat.valid_from, cat.valid_to = body.direction, body.valid_from, body.valid_to
    db.flush()
    _audit(db, "category", cat, created, actor, direction=cat.direction)
    return cat


def _wrong_direction_splits(db: Session, column, value: uuid.UUID, direction: str) -> bool:  # noqa: ANN001
    if direction == "both":
        return False
    wrong = AccountTransaction.amount < 0 if direction == "income" else AccountTransaction.amount > 0
    return bool(
        db.scalar(
            select(
                exists()
                .where(column == value, BookingSplit.booking_id == Booking.id)
                .where(Booking.transaction_id == AccountTransaction.id, wrong)
            )
        )
    )


def save_type(db: Session, typ: ClassType | None, version: int | None, body: TypeIn, actor: Actor) -> ClassType:
    _check_validity(body.valid_from, body.valid_to)
    cat = db.get(ClassCategory, body.category_id)
    if cat is None:
        raise bad_request("Die Kategorie gibt es nicht.", {"category_id": "Unbekannt"})
    if cat.direction != "both" and body.direction != cat.direction:
        raise bad_request(
            f"Die Richtung passt nicht zur Kategorie ({DIRECTION_LABELS[cat.direction]}).",
            {"direction": "Passt nicht zur Kategorie"},
        )
    _unique_code(db, ClassType, body.code, typ.id if typ else None)
    created = typ is None
    if typ is None:
        typ = ClassType()
        db.add(typ)
    else:
        if version != typ.version:
            raise conflict()
        if body.category_id != typ.category_id and type_used(db, typ.id):
            raise bad_request(
                "Die Art ist bereits verwendet und lässt sich keiner anderen Kategorie zuordnen. Legen Sie eine neue "
                "Art an und deaktivieren Sie diese.",
                {"category_id": "Bereits verwendet"},
            )
        if body.direction != typ.direction and _wrong_direction_splits(
            db, BookingSplit.type_id, typ.id, body.direction
        ):
            raise bad_request(
                "Die Art ist an Buchungen der anderen Richtung verwendet.", {"direction": "Bereits verwendet"}
            )
    _apply_common(db, "type", typ, body, actor, created)
    typ.category_id, typ.direction, typ.default_sphere = cat.id, body.direction, body.default_sphere
    typ.valid_from, typ.valid_to = body.valid_from, body.valid_to
    db.flush()
    _audit(db, "type", typ, created, actor, category=cat.code, direction=typ.direction)
    return typ


def save_purpose(
    db: Session, pur: ClassPurpose | None, version: int | None, body: PurposeIn, actor: Actor
) -> ClassPurpose:
    _check_validity(body.valid_from, body.valid_to)
    typ = db.get(ClassType, body.type_id)
    if typ is None:
        raise bad_request("Die Kosten-/Erlösart gibt es nicht.", {"type_id": "Unbekannt"})
    if body.project_id is not None and db.get(Project, body.project_id) is None:
        raise bad_request("Das Projekt gibt es nicht.", {"project_id": "Unbekannt"})
    _unique_code(db, ClassPurpose, body.code, pur.id if pur else None, ClassPurpose.type_id == typ.id)
    created = pur is None
    if pur is None:
        pur = ClassPurpose()
        db.add(pur)
    else:
        if version != pur.version:
            raise conflict()
        if purpose_used(db, pur.id) and (body.type_id != pur.type_id or body.project_id != pur.project_id):
            raise bad_request(
                "Die Verwendung ist bereits gebucht; Art und Projekt lassen sich nicht mehr ändern. Legen Sie eine "
                "neue Verwendung an und deaktivieren Sie diese.",
                {"type_id": "Bereits verwendet"},
            )
    _apply_common(db, "purpose", pur, body, actor, created)
    pur.type_id, pur.project_id = typ.id, body.project_id
    pur.valid_from, pur.valid_to = body.valid_from, body.valid_to
    db.flush()
    _audit(db, "purpose", pur, created, actor, type=typ.code)
    return pur


def save_project(db: Session, prj: Project | None, version: int | None, body: ProjectIn, actor: Actor) -> Project:
    if body.starts_on and body.ends_on and body.starts_on > body.ends_on:
        raise bad_request("Das Ende liegt vor dem Beginn.", {"ends_on": "Vor dem Beginn"})
    _unique_code(db, Project, body.code, prj.id if prj else None)
    created = prj is None
    if prj is None:
        prj = Project()
        db.add(prj)
    elif version != prj.version:
        raise conflict()
    _apply_common(db, "project", prj, body, actor, created)
    prj.is_funding, prj.starts_on, prj.ends_on = body.is_funding, body.starts_on, body.ends_on
    prj.description = body.description
    db.flush()
    _audit(db, "project", prj, created, actor, is_funding=prj.is_funding)
    return prj


_USED = {"category": category_used, "type": type_used, "purpose": purpose_used, "project": project_used}
_MODELS = {"category": ClassCategory, "type": ClassType, "purpose": ClassPurpose, "project": Project}


def delete_value(db: Session, kind: str, obj, version: int, actor: Actor) -> None:  # noqa: ANN001
    if version != obj.version:
        raise conflict()
    if _USED[kind](db, obj.id):
        raise bad_request(
            "Der Wert ist bereits verwendet oder hat untergeordnete Werte und lässt sich nur deaktivieren."
        )
    audit.record(
        db,
        f"accounting.{kind}.deleted",
        actor,
        object_type=f"class_{kind}" if kind != "project" else "project",
        object_id=obj.id,
        details={"code": obj.code, "name": obj.name},
    )
    db.delete(obj)
    db.flush()


def name_history(db: Session, kind: str, obj_id: uuid.UUID) -> list[ClassNameHistory]:
    return list(
        db.scalars(
            select(ClassNameHistory)
            .where(ClassNameHistory.object_type == kind, ClassNameHistory.object_id == obj_id)
            .order_by(ClassNameHistory.replaced_at.desc())
        )
    )


@dataclass
class Tree:
    categories: list[ClassCategory]
    types: list[ClassType]
    purposes: list[ClassPurpose]
    projects: list[Project]
    used: set[uuid.UUID]


def tree(db: Session) -> Tree:
    cats = list(db.scalars(select(ClassCategory).order_by(ClassCategory.sort_order, func.lower(ClassCategory.code))))
    types = list(db.scalars(select(ClassType).order_by(ClassType.sort_order, func.lower(ClassType.code))))
    purs = list(db.scalars(select(ClassPurpose).order_by(ClassPurpose.sort_order, func.lower(ClassPurpose.code))))
    prjs = list(db.scalars(select(Project).order_by(Project.sort_order, func.lower(Project.code))))
    used: set[uuid.UUID] = set()
    for col in (BookingSplit.category_id, BookingSplit.type_id, BookingSplit.purpose_id, BookingSplit.project_id):
        used |= {v for v in db.scalars(select(col).distinct()) if v is not None}
    used |= {t.category_id for t in types} | {p.type_id for p in purs}
    used |= {p.project_id for p in purs if p.project_id is not None}
    return Tree(cats, types, purs, prjs, used)


# ------------------------------------------------------------------------------------------- Vorschlagsliste (P-1)

_I, _V, _Z, _W = "ideell", "vermoegen", "zweck", "wirtschaft"
#: Code, Name, Richtung, [(Code, Name, Vorgabe-Sphäre)] – ENTSCHEIDUNGSVORLAGE_0.5.md, Anhang
PROPOSAL: tuple[tuple[str, str, str, tuple[tuple[str, str, str | None], ...]], ...] = (
    (
        "E10",
        "Mitgliedsbeiträge",
        "income",
        (
            ("E10.01", "Beitrag regulär", _I),
            ("E10.02", "Beitrag ermäßigt", _I),
            ("E10.03", "zzgl. Beitrag (freiwillig)", _I),
            ("E10.04", "Aufnahmegebühr", _I),
        ),
    ),
    (
        "E20",
        "Spenden",
        "income",
        (("E20.01", "Geldspende", _I), ("E20.02", "Zweckgebundene Spende", _I), ("E20.03", "Sachspende", _I)),
    ),
    (
        "E30",
        "Zuschüsse und Fördermittel",
        "income",
        (
            ("E30.01", "Öffentliche Förderung", _I),
            ("E30.02", "Stiftungsmittel", _I),
            ("E30.03", "Verbandszuschuss", _I),
        ),
    ),
    (
        "E40",
        "Veranstaltungen",
        "income",
        (
            ("E40.01", "Eintritt", None),
            ("E40.02", "Teilnahmegebühr", None),
            ("E40.03", "Verkauf Speisen und Getränke", None),
        ),
    ),
    ("E50", "Vermögensverwaltung", "income", (("E50.01", "Zinsen", _V), ("E50.02", "Vermietung und Verpachtung", _V))),
    ("E90", "Sonstige Einnahmen", "income", (("E90.01", "Erstattungen", None), ("E90.02", "Sonstige", None))),
    (
        "A10",
        "Verwaltung",
        "expense",
        (
            ("A10.01", "Bürobedarf", _I),
            ("A10.02", "Porto", _I),
            ("A10.03", "Telefon/Internet", _I),
            ("A10.04", "Software und Lizenzen", _I),
            ("A10.05", "Druck und Kopien", _I),
        ),
    ),
    (
        "A20",
        "Bankgebühren",
        "expense",
        (("A20.01", "Kontoführung", _I), ("A20.02", "Buchungsentgelte", _I), ("A20.03", "Rücklastschriftgebühren", _I)),
    ),
    (
        "A30",
        "Versicherungen und Beiträge",
        "expense",
        (
            ("A30.01", "Versicherungen", _I),
            ("A30.02", "Verbandsbeiträge", _I),
            ("A30.03", "Gebühren (Vereinsregister, Notar)", _I),
        ),
    ),
    (
        "A40",
        "Raumkosten",
        "expense",
        (("A40.01", "Miete", _I), ("A40.02", "Nebenkosten", _I), ("A40.03", "Reinigung", _I)),
    ),
    (
        "A50",
        "Veranstaltungen",
        "expense",
        (
            ("A50.01", "Material", None),
            ("A50.02", "Honorare", None),
            ("A50.03", "Verpflegung", None),
            ("A50.04", "GEMA und Genehmigungen", None),
        ),
    ),
    (
        "A60",
        "Projektkosten",
        "expense",
        (("A60.01", "Sachkosten", None), ("A60.02", "Honorare", None), ("A60.03", "Reisekosten", None)),
    ),
    (
        "A70",
        "Aufwandsentschädigungen",
        "expense",
        (("A70.01", "Ehrenamtspauschale", _I), ("A70.02", "Übungsleiterpauschale", _I), ("A70.03", "Fahrtkosten", _I)),
    ),
    ("A90", "Sonstige Ausgaben", "expense", (("A90.01", "Erstattungen", None), ("A90.02", "Sonstige", None))),
)
GENERAL_PURPOSE = ("ALLG", "Allgemein")


def seed_proposal(db: Session, actor: Actor) -> int:
    """Spielt die Vorschlagsliste ein (P-1), solange keine Kategorie besteht; gibt die Zahl der Arten zurück."""
    if db.scalar(select(func.count(ClassCategory.id))):
        raise bad_request("Die Vorschlagsliste lässt sich nur einspielen, solange noch keine Kategorie angelegt ist.")
    count = 0
    for c_pos, (c_code, c_name, direction, types) in enumerate(PROPOSAL, start=1):
        cat = ClassCategory(code=c_code, name=c_name, direction=direction, sort_order=c_pos * 10)
        db.add(cat)
        db.flush()
        for t_pos, (t_code, t_name, sphere) in enumerate(types, start=1):
            typ = ClassType(
                category_id=cat.id,
                code=t_code,
                name=t_name,
                direction=direction,
                default_sphere=sphere,
                sort_order=t_pos * 10,
            )
            db.add(typ)
            db.flush()
            db.add(ClassPurpose(type_id=typ.id, code=GENERAL_PURPOSE[0], name=GENERAL_PURPOSE[1]))
            count += 1
    db.flush()
    audit.record(
        db,
        "accounting.proposal.seeded",
        actor,
        object_type="classification",
        details={"categories": len(PROPOSAL), "types": count},
    )
    return count


# ------------------------------------------------------------------------------------------------------ Buchungen


def neutral_reason(db: Session, tx: AccountTransaction) -> str | None:
    """Schlüssel aus NEUTRAL_REASONS, wenn der Umsatz nicht klassifiziert wird."""
    if tx.reverses_id is not None:
        return "reversal"
    if db.scalar(select(AccountTransaction.id).where(AccountTransaction.reverses_id == tx.id)) is not None:
        return "reversed"
    active = AccountTransfer.released_at.is_(None)
    if db.scalar(
        select(AccountTransfer.id).where(
            active, or_(AccountTransfer.out_transaction_id == tx.id, AccountTransfer.in_transaction_id == tx.id)
        )
    ):
        return "transfer"
    return None


def neutral_ids(db: Session, tx_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """Neutrale Umsätze aus ``tx_ids`` (Storno-Buchung, stornierte Buchung, aktive Umbuchung)."""
    if not tx_ids:
        return set()
    return set(db.scalars(select(AccountTransaction.id).where(AccountTransaction.id.in_(tx_ids), neutral_expr())))


def active_join():  # noqa: ANN201 – Bedingung für die aktive (nicht ersetzte) Buchung eines Umsatzes
    return and_(Booking.transaction_id == AccountTransaction.id, Booking.superseded_at.is_(None))


def active_booking(db: Session, tx_id: uuid.UUID, *, lock: bool = False) -> Booking | None:
    stmt = select(Booking).where(Booking.transaction_id == tx_id, Booking.superseded_at.is_(None))
    return db.scalar(stmt.with_for_update() if lock else stmt)


def has_splits(db: Session, tx_id: uuid.UUID) -> bool:
    """Für Umbuchung und Storno: ein bereits klassifizierter Umsatz muss erst freigegeben werden."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    BookingSplit.booking_id == Booking.id,
                    Booking.transaction_id == tx_id,
                    Booking.superseded_at.is_(None),
                )
            )
        )
    )


class SplitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal = Field(gt=Decimal("-10000000000"), lt=Decimal("10000000000"))
    category_id: uuid.UUID
    type_id: uuid.UUID
    purpose_id: uuid.UUID
    project_id: uuid.UUID | None = None
    sphere: Sphere | None = None
    comment: str | None = Field(default=None, max_length=300)

    @field_validator("amount")
    @classmethod
    def _cent(cls, v: Decimal) -> Decimal:
        if v != v.quantize(CENT):
            raise ValueError("Bitte höchstens zwei Nachkommastellen angeben.")
        if v == 0:
            raise ValueError("Der Betrag darf nicht 0 sein.")
        return v

    @field_validator("comment")
    @classmethod
    def _c(cls, v: str | None) -> str | None:
        return _clean(v)


class BookingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    booking_text: str | None = Field(default=None, max_length=200)
    splits: list[SplitIn] = Field(default_factory=list, max_length=MAX_SPLITS)
    #: Version der bestehenden Buchung; None, wenn noch keine Buchung besteht
    version: int | None = None

    @field_validator("booking_text")
    @classmethod
    def _t(cls, v: str | None) -> str | None:
        return _clean(v)


def status_for(amount: Decimal, total: Decimal, count: int) -> str:
    if count == 0:
        return "open"
    return "complete" if total == amount else "partial"


def _check_split(db: Session, tx: AccountTransaction, s: SplitIn, pos: int, keep: set[uuid.UUID]) -> dict[str, str]:
    """Prüft eine Teilposition (AT-11). ``keep``: Werte, die die Buchung schon verwendet (dürfen inaktiv sein)."""
    f = f"splits.{pos}"
    day = tx.booking_date
    cat = db.get(ClassCategory, s.category_id)
    typ = db.get(ClassType, s.type_id)
    pur = db.get(ClassPurpose, s.purpose_id)
    if cat is None or typ is None or pur is None:
        return {f: "Unbekannter Klassifikationswert"}
    if typ.category_id != cat.id:
        return {f: f"Die Art {typ.code} gehört nicht zur Kategorie {cat.code}"}
    if pur.type_id != typ.id:
        return {f: f"Die Verwendung {pur.name} gehört nicht zur Art {typ.code}"}
    for obj, label in ((cat, "Kategorie"), (typ, "Art"), (pur, "Verwendung")):
        if obj.id in keep:
            continue
        if not obj.active:
            return {f: f"{label} {obj.code} ist deaktiviert"}
        if not _valid_on(obj, day):
            return {f: f"{label} {obj.code} gilt nicht am {day:%d.%m.%Y}"}
    for obj, label in ((cat, "Kategorie"), (typ, "Art")):
        if not _fits(obj.direction, tx.amount):
            kind = "Einnahme" if tx.amount > 0 else "Ausgabe"
            return {f: f"{label} {obj.code} passt nicht zu einer {kind}"}
    if (s.amount > 0) != (tx.amount > 0):
        return {f: "Der Teilbetrag braucht dasselbe Vorzeichen wie der Umsatz"}
    if s.project_id is not None:
        prj = db.get(Project, s.project_id)
        if prj is None:
            return {f: "Unbekanntes Projekt"}
        if not prj.active and prj.id not in keep:
            return {f: f"Projekt {prj.code} ist deaktiviert"}
        if pur.project_id is not None and pur.project_id != prj.id:
            return {f: f"Die Verwendung {pur.name} gehört zu einem anderen Projekt"}
    return {}


def save_booking(db: Session, tx_id: uuid.UUID, body: BookingIn, actor: Actor) -> Booking:
    tx = db.scalar(select(AccountTransaction).where(AccountTransaction.id == tx_id).with_for_update())
    if tx is None:
        raise bad_request("Den Umsatz gibt es nicht.")
    reason = neutral_reason(db, tx)
    if reason is not None:
        raise bad_request(f"Der Umsatz ist neutral ({NEUTRAL_REASONS[reason]}) und wird nicht zugeordnet.")
    periods.ensure_open(db, tx.booking_date)
    booking = active_booking(db, tx.id, lock=True)
    if booking is None:
        if body.version is not None:
            raise conflict()
    elif body.version != booking.version:
        raise conflict()
    if booking is not None and booking.finalized_at is not None:
        raise bad_request(
            f"Die Buchung ist festgeschrieben (Beleg {booking.receipt_number}). Änderungen nur über „Korrigieren“."
        )
    old = list(db.scalars(select(BookingSplit).where(BookingSplit.booking_id == booking.id))) if booking else []
    keep: set[uuid.UUID] = set()
    for o in old:
        keep |= {o.category_id, o.type_id, o.purpose_id} | ({o.project_id} if o.project_id else set())
    errors: dict[str, str] = {}
    for pos, s in enumerate(body.splits):
        errors |= _check_split(db, tx, s, pos, keep)
    if errors:
        raise bad_request("Die Teilpositionen sind nicht gültig.", errors)
    total = sum((s.amount for s in body.splits), Decimal("0"))
    if abs(total) > abs(tx.amount):
        raise bad_request(
            f"Die Teilbeträge ({total:.2f} €) übersteigen den Umsatz ({tx.amount:.2f} €).", {"splits": "Zu hoch"}
        )
    created = booking is None
    if booking is None:
        booking = Booking(transaction_id=tx.id, created_by=actor.user_id)
        db.add(booking)
        db.flush()
    for o in old:
        db.delete(o)
    db.flush()
    for pos, s in enumerate(body.splits, start=1):
        pur = db.get(ClassPurpose, s.purpose_id)
        assert pur is not None
        db.add(
            BookingSplit(
                booking_id=booking.id,
                position=pos,
                amount=s.amount,
                category_id=s.category_id,
                type_id=s.type_id,
                purpose_id=s.purpose_id,
                project_id=s.project_id or pur.project_id,
                sphere=s.sphere,
                comment=s.comment,
            )
        )
    booking.booking_text = body.booking_text
    booking.status = status_for(tx.amount, total, len(body.splits))
    booking.updated_by = actor.user_id
    db.flush()
    audit.record(
        db,
        "accounting.booking.created" if created else "accounting.booking.updated",
        actor,
        object_type="booking",
        object_id=booking.id,
        details={
            "transaction_id": str(tx.id),
            "amount": f"{tx.amount:.2f}",
            "splits": len(body.splits),
            "allocated": f"{total:.2f}",
            "status": booking.status,
        },
    )
    return booking


# ---------------------------------------------------------------------------------------------------- Übersicht


def neutral_expr():  # noqa: ANN201 – SQL-Ausdruck (öffentlich für den Belegstatus)
    rev = aliased(AccountTransaction)
    active = AccountTransfer.released_at.is_(None)
    return or_(
        AccountTransaction.reverses_id.is_not(None),
        exists().where(rev.reverses_id == AccountTransaction.id),
        exists().where(
            active,
            or_(
                AccountTransfer.out_transaction_id == AccountTransaction.id,
                AccountTransfer.in_transaction_id == AccountTransaction.id,
            ),
        ),
    )


def _status_expr():  # noqa: ANN202
    return case(
        (neutral_expr(), "neutral"),
        (Booking.id.is_(None), "open"),
        (Booking.finalized_at.is_not(None), "finalized"),
        else_=Booking.status,
    )


def status_expr():  # noqa: ANN201 – Buchungsstatus eines Umsatzes (öffentlich für die Auswertungen, 0.5.3)
    return _status_expr()


@dataclass
class BookingFilter:
    date_from: date | None = None
    date_to: date | None = None
    account_id: uuid.UUID | None = None
    status: str | None = None
    direction: str | None = None
    search: str | None = None
    #: Belegstatus (ab 0.5.2): present, missing, not_needed
    receipt: str | None = None


def _filtered(stmt: Select, f: BookingFilter) -> Select:
    if f.date_from:
        stmt = stmt.where(AccountTransaction.booking_date >= f.date_from)
    if f.date_to:
        stmt = stmt.where(AccountTransaction.booking_date <= f.date_to)
    if f.account_id:
        stmt = stmt.where(AccountTransaction.account_id == f.account_id)
    if f.direction == "income":
        stmt = stmt.where(AccountTransaction.amount > 0)
    elif f.direction == "expense":
        stmt = stmt.where(AccountTransaction.amount < 0)
    if f.search:
        like = f"%{f.search.strip()}%"
        stmt = stmt.where(
            or_(
                AccountTransaction.counterparty_name.ilike(like),
                AccountTransaction.purpose.ilike(like),
                AccountTransaction.booking_text.ilike(like),
                Booking.booking_text.ilike(like),
            )
        )
    return stmt


def _base() -> Select:
    return (
        select(AccountTransaction, Booking, FinanceAccount, _status_expr().label("bstatus"))
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .outerjoin(Booking, active_join())
    )


def list_bookings(
    db: Session, f: BookingFilter, *, offset: int = 0, limit: int = 100
) -> tuple[list[tuple[AccountTransaction, Booking | None, FinanceAccount, str, Decimal]], int, dict[str, int]]:
    status = _status_expr()
    stmt = _filtered(_base(), f)
    counts_stmt = _filtered(
        select(status.label("s"), func.count()).select_from(AccountTransaction).outerjoin(Booking, active_join()),
        f,
    ).group_by("s")
    counts = {s: n for s, n in db.execute(counts_stmt)}
    if f.status:
        stmt = stmt.where(status == f.status)
    if f.receipt:
        from app.services import receipts

        stmt = stmt.where(receipts.receipt_expr() == f.receipt)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(
        stmt.order_by(AccountTransaction.booking_date.desc(), AccountTransaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    booking_ids = [b.id for _, b, _, _ in rows if b is not None]
    sums: dict[uuid.UUID, Decimal] = {}
    if booking_ids:
        sums = dict(
            db.execute(
                select(BookingSplit.booking_id, func.sum(BookingSplit.amount))
                .where(BookingSplit.booking_id.in_(booking_ids))
                .group_by(BookingSplit.booking_id)
            ).all()
        )
    out = [(tx, b, acc, st, sums.get(b.id, Decimal("0")) if b else Decimal("0")) for tx, b, acc, st in rows]
    return out, total, counts


def invoice_number(db: Session, invoice_id: uuid.UUID) -> str | None:
    return db.scalar(select(Invoice.number).where(Invoice.id == invoice_id))


def splits_of(db: Session, booking_id: uuid.UUID) -> list[BookingSplit]:
    return list(
        db.scalars(select(BookingSplit).where(BookingSplit.booking_id == booking_id).order_by(BookingSplit.position))
    )


def split_rows(db: Session, booking_id: uuid.UUID):  # noqa: ANN201 – Zeilen mit Namen
    return db.execute(
        select(BookingSplit, ClassCategory, ClassType, ClassPurpose, Project)
        .join(ClassCategory, ClassCategory.id == BookingSplit.category_id)
        .join(ClassType, ClassType.id == BookingSplit.type_id)
        .join(ClassPurpose, ClassPurpose.id == BookingSplit.purpose_id)
        .outerjoin(Project, Project.id == BookingSplit.project_id)
        .where(BookingSplit.booking_id == booking_id)
        .order_by(BookingSplit.position)
    ).all()
