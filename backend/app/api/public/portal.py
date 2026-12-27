"""Öffentliche Schnittstelle des Mitgliederportals (0.6.0, V-P-01, OE-07).

Erreichbar ohne Anmeldung unter ``/api/public/v1/portal``. Die Endpunkte lesen keine Sitzung der internen Anwendung,
geben keine internen Kennungen und keine Mitgliederdaten aus. Ist das Portal ausgeschaltet, liefert ``/info`` nur
„nicht verfügbar“; alle anderen Endpunkte antworten mit 503. Anträge folgen ab 0.6.1.
"""

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db.session import get_db
from app.models import BrandingAsset
from app.models.portal import LEGAL_KIND_LABELS, LEGAL_KINDS
from app.services import organization
from app.services import portal as svc

router = APIRouter(prefix="/portal", tags=["Öffentlich: Mitgliederportal"])

_NO_STORE = {"Cache-Control": "no-store"}
UNAVAILABLE = "Das Portal ist derzeit nicht verfügbar."


def _require_enabled(db: Session) -> None:
    if not svc.is_enabled(db):
        raise AppError(503, "portal_disabled", UNAVAILABLE)


class PublicDocument(BaseModel):
    kind: str
    label: str
    version_label: str
    valid_from: str
    url: str


class PortalInfo(BaseModel):
    enabled: bool
    name: str
    message: str | None = None
    intro_text: str = ""
    #: nur, wenn der Verein ein eigenes Logo hinterlegt hat (TA-O03); sonst zeigt das Portal nur den Namen
    logo_url: str | None = None
    documents: list[PublicDocument] = []


class ImprintOut(BaseModel):
    name: str
    street: str | None
    postal_code: str | None
    city: str | None
    phone: str | None
    email: str | None
    website: str | None
    register_court: str | None
    register_number: str | None
    representatives: list[dict[str, str]]
    vat_id: str | None
    extra: str


@router.get("/info", response_model=PortalInfo)
def info(response: Response, db: Session = Depends(get_db)) -> PortalInfo:
    response.headers.update(_NO_STORE)
    org = organization.get_organization(db)
    if not svc.is_enabled(db):
        return PortalInfo(enabled=False, name=org.name, message=UNAVAILABLE)
    cfg = svc.get_settings(db)
    docs = []
    for kind in LEGAL_KINDS:
        doc = svc.current_document(db, kind)
        if doc is not None:
            docs.append(
                PublicDocument(
                    kind=kind,
                    label=LEGAL_KIND_LABELS[kind],
                    version_label=doc.version_label,
                    valid_from=doc.valid_from.isoformat(),
                    url=f"/api/public/v1/portal/documents/{kind}?v={doc.sha256[:12]}",
                )
            )
    asset = db.get(BrandingAsset, "logo")
    return PortalInfo(
        enabled=True,
        name=org.name,
        intro_text=cfg.intro_text,
        logo_url=f"/api/public/v1/branding/logo?v={asset.sha256[:12]}" if asset else None,
        documents=docs,
    )


@router.get("/imprint", response_model=ImprintOut)
def imprint(response: Response, db: Session = Depends(get_db)) -> ImprintOut:
    """Impressum aus Sys → Organisation (TA-O01) und der Ergänzung aus den Portal-Einstellungen."""
    _require_enabled(db)
    response.headers.update(_NO_STORE)
    org = organization.get_organization(db)
    return ImprintOut(
        name=org.name,
        street=org.street,
        postal_code=org.postal_code,
        city=org.city,
        phone=org.phone,
        email=str(org.email) if org.email else None,
        website=org.website,
        register_court=org.register_court,
        register_number=org.register_number,
        representatives=[{"name": r.name, "function": r.function} for r in org.representatives],
        vat_id=org.vat_id,
        extra=svc.get_settings(db).imprint_extra,
    )


@router.get("/documents/{kind}")
def document(kind: str, db: Session = Depends(get_db)) -> Response:
    """Gültige Fassung eines Rechtstexts als PDF (Satzung, Beitragsordnung, Datenschutzhinweise)."""
    _require_enabled(db)
    if kind not in LEGAL_KINDS:
        raise not_found("Dieses Dokument gibt es nicht.")
    doc = svc.current_document(db, kind)
    if doc is None:
        raise not_found("Dieses Dokument gibt es nicht.")
    return Response(
        doc.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{doc.filename}"',
            "Cache-Control": "public, max-age=300",
        },
    )
