"""Sys → Vereinseinstellungen → Portal (0.6.0, OE-07, W-1, W-7, W-14).

Schalter (Voreinstellung aus), Texte, Sammelpostfach, Grenzwerte des Missbrauchsschutzes und die Rechtstexte in
Fassungen. Eingeschaltet werden kann das Portal nur, wenn alle Voraussetzungen erfüllt sind. Mitgliederdaten werden
hier nicht angezeigt.
"""

import ipaddress
import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.authn.deps import client_ip, require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today
from app.db.session import get_db
from app.models import LegalDocument
from app.models.portal import LEGAL_KIND_LABELS, LEGAL_KINDS
from app.services import audit, clamav
from app.services import portal as svc

router = APIRouter(prefix="/admin/portal", tags=["Administration: Portal"])
_manage = require_system("system.portal.manage")
_view = require_any_system("system.portal.read", "system.portal.manage")


class LegalDocumentOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    version_label: str
    valid_from: date
    filename: str
    size_bytes: int
    sha256: str
    created_at: datetime
    withdrawn_at: datetime | None
    withdrawn_reason: str | None
    #: gilt heute / gilt künftig / abgelöst / zurückgezogen
    state: str


class PortalAdminOut(BaseModel):
    settings: svc.PortalSettings
    version: int
    public_path: str
    missing: list[str]
    documents: list[LegalDocumentOut]
    kinds: dict[str, str]


class PortalSettingsIn(svc.PortalSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


class WithdrawIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


def _doc_out(doc: LegalDocument, current_ids: set[uuid.UUID], today: date) -> LegalDocumentOut:
    if doc.withdrawn_at is not None:
        state = "zurückgezogen"
    elif doc.id in current_ids:
        state = "gilt heute"
    elif doc.valid_from > today:
        state = "gilt künftig"
    else:
        state = "abgelöst"
    return LegalDocumentOut(
        id=doc.id,
        kind=doc.kind,
        kind_label=LEGAL_KIND_LABELS[doc.kind],
        version_label=doc.version_label,
        valid_from=doc.valid_from,
        filename=doc.filename,
        size_bytes=doc.size_bytes,
        sha256=doc.sha256,
        created_at=doc.created_at,
        withdrawn_at=doc.withdrawn_at,
        withdrawn_reason=doc.withdrawn_reason,
        state=state,
    )


def _out(db: Session) -> PortalAdminOut:
    today = berlin_today()
    current_ids = {d.id for d in (svc.current_document(db, k, today) for k in LEGAL_KINDS) if d is not None}
    return PortalAdminOut(
        settings=svc.get_settings(db),
        version=svc.get_settings_version(db),
        public_path=svc.PUBLIC_PATH,
        missing=svc.missing_requirements(db),
        documents=[_doc_out(d, current_ids, today) for d in svc.list_documents(db)],
        kinds=LEGAL_KIND_LABELS,
    )


def _field_message(error: Any) -> str:
    if error.get("type") == "value_error":
        return str(error.get("msg", "")).removeprefix("Value error, ") or "Ungültiger Wert"
    return "Ungültiger Wert"


class ConnectionOut(BaseModel):
    """Wie die Anwendung die Adresse dieser Anfrage sieht (0.6.3): Prüfhilfe für VEREIN_TRUSTED_PROXIES."""

    address: str | None
    #: public | internal | unknown
    scope: str


def _scope(address: str | None) -> str:
    try:
        ip = ipaddress.ip_address(address or "")
    except ValueError:
        return "unknown"
    return "public" if ip.is_global else "internal"


@router.get("/connection", response_model=ConnectionOut)
def connection(request: Request, _: Principal = Depends(_view)) -> ConnectionOut:
    address = client_ip(request)
    return ConnectionOut(address=address, scope=_scope(address))


@router.get("", response_model=PortalAdminOut)
def read(_: Principal = Depends(_view), db: Session = Depends(get_db)) -> PortalAdminOut:
    return _out(db)


@router.put("", response_model=PortalAdminOut)
def write(body: PortalSettingsIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)) -> PortalAdminOut:
    if svc.get_settings_version(db) != body.version:
        raise conflict()
    old = svc.get_settings(db)
    try:
        new = svc.PortalSettings.model_validate(body.model_dump(exclude={"version"}))
    except ValidationError as exc:  # pragma: no cover - bereits durch das Eingabemodell geprüft
        raise bad_request(
            "Bitte prüfen Sie die markierten Eingaben.",
            {".".join(str(p) for p in e["loc"]): _field_message(e) for e in exc.errors()},
        ) from exc
    if new.enabled and not old.enabled:
        missing = svc.missing_requirements(db)
        if missing:
            raise bad_request(
                "Das Portal kann noch nicht eingeschaltet werden. Es fehlt: " + "; ".join(missing) + ".",
                code="portal_not_ready",
            )
    svc.save_settings(db, new, actor.user.id)
    # Texte werden nicht ins Protokoll geschrieben, nur welche Angaben sich geändert haben
    changed = sorted(k for k, v in old.model_dump().items() if new.model_dump()[k] != v)
    details: dict[str, Any] = {"changed": changed}
    if "enabled" in changed:
        details["enabled"] = new.enabled
    audit.record(db, "config.portal.updated", actor.actor, object_type="config", object_id="portal", details=details)
    db.commit()
    return _out(db)


@router.post("/documents", response_model=PortalAdminOut, status_code=201)
async def add_document(
    kind: str = Form(...),
    version_label: str = Form(..., max_length=100),
    valid_from: date = Form(...),
    file: UploadFile = File(...),
    actor: Principal = Depends(_manage),
    db: Session = Depends(get_db),
) -> PortalAdminOut:
    data = await file.read(svc.MAX_LEGAL_SIZE + 1)
    try:
        if kind not in LEGAL_KINDS:
            raise svc.PortalError("Unbekannte Art des Rechtstexts.")
        svc.check_pdf(data)
    except svc.PortalError as exc:
        raise bad_request(str(exc), code="legal_document_invalid") from None
    try:
        result = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Die Virenprüfung ist gerade nicht verfügbar. Bitte später erneut versuchen.", code="scanner_unavailable"
        ) from None
    if not result.clean:
        audit.record(
            db,
            "config.portal.document_rejected",
            actor.actor,
            object_type="config",
            object_id="portal",
            details={"kind": kind, "signature": result.signature},
        )
        db.commit()
        raise bad_request("Die Virenprüfung hat die Datei abgelehnt.", code="virus_found")
    try:
        doc = svc.add_document(db, kind, version_label, valid_from, file.filename or "", data, actor.user.id)
    except svc.PortalError as exc:
        raise bad_request(str(exc), code="legal_document_invalid") from None
    audit.record(
        db,
        "config.portal.document_added",
        actor.actor,
        object_type="legal_document",
        object_id=str(doc.id),
        details={
            "kind": doc.kind,
            "version_label": doc.version_label,
            "valid_from": doc.valid_from.isoformat(),
            "filename": doc.filename,
            "sha256": doc.sha256,
        },
    )
    db.commit()
    return _out(db)


@router.post("/documents/{doc_id}/withdraw", response_model=PortalAdminOut)
def withdraw_document(
    doc_id: uuid.UUID, body: WithdrawIn, actor: Principal = Depends(_manage), db: Session = Depends(get_db)
) -> PortalAdminOut:
    doc = db.get(LegalDocument, doc_id, with_for_update=True)
    if doc is None:
        raise not_found()
    try:
        svc.withdraw_document(db, doc, body.reason, actor.user.id)
    except svc.PortalError as exc:
        raise bad_request(str(exc), code="legal_document_locked") from None
    audit.record(
        db,
        "config.portal.document_withdrawn",
        actor.actor,
        object_type="legal_document",
        object_id=str(doc.id),
        details={"kind": doc.kind, "version_label": doc.version_label, "reason": doc.withdrawn_reason},
    )
    db.commit()
    return _out(db)


@router.get("/documents/{doc_id}/file")
def document_file(doc_id: uuid.UUID, _: Principal = Depends(_view), db: Session = Depends(get_db)) -> Response:
    doc = db.get(LegalDocument, doc_id)
    if doc is None:
        raise not_found()
    return Response(
        doc.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{doc.filename}"', "Cache-Control": "no-store"},
    )
