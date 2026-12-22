"""Importassistent (V-I-01 bis V-I-04): WISO-Mitgliederstammdaten und „Mitgliederliste“ (CSV, ab 0.3.7).

Alle Endpunkte verlangen das Recht members.import. Das Format steht im Importvorgang (``profile``).
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, forbidden, not_found
from app.db.session import get_db
from app.domain import member_list_csv as mlc
from app.domain import wiso_csv
from app.models import ImportBatch, ImportRow, User
from app.services import member_import as svc
from app.services import member_list_import as listsvc
from app.services.members import integrity_conflict

router = APIRouter(prefix="/member-imports", tags=["Mitglieder: Import"])
_import = require_object_permission("members.import")


PROFILES = {svc.PROFILE: wiso_csv.PROFILE_NAME, mlc.PROFILE: mlc.PROFILE_NAME}


class BatchListItem(BaseModel):
    id: uuid.UUID
    profile: str
    profile_name: str
    file_name: str
    status: str
    created_at: datetime
    created_by: str | None
    applied_at: datetime | None
    counts: dict[str, Any]


class BatchDetail(BaseModel):
    id: uuid.UUID
    version: int
    profile: str
    profile_name: str
    file_name: str
    file_sha256: str
    file_size: int
    source_available: bool
    #: Automatische Löschung der Originaldatei (OE-17); None, wenn sie bereits gelöscht ist
    source_expires_at: datetime | None
    encoding: str
    date_profile: str
    had_bom: bool
    line_ending: str
    status: str
    mode: str
    confirm_number_matches: bool
    art_mapping: dict[str, Any]
    #: WISO: Häufigkeit der ART-Werte; Mitgliederliste: Häufigkeit der Kategorie-Werte
    art_values: dict[str, int]
    #: Mitgliederliste: Zuordnung der Kategorien, Pooleintrag und Datum der ersten Rechnung
    options: dict[str, Any]
    #: Mitgliederliste: Fachrechte, die der Person für die Übernahme fehlen (Anzeige im Assistenten)
    missing_permissions: list[str] = []
    file_issues: list[dict[str, Any]]
    counts: dict[str, Any]
    analysis_hash: str | None
    created_at: datetime
    created_by: str | None
    analyzed_at: datetime | None
    applied_at: datetime | None
    applied_by: str | None


class RowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    line: int
    external_id: str | None
    values: dict[str, str]
    action: str
    messages: list[dict[str, Any]]
    changes: list[str]
    contact_id: uuid.UUID | None


class RowPage(BaseModel):
    total: int
    items: list[RowOut]


class AnalyzeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    mode: str
    confirm_number_matches: bool = False
    art_mapping: dict[str, Any] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    analysis_hash: str = Field(min_length=64, max_length=64)


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return f"{u.first_name} {u.last_name}".strip() if u else None


def _detail(db: Session, b: ImportBatch, principal: Principal) -> BatchDetail:
    counts = dict(b.counts or {})
    missing: list[str] = []
    if b.profile == mlc.PROFILE and b.status == "analyzed":
        missing = sorted(p for p in listsvc.required_permissions(db, b) if not principal.holds(p))
    art_values = counts.pop("art_values", {})
    return BatchDetail(
        id=b.id,
        version=b.version,
        profile=b.profile,
        profile_name=PROFILES.get(b.profile, b.profile),
        file_name=b.file_name,
        file_sha256=b.file_sha256,
        file_size=b.file_size,
        source_available=b.source_data is not None,
        source_expires_at=svc.source_expires_at(b),
        encoding=b.encoding,
        date_profile=b.date_profile,
        had_bom=b.had_bom,
        line_ending={"\r\n": "CRLF", "\n": "LF"}.get(b.line_ending, b.line_ending),
        status=b.status,
        mode=b.mode,
        confirm_number_matches=b.confirm_number_matches,
        art_mapping=b.art_mapping,
        art_values=art_values,
        options={k: v for k, v in (b.options or {}).items() if k != "encrypted"},
        missing_permissions=[listsvc.PERMISSION_LABELS[p] for p in missing],
        file_issues=b.file_issues,
        counts=counts,
        analysis_hash=b.analysis_hash,
        created_at=b.created_at,
        created_by=_name(db, b.created_by),
        analyzed_at=b.analyzed_at,
        applied_at=b.applied_at,
        applied_by=_name(db, b.applied_by),
    )


def _load(db: Session, principal: Principal, batch_id: uuid.UUID, *, lock: bool = False) -> ImportBatch:
    stmt = select(ImportBatch).where(ImportBatch.id == batch_id)
    batch = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    return visible_or_404(principal, "members.import", batch)


@router.get("", response_model=list[BatchListItem])
def list_batches(_: Principal = Depends(_import), db: Session = Depends(get_db)) -> list[BatchListItem]:
    batches = db.execute(select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(100)).scalars()
    return [
        BatchListItem(
            id=b.id,
            profile=b.profile,
            profile_name=PROFILES.get(b.profile, b.profile),
            file_name=b.file_name,
            status=b.status,
            created_at=b.created_at,
            created_by=_name(db, b.created_by),
            applied_at=b.applied_at,
            counts={k: v for k, v in (b.counts or {}).items() if k != "art_values"},
        )
        for b in batches
    ]


@router.post("", response_model=BatchDetail, status_code=201)
async def upload(
    file: UploadFile = File(...),
    encoding: wiso_csv.Encoding = Form(default=wiso_csv.Encoding.UTF8),
    date_profile: wiso_csv.DateProfile = Form(default=wiso_csv.DateProfile.DE),
    profile: str = Form(default=svc.PROFILE),
    principal: Principal = Depends(_import),
    db: Session = Depends(get_db),
) -> BatchDetail:
    """Datei hochladen und rein lesenden Probelauf erstellen. Der Mitgliederbestand bleibt unverändert."""
    if profile not in PROFILES:
        raise bad_request("Unbekanntes Importformat", {"profile": "Unzulässiger Wert"})
    data = await file.read(svc.MAX_FILE_BYTES + 1)
    name = file.filename or "import.csv"
    if profile == mlc.PROFILE:
        batch = listsvc.create_batch(db, data, name, encoding, principal.actor)
    else:
        batch = svc.create_batch(db, data, name, encoding, date_profile, principal.actor)
    db.commit()
    return _detail(db, batch, principal)


@router.get("/{batch_id}", response_model=BatchDetail)
def read(batch_id: uuid.UUID, principal: Principal = Depends(_import), db: Session = Depends(get_db)) -> BatchDetail:
    return _detail(db, _load(db, principal, batch_id), principal)


@router.get("/{batch_id}/rows", response_model=RowPage)
def rows(
    batch_id: uuid.UUID,
    action: list[str] = Query(default=[]),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    principal: Principal = Depends(_import),
    db: Session = Depends(get_db),
) -> RowPage:
    batch = _load(db, principal, batch_id)
    if bad := [a for a in action if a not in svc.ACTION_LABELS]:
        raise bad_request("Unbekanntes Ergebnis: " + ", ".join(bad))
    conds = [ImportRow.batch_id == batch.id]
    if action:
        conds.append(ImportRow.action.in_(action))
    total = db.execute(select(func.count()).select_from(ImportRow).where(*conds)).scalar_one()
    items = db.execute(
        select(ImportRow).where(*conds).order_by(ImportRow.line).offset((page - 1) * page_size).limit(page_size)
    ).scalars()
    return RowPage(total=total, items=[RowOut.model_validate(r) for r in items])


@router.post("/{batch_id}/analyze", response_model=BatchDetail)
def analyze(
    batch_id: uuid.UUID, body: AnalyzeIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> BatchDetail:
    """Probelauf mit geänderten Einstellungen wiederholen (rein lesend für den Mitgliederbestand)."""
    batch = _load(db, principal, batch_id, lock=True)
    if batch.profile == mlc.PROFILE:
        listsvc.reanalyze(
            db,
            batch,
            body.version,
            mode=body.mode,
            confirm_number_matches=body.confirm_number_matches,
            options=body.options,
        )
    else:
        svc.reanalyze(
            db,
            batch,
            body.version,
            mode=body.mode,
            confirm_number_matches=body.confirm_number_matches,
            art_mapping=body.art_mapping,
        )
    db.commit()
    return _detail(db, batch, principal)


@router.post("/{batch_id}/apply", response_model=BatchDetail)
def apply(
    batch_id: uuid.UUID, body: ApplyIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> BatchDetail:
    """Übernahme des geprüften Probelaufs in einer Transaktion."""
    batch = _load(db, principal, batch_id, lock=True)
    try:
        if batch.profile == mlc.PROFILE:
            if missing := {p for p in listsvc.required_permissions(db, batch) if not principal.holds(p)}:
                raise forbidden(listsvc.missing_permissions_message(missing))
            listsvc.apply_batch(db, batch, body.version, body.analysis_hash, principal.actor)
        else:
            svc.apply_batch(db, batch, body.version, body.analysis_hash, principal.actor)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise integrity_conflict() from None
    return _detail(db, batch, principal)


@router.post("/{batch_id}/discard", response_model=BatchDetail)
def discard(
    batch_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> BatchDetail:
    batch = _load(db, principal, batch_id, lock=True)
    svc.discard_batch(db, batch, body.version, principal.actor)
    db.commit()
    return _detail(db, batch, principal)


@router.post("/{batch_id}/delete-source", response_model=BatchDetail)
def delete_source(
    batch_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> BatchDetail:
    batch = _load(db, principal, batch_id, lock=True)
    svc.purge_source(db, batch, body.version, principal.actor)
    db.commit()
    return _detail(db, batch, principal)


@router.get("/{batch_id}/report.csv")
def report(
    batch_id: uuid.UUID,
    problems_only: bool = False,
    principal: Principal = Depends(_import),
    db: Session = Depends(get_db),
) -> Response:
    batch = _load(db, principal, batch_id)
    if batch.status == "discarded":
        raise not_found()
    module = listsvc if batch.profile == mlc.PROFILE else svc
    data = module.report_csv(db, batch, only_problems=problems_only)
    name = "fehlerbericht" if problems_only else "importbericht"
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}-{batch.created_at:%Y%m%d-%H%M}.csv"',
            "Cache-Control": "no-store",
        },
    )
