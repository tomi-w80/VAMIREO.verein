"""Sys → Bankanbindung: Banken für den FinTS-Abruf und Produkt-ID (0.9.1, ADR 0001, FT-1, FT-2, FT-6, FT-8).

FinTS ist nur verfügbar, wenn (1) ``VEREIN_BANKING_FINTS`` in der Installationsdatei eingeschaltet ist, (2) die
Produkt-ID der Registrierung bei der Deutschen Kreditwirtschaft hinterlegt ist und (3) mindestens eine aktive Bank
eingetragen ist, deren Server in ``VEREIN_FINTS_ALLOWED_HOSTS`` steht. Bis dahin erscheint FinTS nicht in der
Oberfläche der Bankzugänge. Die Produkt-ID wird nie vollständig ausgegeben.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today
from app.domain.fints_adapter import check_url, host_of
from app.models import BankConnection, FintsBank, Setting
from app.services import audit
from app.services.audit import Actor

_KEY = "fints"
_PRODUCT_ID = re.compile(r"^[A-Za-z0-9]{1,30}$")


def product_id(db: Session) -> str:
    row = db.get(Setting, _KEY)
    value = row.value.get("product_id") if row and isinstance(row.value, dict) else None
    return value if isinstance(value, str) else ""


def product_id_hint(value: str) -> str | None:
    if not value:
        return None
    return f"{value[:3]}…{value[-2:]}" if len(value) > 6 else "…"


def settings_version(db: Session) -> int:
    row = db.get(Setting, _KEY)
    return row.version if row else 0


def save_product_id(db: Session, value: str, version: int, actor: Actor) -> None:
    value = value.strip()
    if value and not _PRODUCT_ID.match(value):
        raise bad_request(
            "Die Produkt-ID besteht nur aus Buchstaben und Ziffern (höchstens 30 Zeichen).",
            {"product_id": "Ungültiges Format"},
        )
    row = db.get(Setting, _KEY)
    if (row.version if row else 0) != version:
        raise conflict()
    if row is None:
        row = Setting(key=_KEY, value={"product_id": value}, updated_by=actor.user_id)
        db.add(row)
    else:
        row.value = {**(row.value if isinstance(row.value, dict) else {}), "product_id": value}
        row.updated_by = actor.user_id
    db.flush()
    audit.record(db, "banking.fints_product_id_changed", actor, details={"set": bool(value)})


class BankIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    bank_code: str = Field(min_length=8, max_length=8)
    url: str = Field(min_length=1, max_length=255)
    active: bool = True
    accepted_on: date | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("name", "url", "bank_code")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Pflichtfeld")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        return v.strip() or None if v else None


class BankUpdate(BankIn):
    version: int


def list_banks(db: Session) -> list[FintsBank]:
    return list(db.scalars(select(FintsBank).order_by(func.lower(FintsBank.name))))


def get_bank(db: Session, bank_id: uuid.UUID) -> FintsBank:
    bank = db.get(FintsBank, bank_id)
    if bank is None:
        raise not_found()
    return bank


def _validate(db: Session, body: BankIn, current: FintsBank | None) -> None:
    errors: dict[str, str] = {}
    if not body.bank_code.isdigit():
        errors["bank_code"] = "Acht Ziffern"
    problem = check_url(body.url, get_settings().fints_hosts)
    if problem:
        errors["url"] = problem
    if body.accepted_on and body.accepted_on > berlin_today():
        errors["accepted_on"] = "Liegt in der Zukunft"
    clash = db.scalar(select(FintsBank).where(func.lower(FintsBank.name) == body.name.lower()))
    if clash is not None and clash is not current:
        errors["name"] = "Name bereits vergeben"
    if errors:
        raise bad_request("Bitte die Angaben zur Bank prüfen.", errors)


def _details(bank: FintsBank) -> dict[str, object]:
    return {
        "name": bank.name,
        "bank_code": bank.bank_code,
        "host": host_of(bank.url),
        "active": bank.active,
        "accepted_on": bank.accepted_on.isoformat() if bank.accepted_on else None,
    }


def create_bank(db: Session, body: BankIn, actor: Actor) -> FintsBank:
    _validate(db, body, None)
    bank = FintsBank(
        id=uuid7(),
        name=body.name,
        bank_code=body.bank_code,
        url=body.url,
        active=body.active,
        accepted_on=body.accepted_on,
        note=body.note,
        version=1,
    )
    db.add(bank)
    db.flush()
    audit.record(
        db, "banking.fints_bank_created", actor, object_type="fints_bank", object_id=bank.id, details=_details(bank)
    )
    return bank


def update_bank(db: Session, bank: FintsBank, body: BankUpdate, actor: Actor) -> FintsBank:
    if bank.version != body.version:
        raise conflict()
    _validate(db, body, bank)
    if bank.bank_code != body.bank_code and _in_use(db, bank):
        raise bad_request(
            "Die Bankleitzahl lässt sich nicht ändern, solange Bankzugänge diese Bank nutzen.",
            {"bank_code": "Bank wird genutzt"},
        )
    bank.name, bank.bank_code, bank.url = body.name, body.bank_code, body.url
    bank.active, bank.accepted_on, bank.note = body.active, body.accepted_on, body.note
    bank.version += 1
    db.flush()
    audit.record(
        db, "banking.fints_bank_updated", actor, object_type="fints_bank", object_id=bank.id, details=_details(bank)
    )
    return bank


def _in_use(db: Session, bank: FintsBank) -> bool:
    used = db.scalar(select(func.count()).select_from(BankConnection).where(BankConnection.fints_bank_id == bank.id))
    return bool(used)


def delete_bank(db: Session, bank: FintsBank, version: int, actor: Actor) -> None:
    if bank.version != version:
        raise conflict()
    if _in_use(db, bank):
        raise bad_request("Diese Bank wird von Bankzugängen genutzt. Bitte stattdessen deaktivieren.")
    audit.record(
        db, "banking.fints_bank_deleted", actor, object_type="fints_bank", object_id=bank.id, details=_details(bank)
    )
    db.delete(bank)


@dataclass(frozen=True)
class Status:
    switched_on: bool
    product_id_set: bool
    allowed_hosts: list[str]
    available: bool


def host_allowed(bank: FintsBank) -> bool:
    return check_url(bank.url, get_settings().fints_hosts) is None


def usable_banks(db: Session) -> list[FintsBank]:
    """Banken, mit denen ein FinTS-Bankzugang eingerichtet und genutzt werden kann."""
    settings = get_settings()
    if settings.training_mode or not settings.banking_fints or not product_id(db):
        return []
    return [b for b in list_banks(db) if b.active and host_allowed(b)]


def status(db: Session) -> Status:
    settings = get_settings()
    return Status(
        switched_on=settings.banking_fints,
        product_id_set=bool(product_id(db)),
        allowed_hosts=sorted(settings.fints_hosts),
        available=bool(usable_banks(db)),
    )
