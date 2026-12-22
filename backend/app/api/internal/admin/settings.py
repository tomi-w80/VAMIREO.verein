"""Sys → System → Einstellungen (TA-Q02, TA-M07, Sitzungen)."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.db.session import get_db
from app.schemas.admin import SystemSettingsIn, SystemSettingsOut
from app.services import audit, release_notes
from app.services.settings import SystemSettings, get_system_settings, get_system_settings_version, save_system_settings
from app.workers.trigger import RELEASE, trigger

router = APIRouter(prefix="/admin/settings", tags=["Administration: Einstellungen"])
_settings = require_system("system.settings.manage")
_settings_view = require_any_system("system.settings.read", "system.settings.manage")


def _field_message(error: Any) -> str:
    """Eigene Prüftexte der Einstellungen (z. B. Kontrast) anzeigen, sonst einen allgemeinen Hinweis."""
    if error.get("type") == "value_error":
        return str(error.get("msg", "")).removeprefix("Value error, ") or "Ungültiger Wert"
    return "Ungültiger Wert"


def _out(db: Session) -> SystemSettingsOut:
    s = get_system_settings(db)
    return SystemSettingsOut(
        version=get_system_settings_version(db),
        release_notification=release_notes.status(db),
        **s.model_dump(),
    )


@router.get("", response_model=SystemSettingsOut)
def read(_: Principal = Depends(_settings_view), db: Session = Depends(get_db)) -> SystemSettingsOut:
    return _out(db)


@router.put("", response_model=SystemSettingsOut)
def write(
    body: SystemSettingsIn, actor: Principal = Depends(_settings), db: Session = Depends(get_db)
) -> SystemSettingsOut:
    if get_system_settings_version(db) != body.version:
        raise conflict()
    old = get_system_settings(db).model_dump(mode="json")
    unknown = set(body.values) - set(SystemSettings.model_fields)
    if unknown:
        raise bad_request("Unbekannte Einstellungen: " + ", ".join(sorted(unknown)))
    try:
        new = SystemSettings.model_validate({**old, **body.values})
    except ValidationError as exc:
        fields = {".".join(str(p) for p in e["loc"]): _field_message(e) for e in exc.errors()}
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", fields) from exc
    save_system_settings(db, new, actor.user.id)
    audit.record(
        db,
        "config.settings.updated",
        actor.actor,
        object_type="config",
        object_id="system",
        details={k: {"old": old[k], "new": v} for k, v in new.model_dump(mode="json").items() if old.get(k) != v},
    )
    db.commit()
    if new.release_mail_enabled and not old.get("release_mail_enabled", True):
        trigger(RELEASE)
    return _out(db)
