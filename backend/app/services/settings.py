"""Allgemeine Einstellungen in der Datenbank (ohne Neustart wirksam, Sys → System → Einstellungen)."""

import re
import uuid
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.models import Setting

_URL = re.compile(r"https?://[A-Za-z0-9.\-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~\-/]*)?")
_LOCALHOST = re.compile(r"http://(localhost|127\.0\.0\.1)(:[0-9]{1,5})?(/.*)?")


class AppLinkSetting(BaseModel):
    """Verweis auf eine andere VAMIREO-Anwendung (TA-Q01–Q04). Die Reihenfolge der Liste ist die Anzeigereihenfolge."""

    name: str = Field(min_length=1, max_length=60)
    url: str = Field(default="", max_length=200)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Bitte einen Namen angeben")
        return v

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v:
            return v
        # Nur https://, im Testbetrieb zusätzlich http://localhost (TA-Q03)
        if not (v.startswith("https://") and _URL.fullmatch(v)) and not _LOCALHOST.fullmatch(v):
            raise ValueError("Adresse im Format https://host[:port][/pfad] angeben")
        return v


class SystemSettings(BaseModel):
    session_idle_minutes: int = Field(default=30, ge=5, le=480)
    session_absolute_hours: int = Field(default=10, ge=1, le=24)
    local_lockout_threshold: int = Field(default=5, ge=3, le=20)
    local_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    login_rate_limit_per_ip: int = Field(default=20, ge=5, le=1000)
    # Basisadresse der Anwendung für Links in E-Mails, z. B. https://verein.example.de (TA-M08)
    app_base_url: str = Field(default="", max_length=200)
    # Update-Mitteilung per E-Mail an alle aktiven Personen bei jeder neuen Version (TA-M07)
    release_mail_enabled: bool = True
    # Verknüpfungen zu anderen VAMIREO-Anwendungen unten in der Navigation (TA-Q02)
    app_links: list[AppLinkSetting] = Field(
        default_factory=lambda: [
            AppLinkSetting(name="VAMIREO.doku"),
            AppLinkSetting(name="VAMIREO.erp"),
            AppLinkSetting(name="VAMIREO.project"),
        ],
        max_length=20,
    )
    # Aufbewahrung des Audit-Protokolls (TA-X04)
    audit_retention_months: int = Field(default=24, ge=6, le=120)
    # Gelesene Benachrichtigungen werden nach dieser Frist gelöscht (TA-BN03)
    notification_retention_days: int = Field(default=90, ge=7, le=730)

    @field_validator("app_base_url")
    @classmethod
    def _base_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if v and not _URL.fullmatch(v):
            raise ValueError("Adresse im Format https://host[:port][/pfad] angeben")
        return v

    @model_validator(mode="after")
    def _unique_links(self) -> "SystemSettings":
        names = [link.name.lower() for link in self.app_links]
        if len(set(names)) != len(names):
            raise ValueError("Jede Anwendung darf nur einmal in der Liste stehen")
        return self


_KEY = "system"


def get_system_settings(db: Session) -> SystemSettings:
    row = db.get(Setting, _KEY)
    data: dict[str, Any] = row.value if row and isinstance(row.value, dict) else {}
    # Nicht mehr bekannte Schlüssel älterer Fassungen werden ignoriert
    return SystemSettings.model_validate({k: v for k, v in data.items() if k in SystemSettings.model_fields})


def get_system_settings_version(db: Session) -> int:
    row = db.get(Setting, _KEY)
    return row.version if row else 0


def save_system_settings(db: Session, new: SystemSettings, user_id: uuid.UUID | None) -> Setting:
    row = db.get(Setting, _KEY)
    if row is None:
        row = Setting(key=_KEY, value=new.model_dump(mode="json"), updated_by=user_id)
        db.add(row)
    else:
        row.value = new.model_dump(mode="json")
        row.updated_by = user_id
    db.flush()
    return row
