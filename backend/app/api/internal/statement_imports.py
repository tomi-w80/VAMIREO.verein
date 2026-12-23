"""Dateiimport von Kontoauszügen (Phase 0.4.1, V-F-05).

Rechte: ``finance.read`` (Importe und Vorschau ansehen, Original herunterladen), ``finance.statements.import``
(hochladen, zuordnen, übernehmen, verwerfen). Hochgeladene Dateien werden vor dem Lesen auf Viren geprüft (TA-X02).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict
from app.db.session import get_db
from app.domain import bank_statements as bs
from app.models import BankSyncRun, FinanceAccount, StatementImport, StatementImportRow, User
from app.services import audit, clamav
from app.services import finance as finance_svc
from app.services import statement_import as svc

router = APIRouter(prefix="/finance", tags=["Finanzen"])
_READ, _IMPORT = "finance.read", "finance.statements.import"
_read = require_object_permission(_READ)
_import = require_object_permission(_IMPORT)


class ImportBrief(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    format: str
    format_label: str
    file_name: str
    file_size: int
    status: str
    period: list[str] | None
    counts: dict[str, Any]
    imported: int | None
    created_at: datetime
    created_by: str | None
    applied_at: datetime | None
    #: Herkunft (0.4.4): "file" (hochgeladen), "bank" (Abruf) oder "simulation" (Abruf über den Simulationsadapter)
    origin: str


class ImportDetail(ImportBrief):
    file_sha256: str
    account_name: str
    account_iban: str | None
    errors: list[str]
    warnings: list[str]
    statements: list[dict[str, Any]]
    needs_mapping: bool
    headers: list[str]
    csv_mapping: dict[str, Any] | None
    csv_fields: dict[str, str]
    date_formats: list[str]
    #: Kontostand der Anwendung jetzt und nach der Übernahme (zum Abgleich mit dem Endsaldo laut Auszug)
    balance_now: Decimal
    balance_after: Decimal
    has_source: bool
    version: int
    can_import: bool


class RowOut(BaseModel):
    id: uuid.UUID
    position: int
    action: str
    action_label: str
    messages: list[str]
    include: bool
    transaction_id: uuid.UUID | None
    values: dict[str, Any]


class RowPage(BaseModel):
    items: list[RowOut]
    total: int
    page: int
    page_size: int


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


class MappingIn(VersionIn):
    mapping: svc.CsvMapping


class IncludeIn(VersionIn):
    include: bool


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.display_name if user else None


def _brief(db: Session, imp: StatementImport) -> dict[str, Any]:
    summary = imp.summary or {}
    return {
        "id": imp.id,
        "account_id": imp.account_id,
        "format": imp.format,
        "format_label": bs.FORMAT_LABELS.get(imp.format, imp.format),
        "file_name": imp.file_name,
        "file_size": imp.file_size,
        "status": imp.status,
        "period": summary.get("period"),
        "counts": summary.get("counts") or {},
        "imported": summary.get("imported"),
        "created_at": imp.created_at,
        "created_by": _user_name(db, imp.created_by),
        "applied_at": imp.applied_at,
        "origin": _origin(db, imp),
    }


def _origin(db: Session, imp: StatementImport) -> str:
    run = db.scalar(select(BankSyncRun).where(BankSyncRun.statement_import_id == imp.id).limit(1))
    if run is None:
        return "file"
    return "simulation" if run.simulation else "bank"


def _detail(db: Session, imp: StatementImport, principal: Principal) -> ImportDetail:
    acc = db.get(FinanceAccount, imp.account_id)
    assert acc is not None
    summary = imp.summary or {}
    balance_now = finance_svc.balances(db, [acc.id])[acc.id][0]
    counts = summary.get("counts") or {}
    pending = Decimal(counts.get("sum_in", "0")) + Decimal(counts.get("sum_out", "0"))
    return ImportDetail(
        **_brief(db, imp),
        file_sha256=imp.file_sha256,
        account_name=acc.name,
        account_iban=acc.iban,
        errors=summary.get("errors") or [],
        warnings=summary.get("warnings") or [],
        statements=summary.get("statements") or [],
        needs_mapping=bool(summary.get("needs_mapping")),
        headers=summary.get("headers") or [],
        csv_mapping=imp.csv_mapping,
        csv_fields=bs.CSV_FIELD_LABELS,
        date_formats=["auto", *bs.DATE_FORMATS],
        balance_now=balance_now,
        balance_after=balance_now + (pending if imp.status == "analyzed" else Decimal("0.00")),
        has_source=imp.source_data is not None,
        version=imp.version,
        can_import=principal.holds(_IMPORT),
    )


def _load(db: Session, principal: Principal, perm: str, import_id: uuid.UUID) -> StatementImport:
    return visible_or_404(principal, perm, db.get(StatementImport, import_id))


@router.get("/accounts/{account_id}/statement-imports", response_model=list[ImportBrief])
def list_imports(
    account_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[ImportBrief]:
    acc = visible_or_404(principal, _READ, db.get(FinanceAccount, account_id))
    imports = db.scalars(
        select(StatementImport)
        .where(StatementImport.account_id == acc.id)
        .order_by(StatementImport.created_at.desc())
        .limit(200)
    ).all()
    return [ImportBrief(**_brief(db, i)) for i in imports]


@router.post("/accounts/{account_id}/statement-imports", response_model=ImportDetail, status_code=201)
async def upload(
    account_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: Principal = Depends(_import),
    db: Session = Depends(get_db),
) -> ImportDetail:
    """Kontoauszug hochladen und Probelauf erstellen. Gebucht wird erst mit „Übernehmen“."""
    acc = visible_or_404(principal, _IMPORT, db.get(FinanceAccount, account_id))
    data = await file.read(bs.MAX_FILE_BYTES + 1)
    if len(data) > bs.MAX_FILE_BYTES:
        raise bad_request(f"Die Datei ist größer als {bs.MAX_FILE_BYTES // (1024 * 1024)} MB.")
    try:
        result = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Die Virenprüfung ist gerade nicht verfügbar. Bitte später erneut versuchen.", code="scanner_unavailable"
        ) from None
    if not result.clean:
        audit.record(
            db,
            "finance.statement_rejected",
            principal.actor,
            object_type="finance_account",
            object_id=acc.id,
            details={"signature": result.signature},
        )
        db.commit()
        raise bad_request("Die Virenprüfung hat die Datei abgelehnt.", code="virus_found")
    imp = svc.create_import(db, acc, data, file.filename or "", principal.actor)
    db.commit()
    db.refresh(imp)
    return _detail(db, imp, principal)


@router.get("/statement-imports/{import_id}", response_model=ImportDetail)
def read_import(
    import_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> ImportDetail:
    return _detail(db, _load(db, principal, _READ, import_id), principal)


@router.get("/statement-imports/{import_id}/rows", response_model=RowPage)
def list_rows(
    import_id: uuid.UUID,
    action: list[str] = Query(default=[]),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    principal: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> RowPage:
    imp = _load(db, principal, _READ, import_id)
    if bad := [a for a in action if a not in svc.ACTION_LABELS]:
        raise bad_request("Unbekanntes Ergebnis: " + ", ".join(bad))
    conds = [StatementImportRow.import_id == imp.id]
    if action:
        conds.append(StatementImportRow.action.in_(action))
    total = db.scalar(select(func.count()).select_from(StatementImportRow).where(*conds)) or 0
    rows = db.scalars(
        select(StatementImportRow)
        .where(*conds)
        .order_by(StatementImportRow.position)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        RowOut(
            id=r.id,
            position=r.position,
            action=r.action,
            action_label=svc.ACTION_LABELS[r.action],
            messages=r.messages or [],
            include=r.include,
            transaction_id=r.transaction_id,
            values={k: v for k, v in r.values.items() if k not in ("fingerprint", "errors")},
        )
        for r in rows
    ]
    return RowPage(items=items, total=total, page=page, page_size=page_size)


@router.put("/statement-imports/{import_id}/mapping", response_model=ImportDetail)
def set_mapping(
    import_id: uuid.UUID, body: MappingIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> ImportDetail:
    imp = _load(db, principal, _IMPORT, import_id)
    svc.set_mapping(db, imp, body.version, body.mapping, principal.actor)
    db.commit()
    db.refresh(imp)
    return _detail(db, imp, principal)


@router.put("/statement-imports/{import_id}/rows/{row_id}", response_model=ImportDetail)
def set_include(
    import_id: uuid.UUID,
    row_id: uuid.UUID,
    body: IncludeIn,
    principal: Principal = Depends(_import),
    db: Session = Depends(get_db),
) -> ImportDetail:
    imp = _load(db, principal, _IMPORT, import_id)
    row = db.get(StatementImportRow, row_id)
    if row is None or row.import_id != imp.id:
        raise bad_request("Unbekannte Zeile")
    svc.set_include(db, imp, row, body.version, body.include, principal.actor)
    db.commit()
    db.refresh(imp)
    return _detail(db, imp, principal)


@router.post("/statement-imports/{import_id}/apply", response_model=ImportDetail)
def apply(
    import_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> ImportDetail:
    imp = _load(db, principal, _IMPORT, import_id)
    try:
        svc.apply(db, imp, body.version, principal.actor)
        db.commit()
    except svc.StaleAnalysis:
        db.commit()
        raise bad_request(
            "Seit dem Probelauf haben sich die Umsätze des Kontos geändert. Die Vorschau wurde neu berechnet; "
            "bitte prüfen und erneut übernehmen.",
            code="stale_analysis",
        ) from None
    except IntegrityError:
        db.rollback()
        raise conflict() from None
    db.refresh(imp)
    return _detail(db, imp, principal)


@router.post("/statement-imports/{import_id}/discard", response_model=ImportDetail)
def discard(
    import_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_import), db: Session = Depends(get_db)
) -> ImportDetail:
    imp = _load(db, principal, _IMPORT, import_id)
    svc.discard(db, imp, body.version, principal.actor)
    db.commit()
    db.refresh(imp)
    return _detail(db, imp, principal)


@router.get("/statement-imports/{import_id}/source")
def download_source(
    import_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> Response:
    """Originaldatei unverändert (Beleg zum Import)."""
    imp = _load(db, principal, _READ, import_id)
    if imp.source_data is None:
        raise bad_request("Die Originaldatei wurde mit dem Verwerfen gelöscht.")
    audit.record(db, "finance.statement_downloaded", principal.actor, object_type="statement_import", object_id=imp.id)
    db.commit()
    return Response(
        content=imp.source_data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(imp.file_name)}",
            "X-Content-Type-Options": "nosniff",
        },
    )
