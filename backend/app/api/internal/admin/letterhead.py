"""Sys → Organisation: Briefpapier (PDF) und Satzspiegel der Rechnungen (Festlegung S-4 vom 21.12.2026)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.schemas.common import Message
from app.services import audit, clamav
from app.services import document_pdf as pdf
from app.services import letterhead as svc
from app.services.billing import issuer_snapshot
from app.services.documents import get_document_numbers
from app.services.organization import get_organization

router = APIRouter(prefix="/admin/letterhead", tags=["Administration: Organisation"])
_org = require_system("system.org.manage")
_org_view = require_any_system("system.org.read", "system.org.manage")


class LetterheadInfo(BaseModel):
    filename: str
    page_count: int
    sha256: str
    created_at: datetime


class LayoutOut(svc.DocumentLayout):
    version: int


class LetterheadOut(BaseModel):
    letterhead: LetterheadInfo | None
    layout: LayoutOut


class LayoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    values: dict[str, Any]


def _out(db: Session) -> LetterheadOut:
    current = svc.active_letterhead(db)
    layout, version = svc.get_layout(db)
    return LetterheadOut(
        letterhead=LetterheadInfo(
            filename=current.filename,
            page_count=current.page_count,
            sha256=current.sha256,
            created_at=current.created_at,
        )
        if current
        else None,
        layout=LayoutOut(version=version, **layout.model_dump()),
    )


@router.get("", response_model=LetterheadOut)
def read(_: Principal = Depends(_org_view), db: Session = Depends(get_db)) -> LetterheadOut:
    return _out(db)


@router.put("", response_model=LetterheadOut)
async def upload(
    file: UploadFile = File(...), actor: Principal = Depends(_org), db: Session = Depends(get_db)
) -> LetterheadOut:
    data = await file.read(svc.MAX_SIZE + 1)
    try:
        pages = svc.inspect_pdf(data)
    except svc.LetterheadError as exc:
        raise bad_request(str(exc), code="letterhead_invalid") from None
    try:
        result = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Die Virenprüfung ist gerade nicht verfügbar. Bitte später erneut versuchen.", code="scanner_unavailable"
        ) from None
    if not result.clean:
        audit.record(
            db,
            "config.letterhead.rejected",
            actor.actor,
            object_type="config",
            object_id="letterhead",
            details={"signature": result.signature},
        )
        db.commit()
        raise bad_request("Die Virenprüfung hat das Briefpapier abgelehnt.", code="virus_found")
    row = svc.store_letterhead(db, file.filename or "", data, pages, actor.user.id)
    audit.record(
        db,
        "config.letterhead.updated",
        actor.actor,
        object_type="config",
        object_id="letterhead",
        details={"filename": row.filename, "sha256": row.sha256, "pages": pages},
    )
    db.commit()
    return _out(db)


@router.delete("", response_model=Message)
def remove(actor: Principal = Depends(_org), db: Session = Depends(get_db)) -> Message:
    """Briefpapier abschalten. Es bleibt gespeichert, weil festgeschriebene Rechnungen darauf verweisen."""
    old = svc.deactivate(db)
    if old is not None:
        audit.record(
            db,
            "config.letterhead.removed",
            actor.actor,
            object_type="config",
            object_id="letterhead",
            details={"filename": old.filename, "sha256": old.sha256},
        )
        db.commit()
    return Message(message="Neue Rechnungen werden ohne Briefpapier erstellt.")


def _field_message(error: Any) -> str:
    if error.get("type") == "value_error":
        return str(error.get("msg", "")).removeprefix("Value error, ") or "Ungültiger Wert"
    return "Bitte eine ganze Zahl im zulässigen Bereich angeben."


@router.put("/layout", response_model=LetterheadOut)
def write_layout(body: LayoutIn, actor: Principal = Depends(_org), db: Session = Depends(get_db)) -> LetterheadOut:
    old, version = svc.get_layout(db)
    if version != body.version:
        raise conflict()
    unknown = set(body.values) - set(svc.DocumentLayout.model_fields)
    if unknown:
        raise bad_request("Unbekannte Angaben: " + ", ".join(sorted(unknown)))
    try:
        new = svc.DocumentLayout.model_validate({**old.model_dump(), **body.values})
    except ValidationError as exc:
        fields = {".".join(str(p) for p in e["loc"]) or "_": _field_message(e) for e in exc.errors()}
        general = fields.pop("_", None)
        raise bad_request(general or "Bitte prüfen Sie die markierten Eingaben.", fields) from exc
    svc.save_layout(db, new, actor.user.id)
    changes = {
        k: {"old": v, "new": new.model_dump()[k]} for k, v in old.model_dump().items() if new.model_dump()[k] != v
    }
    audit.record(
        db, "config.document_layout.updated", actor.actor, object_type="config", object_id="layout", details=changes
    )
    db.commit()
    return _out(db)


@router.get("/preview", response_class=Response)
def preview(_: Principal = Depends(_org_view), db: Session = Depends(get_db)) -> Response:
    """Beispielrechnung mit erfundenen Angaben auf dem aktuellen Briefpapier; wird nicht gespeichert."""
    today = berlin_today()
    org = get_organization(db)
    layout = svc.get_layout(db)[0]
    current = svc.active_letterhead(db)
    numbers = get_document_numbers(db)[0]
    fmt = numbers.of("contribution_invoice")
    number = fmt.format(today.year, 1)
    data = pdf.DocumentData(
        title=fmt.title,
        number=number,
        issue_date=today,
        recipient={
            "kind": "person",
            "salutation": "Frau",
            "first_name": "Erika",
            "last_name": "Musterfrau",
            "street": "Musterstraße 1",
            "postal_code": "12345",
            "city": "Musterstadt",
            "country": "DE",
        },
        issuer=issuer_snapshot(org),
        layout=layout,
        info=[
            ("Rechnungsnummer", number),
            ("Rechnungsdatum", today.strftime("%d.%m.%Y")),
            ("Mitgliedsnummer", "10.001"),
            ("Zeitraum", f"01.01.{today.year} – 31.12.{today.year}"),
            ("Fällig am", date(today.year, 12, 31).strftime("%d.%m.%Y")),
        ],
        subject="Vorschau mit erfundenen Angaben",
        intro="Sehr geehrte Frau Musterfrau,\n\ndies ist eine Vorschau des Briefpapiers mit erfundenen Angaben.",
        positions=[
            pdf.Position(f"Mitgliedsbeitrag {today.year}", Decimal("40.00")),
            pdf.Position("zzgl. persönlicher Beitrag", Decimal("10.00")),
        ],
        total=Decimal("50.00"),
        transfer_reference=f"{number}, 10.001" if org.iban else None,
        due_date=date(today.year, 12, 31),
        closing=f"Mit freundlichen Grüßen\n{org.name}",
    )
    content = pdf.render(data, current.content if current else None)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="Vorschau-Briefpapier.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
