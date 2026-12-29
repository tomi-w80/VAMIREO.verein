"""Stammdaten des Vereins (TA-O01, V-R-01). Ein Verein je Installation.

Die Angaben liegen als versionierter Eintrag in `settings` (Schlüssel ``organization``). Steuer-,
Freistellungs- und Gläubigerangaben sind vertraulich: Sie werden nur über Sys → Organisation mit dem
Recht ``system.org.manage`` angezeigt; öffentlich bzw. in der Kopfzeile erscheinen nur Name und Kurzname.
"""

import re
import uuid
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.domain import sepa
from app.models import Setting

_KEY = "organization"
DEFAULT_NAME = "Mein Verein e. V."


def _blank(v: object) -> object:
    return (" ".join(v.split()) or None) if isinstance(v, str) else v


class Representative(BaseModel):
    """Vertretungsberechtigte Person nach Satzung/Vereinsregister (§ 26 BGB)."""

    name: str = Field(min_length=1, max_length=200)
    function: str = Field(min_length=1, max_length=100)


class Organization(BaseModel):
    name: str = Field(default=DEFAULT_NAME, min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=60)
    street: str | None = Field(default=None, max_length=300)
    postal_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=200)
    country: str = Field(default="DE", pattern=r"^[A-Z]{2}$")
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    website: str | None = Field(default=None, max_length=200)
    # Vereinsregister
    register_court: str | None = Field(default=None, max_length=200)
    register_number: str | None = Field(default=None, max_length=50)
    representatives: list[Representative] = Field(default_factory=list, max_length=20)
    # Steuerliche Angaben – nur, soweit vorhanden; es werden keine Nummern erzeugt (V-B-05)
    tax_office: str | None = Field(default=None, max_length=200)
    tax_number: str | None = Field(default=None, max_length=30)
    vat_id: str | None = Field(default=None, max_length=20)
    exemption_notice_date: date | None = None
    exemption_notice_note: str | None = Field(default=None, max_length=1000)
    # Steuerbegünstigung für Zuwendungsbestätigungen (0.7.3, E-6): Freistellungsbescheid bzw. Anlage zum
    # Körperschaftsteuerbescheid („notice“) oder Feststellung nach § 60a AO („assessment_60a“); Datum in
    # ``exemption_notice_date``
    exemption_kind: Literal["notice", "assessment_60a"] | None = None
    #: letzter Veranlagungszeitraum laut Freistellungsbescheid, z. B. „2023“ oder „2021 bis 2023“
    exemption_period: str | None = Field(default=None, max_length=60)
    #: steuerbegünstigte Zwecke, z. B. „der Hilfe für Menschen mit Behinderung (§ 52 Abs. 2 Satz 1 Nr. 10 AO)“
    tax_privileged_purposes: str | None = Field(default=None, max_length=1000)
    # SEPA-Lastschrift
    creditor_id: str | None = Field(default=None, max_length=35)
    # Bankverbindung für Überweisungen auf Rechnungen und den GiroCode (B-14, ab 0.3.3)
    bank_account_holder: str | None = Field(default=None, max_length=70)
    iban: str | None = Field(default=None, max_length=34)
    bic: str | None = Field(default=None, max_length=11)
    bank_name: str | None = Field(default=None, max_length=200)
    # Geschäftsjahr: Monat des Beginns (1 = Kalenderjahr)
    fiscal_year_start_month: int = Field(default=1, ge=1, le=12)

    @field_validator(
        "short_name",
        "street",
        "postal_code",
        "city",
        "phone",
        "website",
        "register_court",
        "register_number",
        "tax_office",
        "tax_number",
        "vat_id",
        "exemption_notice_note",
        "exemption_period",
        "tax_privileged_purposes",
        "creditor_id",
        "email",
        "bank_account_holder",
        "iban",
        "bic",
        "bank_name",
        mode="before",
    )
    @classmethod
    def _strip(cls, v: object) -> object:
        return _blank(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Bitte den Namen des Vereins angeben")
        return v

    @field_validator("website")
    @classmethod
    def _website(cls, v: str | None) -> str | None:
        if v and not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:[0-9]{1,5})?(/[^\s<>\"]*)?", v):
            raise ValueError("Adresse im Format https://www.beispiel.de angeben")
        return v

    @field_validator("vat_id")
    @classmethod
    def _vat(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sepa.normalize(v)
        if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,13}", v):
            raise ValueError("Umsatzsteuer-Identifikationsnummer im Format DE123456789 angeben")
        return v

    @field_validator("creditor_id")
    @classmethod
    def _creditor(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sepa.normalize(v)
        if not sepa.is_valid_creditor_id(v):
            raise ValueError("Die Gläubiger-Identifikationsnummer ist ungültig (Prüfziffer oder Format)")
        return v

    @field_validator("iban")
    @classmethod
    def _iban(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sepa.normalize(v)
        if not sepa.is_valid_iban(v):
            raise ValueError("Die IBAN ist ungültig (Prüfziffer, Länge oder Format)")
        return v

    @field_validator("bic")
    @classmethod
    def _bic(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sepa.normalize(v)
        if not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", v):
            raise ValueError("BIC mit 8 oder 11 Zeichen angeben, z. B. GENODEF1ABC")
        return v


def get_organization(db: Session) -> Organization:
    row = db.get(Setting, _KEY)
    data: dict[str, Any] = row.value if row and isinstance(row.value, dict) else {}
    return Organization.model_validate(data)


def get_organization_version(db: Session) -> int:
    row = db.get(Setting, _KEY)
    return row.version if row else 0


def save_organization(db: Session, new: Organization, user_id: uuid.UUID | None) -> Setting:
    row = db.get(Setting, _KEY)
    if row is None:
        row = Setting(key=_KEY, value=new.model_dump(mode="json"), updated_by=user_id)
        db.add(row)
    else:
        row.value = new.model_dump(mode="json")
        row.updated_by = user_id
    db.flush()
    return row


def display_name(db: Session) -> str:
    org = get_organization(db)
    return org.short_name or org.name
