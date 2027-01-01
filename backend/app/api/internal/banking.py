"""Bankzugänge und Abruf (Phase 0.4.4, V-F-02, V-F-04, V-F-08, ADR 0001, docs/KONZEPT_PHASE_0.4.md §8).

Recht ``finance.banking.use``; jede Person sieht und nutzt nur ihre eigenen Bankzugänge. Ein Umsatzabruf erzeugt einen
Kontoauszug-Import und braucht deshalb zusätzlich ``finance.statements.import``. PIN und TAN kommen nur im Rumpf einer
Anfrage, werden nicht gespeichert und in keiner Antwort wiederholt.

FinTS (0.9.1): Bankwahl aus sys → Bankanbindung, TAN-Medium (FT-5), Hinweis bis zur Abnahme AT-05 (FT-6),
Rückmeldungen der Bank als Code und Text (FT-7) und die Grafik einer offenen Freigabe (photoTAN).
"""

import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.db.session import get_db
from app.models import BankConnection, BankSyncRun, FinanceAccount, FintsBank
from app.services import banking as svc
from app.services import fints_config

router = APIRouter(prefix="/finance/banking", tags=["Finanzen"])
_USE = "finance.banking.use"
_use = require_object_permission(_USE)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_bank_sync_runs_open" in str(exc.orig):
            raise bad_request("Für diesen Bankzugang läuft bereits ein Vorgang.") from None
        raise conflict() from None


class AdapterOut(BaseModel):
    code: str
    label: str
    simulation: bool


class BankOut(BaseModel):
    id: uuid.UUID
    name: str
    bank_code: str
    accepted_on: date | None


class BankMessageOut(BaseModel):
    code: str
    text: str


class TanMethodOut(BaseModel):
    code: str
    name: str
    decoupled: bool


class LinkedAccountOut(BaseModel):
    id: uuid.UUID
    iban: str
    name: str
    currency: str
    finance_account_id: uuid.UUID | None
    finance_account_name: str | None


class RunOut(BaseModel):
    id: uuid.UUID
    connection_id: uuid.UUID
    kind: str
    state: str
    simulation: bool
    finance_account_id: uuid.UUID | None
    date_from: date | None
    date_to: date | None
    tan_challenge: str | None
    tan_image: bool
    decoupled: bool
    expires_at: datetime | None
    bank_messages: list[BankMessageOut]
    statement_import_id: uuid.UUID | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ConnectionOut(BaseModel):
    id: uuid.UUID
    label: str
    adapter: str
    simulation: bool
    available: bool
    bank: BankOut | None
    login_hint: str
    status: str
    failed_pin_count: int
    tan_method: str | None
    tan_methods: list[TanMethodOut]
    tan_medium: str | None
    tan_media: list[str]
    last_synced_at: datetime | None
    accounts: list[LinkedAccountOut]
    runs: list[RunOut]
    version: int


class OverviewOut(BaseModel):
    adapters: list[AdapterOut]
    #: Banken für neue FinTS-Bankzugänge
    banks: list[BankOut]
    connections: list[ConnectionOut]


def _bank_out(b: FintsBank) -> BankOut:
    return BankOut(id=b.id, name=b.name, bank_code=b.bank_code, accepted_on=b.accepted_on)


def _run_out(r: BankSyncRun) -> RunOut:
    return RunOut(
        id=r.id,
        connection_id=r.connection_id,
        kind=r.kind,
        state=r.state,
        simulation=r.simulation,
        finance_account_id=r.finance_account_id,
        date_from=r.date_from,
        date_to=r.date_to,
        tan_challenge=r.tan_challenge if r.state == "tan_required" else None,
        tan_image=r.state == "tan_required" and r.tan_image is not None,
        decoupled=r.decoupled,
        expires_at=r.expires_at if r.state == "tan_required" else None,
        bank_messages=[BankMessageOut(**m) for m in (r.bank_messages or [])],
        statement_import_id=r.statement_import_id,
        error=r.error,
        created_at=r.created_at,
        finished_at=r.finished_at,
    )


def _connection_out(db: Session, c: BankConnection) -> ConnectionOut:
    bank = db.get(FintsBank, c.fints_bank_id) if c.fints_bank_id else None
    accounts = []
    for a in svc.accounts_of(db, c.id):
        fa = db.get(FinanceAccount, a.finance_account_id) if a.finance_account_id else None
        accounts.append(
            LinkedAccountOut(
                id=a.id,
                iban=a.iban,
                name=a.name,
                currency=a.currency,
                finance_account_id=a.finance_account_id,
                finance_account_name=fa.name if fa else None,
            )
        )
    return ConnectionOut(
        id=c.id,
        label=c.label,
        adapter=c.adapter,
        simulation=c.adapter == "simulation",
        available=svc.available(db, c),
        bank=_bank_out(bank) if bank else None,
        login_hint=c.login_hint,
        status=c.status,
        failed_pin_count=c.failed_pin_count,
        tan_method=c.tan_method,
        tan_methods=[TanMethodOut(**m) for m in c.tan_methods],
        tan_medium=c.tan_medium,
        tan_media=list(c.tan_media or []),
        last_synced_at=c.last_synced_at,
        accounts=accounts,
        runs=[_run_out(r) for r in svc.runs_of(db, c.id)],
        version=c.version,
    )


@router.get("", response_model=OverviewOut)
def overview(principal: Principal = Depends(_use), db: Session = Depends(get_db)) -> OverviewOut:
    conns = svc.list_connections(db, principal.actor.user_id)
    for c in conns:
        svc.expire_runs(db, c)
    db.commit()
    return OverviewOut(
        adapters=[AdapterOut(code=a.code, label=a.label, simulation=a.simulation) for a in svc.adapter_infos(db)],
        banks=[_bank_out(b) for b in fints_config.usable_banks(db)],
        connections=[_connection_out(db, c) for c in conns],
    )


@router.post("/connections", response_model=ConnectionOut, status_code=201)
def create_connection(
    body: svc.ConnectionIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> ConnectionOut:
    conn = svc.create_connection(db, body, principal.actor)
    _commit(db)
    return _connection_out(db, conn)


@router.patch("/connections/{connection_id}", response_model=ConnectionOut)
def update_connection(
    connection_id: uuid.UUID,
    body: svc.ConnectionUpdate,
    principal: Principal = Depends(_use),
    db: Session = Depends(get_db),
) -> ConnectionOut:
    conn = svc.own(db, connection_id, principal.actor.user_id)
    svc.update_connection(db, conn, body, principal.actor)
    _commit(db)
    return _connection_out(db, conn)


class VersionIn(BaseModel):
    version: int


@router.post("/connections/{connection_id}/delete", status_code=204)
def delete_connection(
    connection_id: uuid.UUID, body: VersionIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> Response:
    conn = svc.own(db, connection_id, principal.actor.user_id)
    svc.delete_connection(db, conn, body.version, principal.actor)
    _commit(db)
    return Response(status_code=204)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/connections/{connection_id}/unlock", response_model=ConnectionOut)
def unlock_connection(
    connection_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> ConnectionOut:
    conn = svc.own(db, connection_id, principal.actor.user_id)
    svc.unlock(db, conn, body.reason.strip(), principal.actor)
    _commit(db)
    return _connection_out(db, conn)


class LinkIn(BaseModel):
    finance_account_id: uuid.UUID | None


@router.put("/connections/{connection_id}/accounts/{account_id}", response_model=ConnectionOut)
def link_account(
    connection_id: uuid.UUID,
    account_id: uuid.UUID,
    body: LinkIn,
    principal: Principal = Depends(_use),
    db: Session = Depends(get_db),
) -> ConnectionOut:
    conn = svc.own(db, connection_id, principal.actor.user_id)
    svc.set_account_link(db, conn, account_id, body.finance_account_id, principal.actor)
    _commit(db)
    return _connection_out(db, conn)


class PinIn(BaseModel):
    """PIN nur für diesen Aufruf; sie wird nicht gespeichert (V-F-04)."""

    model_config = ConfigDict(extra="forbid")
    pin: str = Field(min_length=1, max_length=64)


@router.post("/connections/{connection_id}/sync", response_model=RunOut, status_code=201)
def start_sync(
    connection_id: uuid.UUID, body: PinIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> RunOut:
    conn = svc.own(db, connection_id, principal.actor.user_id)
    run = svc.start_sync(db, conn, body.pin, principal.actor)
    _commit(db)
    return _run_out(run)


class StatementIn(PinIn):
    finance_account_id: uuid.UUID
    date_from: date
    date_to: date


@router.post("/connections/{connection_id}/statement", response_model=RunOut, status_code=201)
def start_statement(
    connection_id: uuid.UUID, body: StatementIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> RunOut:
    if not principal.holds("finance.statements.import"):
        raise forbidden("Für den Abruf fehlt das Recht „Kontoauszüge importieren“.")
    conn = svc.own(db, connection_id, principal.actor.user_id)
    run = svc.start_statement(
        db, conn, body.finance_account_id, body.date_from, body.date_to, body.pin, principal.actor
    )
    _commit(db)
    return _run_out(run)


class ApprovalIn(PinIn):
    """Freigabe: TAN (bei TAN-Eingabe) bzw. leer bei entkoppelter Freigabe; beides wird nicht gespeichert."""

    tan: str | None = Field(default=None, max_length=20)


@router.post("/runs/{run_id}/approve", response_model=RunOut)
def approve(
    run_id: uuid.UUID, body: ApprovalIn, principal: Principal = Depends(_use), db: Session = Depends(get_db)
) -> RunOut:
    run, conn = svc.own_run(db, run_id, principal.actor.user_id)
    if run.kind == "statement" and not principal.holds("finance.statements.import"):
        raise forbidden("Für den Abruf fehlt das Recht „Kontoauszüge importieren“.")
    svc.submit(db, run, conn, body.pin, (body.tan or "").strip() or None, principal.actor)
    _commit(db)
    return _run_out(run)


_IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif"}


@router.get("/runs/{run_id}/tan-image")
def tan_image(run_id: uuid.UUID, principal: Principal = Depends(_use), db: Session = Depends(get_db)) -> Response:
    """Grafik der offenen Freigabe (z. B. photoTAN); nur für die eigene Person und nur solange der Vorgang offen ist."""
    run, conn = svc.own_run(db, run_id, principal.actor.user_id)
    svc.expire_runs(db, conn)
    db.commit()
    if run.state != "tan_required" or run.tan_image is None or run.tan_image_type not in _IMAGE_TYPES:
        raise not_found()
    return Response(
        content=run.tan_image,
        media_type=run.tan_image_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
def cancel(run_id: uuid.UUID, principal: Principal = Depends(_use), db: Session = Depends(get_db)) -> RunOut:
    run, conn = svc.own_run(db, run_id, principal.actor.user_id)
    svc.cancel(db, run, conn, principal.actor)
    _commit(db)
    return _run_out(run)
