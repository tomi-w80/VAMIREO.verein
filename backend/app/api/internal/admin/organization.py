"""Sys → Organisation: Vereinsstammdaten und Logo (TA-O01–O04, V-R-01)."""

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import utcnow
from app.db.session import get_db
from app.models import BrandingAsset
from app.schemas.common import Message
from app.services import audit
from app.services.organization import Organization, get_organization, get_organization_version, save_organization

router = APIRouter(prefix="/admin/organization", tags=["Administration: Organisation"])
_org = require_system("system.org.manage")
_org_view = require_any_system("system.org.read", "system.org.manage")

# Prüfung nach Inhalt, nicht nach Endung; SVG wird nicht angenommen (TA-O02, TA-O04)
_LOGO_TYPES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp"}
_MAX_LOGO = 1_000_000
# Vertrauliche Angaben: im Audit-Protokoll nur als „geändert“ vermerkt
_CONFIDENTIAL = {"tax_number", "vat_id", "creditor_id", "exemption_notice_date", "exemption_notice_note"}


class OrganizationOut(Organization):
    version: int
    logo_custom: bool


class OrganizationIn(BaseModel):
    """Vollständige Angaben; geprüft wird das Ergebnis."""

    model_config = ConfigDict(extra="forbid")
    version: int
    values: dict[str, Any]


def _out(db: Session) -> OrganizationOut:
    return OrganizationOut(
        version=get_organization_version(db),
        logo_custom=db.get(BrandingAsset, "logo") is not None,
        **get_organization(db).model_dump(),
    )


def _field_message(error: Any) -> str:
    if error.get("type") == "value_error":
        return str(error.get("msg", "")).removeprefix("Value error, ") or "Ungültiger Wert"
    if error.get("type") == "missing":
        return "Pflichtfeld"
    return "Ungültiger Wert"


@router.get("", response_model=OrganizationOut)
def read(_: Principal = Depends(_org_view), db: Session = Depends(get_db)) -> OrganizationOut:
    return _out(db)


@router.put("", response_model=OrganizationOut)
def write(body: OrganizationIn, actor: Principal = Depends(_org), db: Session = Depends(get_db)) -> OrganizationOut:
    if get_organization_version(db) != body.version:
        raise conflict()
    unknown = set(body.values) - set(Organization.model_fields)
    if unknown:
        raise bad_request("Unbekannte Angaben: " + ", ".join(sorted(unknown)))
    old = get_organization(db).model_dump(mode="json")
    try:
        new = Organization.model_validate({**old, **body.values})
    except ValidationError as exc:
        fields = {".".join(str(p) for p in e["loc"]): _field_message(e) for e in exc.errors()}
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", fields) from exc
    save_organization(db, new, actor.user.id)
    changes: dict[str, Any] = {}
    for key, value in new.model_dump(mode="json").items():
        if old.get(key) != value:
            changes[key] = "geändert" if key in _CONFIDENTIAL else {"old": old.get(key), "new": value}
    audit.record(
        db, "config.organization.updated", actor.actor, object_type="config", object_id="organization", details=changes
    )
    db.commit()
    return _out(db)


@router.put("/logo", response_model=Message)
async def upload_logo(
    file: UploadFile = File(...), actor: Principal = Depends(_org), db: Session = Depends(get_db)
) -> Message:
    data = await file.read(_MAX_LOGO + 1)
    if len(data) > _MAX_LOGO:
        raise bad_request("Das Logo darf höchstens 1 MB groß sein.")
    content_type = next((t for sig, t in _LOGO_TYPES.items() if data.startswith(sig)), None)
    if content_type == "image/webp" and data[8:12] != b"WEBP":
        content_type = None
    if content_type is None:
        raise bad_request("Zulässig sind PNG, JPG oder WEBP.")
    digest = hashlib.sha256(data).hexdigest()
    asset = db.get(BrandingAsset, "logo")
    if asset is None:
        asset = BrandingAsset(key="logo", content_type=content_type, data=data, sha256=digest, updated_at=utcnow())
        db.add(asset)
    else:
        asset.content_type, asset.data, asset.sha256, asset.updated_at = content_type, data, digest, utcnow()
    asset.updated_by = actor.user.id
    audit.record(
        db,
        "config.logo.updated",
        actor.actor,
        object_type="config",
        object_id="logo",
        details={"sha256": digest, "content_type": content_type},
    )
    db.commit()
    return Message(message="Das Logo wurde gespeichert.")


@router.delete("/logo", response_model=Message)
def reset_logo(actor: Principal = Depends(_org), db: Session = Depends(get_db)) -> Message:
    asset = db.get(BrandingAsset, "logo")
    if asset is not None:
        db.delete(asset)
        audit.record(db, "config.logo.reset", actor.actor, object_type="config", object_id="logo")
        db.commit()
    return Message(message="Das VAMIREO-Logo wird wieder verwendet.")
