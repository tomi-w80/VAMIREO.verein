"""Bankzugänge und Abrufläufe (0.4.4, V-F-02, V-F-04, V-F-08, ADR 0001, docs/KONZEPT_PHASE_0.4.md §8).

Zustände eines Abrufs: offen mit Freigabe (``tan_required``) → abgeschlossen (``completed``) oder fehlgeschlagen,
abgebrochen bzw. abgelaufen. Ein Umsatzabruf endet mit einem Kontoauszug-Import im Probelauf; übernommen wird erst
nach Prüfung wie bei einer hochgeladenen Datei (Dubletten, Saldenvergleich, K-9 bis K-14).

Sicherheitsregeln (V-F-04): PIN und TAN gehen nur als Argument an den Adapter und werden weder gespeichert noch
protokolliert oder in Audit-Einträge geschrieben. Keine automatische Wiederholung; je Bankzugang höchstens ein offener
Vorgang; die Freigabe läuft nach ``TAN_TIMEOUT`` ab; nach ``MAX_PIN_FAILURES`` falschen PINs ist der Zugang gesperrt.

FinTS (0.9.1, ADR 0001, FT-1 bis FT-8): nur lesend, nur mit einer Bank aus sys → Bankanbindung. Der Zustand des
Bankdialogs (Systemkennung, Bank- und Benutzerparameter) liegt verschlüsselt am Bankzugang; Rückmeldungen der Bank
werden als Code und Text am Abruf gespeichert, nie Nachrichteninhalte. Der Saldo laut Bank kommt ans Vereinskonto.
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import banking as bk
from app.domain.fints_adapter import FintsAdapter
from app.models import BankConnection, BankConnectionAccount, BankSyncRun, FinanceAccount, FintsBank
from app.services import audit, fints_config, statement_import
from app.services.audit import Actor
from app.version import __version__

TAN_TIMEOUT = timedelta(minutes=5)
MAX_PIN_FAILURES = 3
MAX_APPROVAL_CHECKS = 60
_LOGIN_CONTEXT = "bank_connection_login"
_STATE_CONTEXT = "bank_sync_run_state"
_CLIENT_CONTEXT = "bank_connection_client_state"
FINTS_LABEL = "Onlinebanking (FinTS)"
#: Ersetzbar in Tests (nachgebildete Bank); im Betrieb baut der Adapter den Client der Bibliothek.
fints_client_factory = None


@dataclass(frozen=True)
class AdapterInfo:
    code: str
    label: str
    simulation: bool


def adapter_infos(db: Session) -> list[AdapterInfo]:
    """Verfügbare Adapter: Simulation nur mit ``VEREIN_BANKING_SIMULATION``, FinTS nur mit Schalter, Produkt-ID und
    nutzbarer Bank (FT-1, FT-2)."""
    found: list[AdapterInfo] = []
    if get_settings().banking_simulation:
        sim = bk.SimulationAdapter()
        found.append(AdapterInfo(sim.code, sim.label, True))
    if fints_config.usable_banks(db):
        found.append(AdapterInfo("fints", FINTS_LABEL, False))
    return found


def _unavailable() -> AppError:
    return bad_request("Dieser Bankzugang ist auf dieser Installation nicht verfügbar.", code="adapter_unavailable")


def available(db: Session, conn: BankConnection) -> bool:
    if conn.adapter == "simulation":
        return get_settings().banking_simulation
    bank = db.get(FintsBank, conn.fints_bank_id) if conn.fints_bank_id else None
    return bank is not None and bank in fints_config.usable_banks(db)


def _client_state(conn: BankConnection) -> bytes | None:
    if conn.client_state is None:
        return None
    return base64.b64decode(decrypt_secret(conn.client_state, f"{_CLIENT_CONTEXT}:{conn.id}"))


def _store_client_state(conn: BankConnection, state: bytes | None) -> None:
    if state is not None:
        conn.client_state = encrypt_secret(base64.b64encode(state).decode("ascii"), f"{_CLIENT_CONTEXT}:{conn.id}")


def _adapter(db: Session, conn: BankConnection) -> bk.BankingAdapter:
    if not available(db, conn):
        raise _unavailable()
    if conn.adapter == "simulation":
        return bk.SimulationAdapter()
    bank = db.get(FintsBank, conn.fints_bank_id)
    assert bank is not None
    return FintsAdapter(
        label=bank.name,
        bank_code=bank.bank_code,
        url=bank.url,
        product_id=fints_config.product_id(db),
        product_version=__version__,
        allowed_hosts=get_settings().fints_hosts,
        tan_medium=conn.tan_medium,
        client_state=_client_state(conn),
        client_factory=fints_client_factory,
    )


class ConnectionIn(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    adapter: str = Field(min_length=1, max_length=20)
    login: str = Field(min_length=1, max_length=100)
    #: nur bei FinTS: Bank aus sys → Bankanbindung
    fints_bank_id: uuid.UUID | None = None

    @field_validator("label", "login")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Pflichtfeld")
        return v


class ConnectionUpdate(BaseModel):
    version: int
    label: str | None = Field(default=None, min_length=1, max_length=100)
    tan_method: str | None = Field(default=None, max_length=40)
    tan_medium: str | None = Field(default=None, max_length=100)


def login_hint(login: str) -> str:
    if len(login) <= 4:
        return "…" + login[-1:]
    return f"{login[:2]}…{login[-2:]}"


def own(db: Session, connection_id: uuid.UUID, user_id: uuid.UUID | None) -> BankConnection:
    """Bankzugänge gehören einer Person; fremde Zugänge sind nicht sichtbar (wie nicht vorhanden)."""
    conn = db.get(BankConnection, connection_id)
    if conn is None or user_id is None or conn.user_id != user_id:
        raise not_found()
    return conn


def own_run(db: Session, run_id: uuid.UUID, user_id: uuid.UUID | None) -> tuple[BankSyncRun, BankConnection]:
    run = db.get(BankSyncRun, run_id)
    if run is None:
        raise not_found()
    return run, own(db, run.connection_id, user_id)


def list_connections(db: Session, user_id: uuid.UUID | None) -> list[BankConnection]:
    if user_id is None:
        return []
    return list(
        db.scalars(select(BankConnection).where(BankConnection.user_id == user_id).order_by(BankConnection.label))
    )


def accounts_of(db: Session, connection_id: uuid.UUID) -> list[BankConnectionAccount]:
    return list(
        db.scalars(
            select(BankConnectionAccount)
            .where(BankConnectionAccount.connection_id == connection_id)
            .order_by(BankConnectionAccount.iban)
        )
    )


def runs_of(db: Session, connection_id: uuid.UUID, limit: int = 20) -> list[BankSyncRun]:
    return list(
        db.scalars(
            select(BankSyncRun)
            .where(BankSyncRun.connection_id == connection_id)
            .order_by(BankSyncRun.created_at.desc())
            .limit(limit)
        )
    )


def create_connection(db: Session, body: ConnectionIn, actor: Actor) -> BankConnection:
    if actor.user_id is None:
        raise bad_request("Nur angemeldete Personen können einen Bankzugang einrichten.")
    if body.adapter not in {a.code for a in adapter_infos(db)}:
        raise _unavailable()
    bank: FintsBank | None = None
    if body.adapter == "fints":
        bank = db.get(FintsBank, body.fints_bank_id) if body.fints_bank_id else None
        if bank is None or bank not in fints_config.usable_banks(db):
            raise bad_request("Bitte eine Bank wählen.", {"fints_bank_id": "Bitte eine Bank wählen"})
    conn = BankConnection(
        id=uuid7(),
        user_id=actor.user_id,
        label=body.label,
        adapter=body.adapter,
        fints_bank_id=bank.id if bank else None,
        bank_code=bank.bank_code if bank else None,
        login_encrypted=encrypt_secret(body.login, _LOGIN_CONTEXT),
        login_hint=login_hint(body.login),
        tan_methods=[],
        tan_media=[],
        status="created",
        failed_pin_count=0,
    )
    db.add(conn)
    db.flush()
    audit.record(
        db,
        "banking.connection_created",
        actor,
        object_type="bank_connection",
        object_id=conn.id,
        details={"adapter": conn.adapter, "label": conn.label, "bank": bank.name if bank else None},
    )
    return conn


def _check_version(conn: BankConnection, version: int) -> None:
    if conn.version != version:
        raise conflict()


def update_connection(db: Session, conn: BankConnection, body: ConnectionUpdate, actor: Actor) -> None:
    _check_version(conn, body.version)
    changes: dict[str, str | None] = {}
    if body.label is not None and body.label.strip() and body.label.strip() != conn.label:
        conn.label = body.label.strip()
        changes["label"] = conn.label
    if body.tan_method is not None and body.tan_method != conn.tan_method:
        if body.tan_method not in {m["code"] for m in conn.tan_methods}:
            raise bad_request(
                "Dieses TAN-Verfahren meldet die Bank nicht.", {"tan_method": "Bitte ein gemeldetes Verfahren wählen"}
            )
        conn.tan_method = body.tan_method
        changes["tan_method"] = conn.tan_method
    if body.tan_medium is not None and body.tan_medium != (conn.tan_medium or ""):
        if body.tan_medium and body.tan_medium not in conn.tan_media:
            raise bad_request(
                "Dieses TAN-Medium meldet die Bank nicht.", {"tan_medium": "Bitte ein gemeldetes Medium wählen"}
            )
        conn.tan_medium = body.tan_medium or None
        changes["tan_medium"] = conn.tan_medium
    if changes:
        conn.version += 1
        audit.record(
            db, "banking.connection_updated", actor, object_type="bank_connection", object_id=conn.id, details=changes
        )


def _open_run(db: Session, conn: BankConnection) -> BankSyncRun | None:
    return db.scalar(
        select(BankSyncRun).where(BankSyncRun.connection_id == conn.id, BankSyncRun.state == "tan_required")
    )


def expire_runs(db: Session, conn: BankConnection) -> None:
    run = _open_run(db, conn)
    if run is not None and run.expires_at is not None and run.expires_at <= utcnow():
        _finish(run, "expired", "Die Freigabe wurde nicht rechtzeitig erteilt; der Vorgang ist abgelaufen.")


def delete_connection(db: Session, conn: BankConnection, version: int, actor: Actor) -> None:
    _check_version(conn, version)
    expire_runs(db, conn)
    if _open_run(db, conn) is not None:
        raise bad_request("Es läuft noch ein Vorgang. Bitte zuerst abbrechen.")
    audit.record(
        db,
        "banking.connection_deleted",
        actor,
        object_type="bank_connection",
        object_id=conn.id,
        details={"label": conn.label, "adapter": conn.adapter},
    )
    db.delete(conn)


def unlock(db: Session, conn: BankConnection, reason: str, actor: Actor) -> None:
    if conn.status != "locked":
        raise bad_request("Der Bankzugang ist nicht gesperrt.")
    conn.status = "created" if conn.last_synced_at is None else "synchronized"
    conn.failed_pin_count = 0
    conn.version += 1
    audit.record(
        db,
        "banking.connection_unlocked",
        actor,
        object_type="bank_connection",
        object_id=conn.id,
        details={"reason": reason},
    )


def set_account_link(
    db: Session, conn: BankConnection, account_id: uuid.UUID, finance_account_id: uuid.UUID | None, actor: Actor
) -> BankConnectionAccount:
    acc = db.get(BankConnectionAccount, account_id)
    if acc is None or acc.connection_id != conn.id:
        raise not_found()
    if finance_account_id is not None:
        fa = db.get(FinanceAccount, finance_account_id)
        if fa is None or fa.kind != "bank" or not fa.active:
            raise bad_request("Bitte ein aktives Bankkonto des Vereins wählen.")
        if fa.iban != acc.iban:
            raise bad_request(
                "Die IBAN des Vereinskontos stimmt nicht mit dem Konto bei der Bank überein.",
                {"finance_account_id": "IBAN stimmt nicht überein"},
            )
    acc.finance_account_id = finance_account_id
    audit.record(
        db,
        "banking.account_linked",
        actor,
        object_type="bank_connection",
        object_id=conn.id,
        details={
            "iban_end": acc.iban[-4:],
            "finance_account_id": str(finance_account_id) if finance_account_id else None,
        },
    )
    return acc


# --- Abläufe ---------------------------------------------------------------------------------------------------


def _ready(db: Session, conn: BankConnection) -> bk.BankingAdapter:
    adapter = _adapter(db, conn)
    if conn.status == "locked":
        raise bad_request(
            "Der Bankzugang ist nach mehreren falschen PINs gesperrt. Heben Sie die Sperre bei der Bank auf und setzen "
            "Sie sie danach hier zurück."
        )
    expire_runs(db, conn)
    if _open_run(db, conn) is not None:
        raise bad_request("Für diesen Bankzugang läuft bereits ein Vorgang. Bitte erst abschließen oder abbrechen.")
    return adapter


def _new_run(conn: BankConnection, adapter: bk.BankingAdapter, kind: str, actor: Actor) -> BankSyncRun:
    return BankSyncRun(
        id=uuid7(),
        connection_id=conn.id,
        kind=kind,
        state="failed",  # wird unten gesetzt
        simulation=adapter.simulation,
        decoupled=False,
        checks=0,
        created_by=actor.user_id,
    )


def _finish(run: BankSyncRun, state: str, error: str | None = None) -> None:
    run.state = state
    run.error = error[:500] if error else None
    run.resume_state = None
    run.tan_image = None
    run.tan_image_type = None
    run.finished_at = utcnow()
    run.version = (run.version or 0) + 1


def _login(conn: BankConnection) -> str:
    return decrypt_secret(conn.login_encrypted, _LOGIN_CONTEXT)


def _messages(run: BankSyncRun, messages: list[bk.BankMessage]) -> None:
    """Rückmeldungen der Bank am Abruf sammeln (FT-7): Code und Text, höchstens 30."""
    if messages:
        known = list(run.bank_messages or [])
        for code, text in messages:
            entry = {"code": code, "text": text}
            if entry not in known:
                known.append(entry)
        run.bank_messages = known[-30:]


def _on_error(db: Session, conn: BankConnection, run: BankSyncRun, err: bk.BankError) -> None:
    _messages(run, err.messages)
    message = err.message
    if err.kind == "pin":
        conn.failed_pin_count += 1
        left = MAX_PIN_FAILURES - conn.failed_pin_count
        if left <= 0:
            conn.status = "locked"
            message += " Der Bankzugang ist jetzt gesperrt."
        else:
            message += f" Noch {left} Versuch{'e' if left > 1 else ''} bis zur Sperre."
        conn.version += 1
    _finish(run, "failed", message)


def _apply_result(
    db: Session, conn: BankConnection, run: BankSyncRun, result: bk.SyncResult | bk.StatementResult, actor: Actor
) -> None:
    conn.failed_pin_count = 0
    _store_client_state(conn, result.client_state)
    _messages(run, result.messages)
    if isinstance(result, bk.SyncResult):
        _apply_sync(db, conn, result)
        _finish(run, "completed")
        return
    acc = db.get(FinanceAccount, run.finance_account_id) if run.finance_account_id else None
    if acc is None:
        _finish(run, "failed", "Das Vereinskonto ist nicht mehr vorhanden.")
        return
    if result.balance is not None:  # FT-4: Saldo laut Bank am Vereinskonto, auch wenn der Auszug scheitert
        acc.bank_balance = result.balance
        acc.bank_balance_date = result.balance_date or run.date_to
        acc.bank_balance_fetched_at = utcnow()
    try:
        with db.begin_nested():  # misslingt die Prüfung des Auszugs, bleibt kein halber Import zurück
            imp = statement_import.create_import(db, acc, result.data, result.file_name, actor)
    except AppError as exc:
        _finish(run, "failed", f"Der Kontoauszug der Bank ließ sich nicht verarbeiten: {exc.message}")
        return
    run.statement_import_id = imp.id
    _finish(run, "completed")


def _apply_sync(db: Session, conn: BankConnection, result: bk.SyncResult) -> None:
    existing = {a.iban: a for a in accounts_of(db, conn.id)}
    banks = {
        fa.iban: fa
        for fa in db.scalars(select(FinanceAccount).where(FinanceAccount.kind == "bank", FinanceAccount.active))
        if fa.iban
    }
    for info in result.accounts:
        acc = existing.get(info.iban)
        if acc is None:
            acc = BankConnectionAccount(id=uuid7(), connection_id=conn.id, iban=info.iban)
            db.add(acc)
        acc.name = info.name[:140]
        acc.currency = info.currency
        if acc.finance_account_id is None and info.iban in banks:
            acc.finance_account_id = banks[info.iban].id
    conn.tan_methods = [{"code": m.code, "name": m.name, "decoupled": m.decoupled} for m in result.tan_methods]
    if conn.tan_method not in {m.code for m in result.tan_methods}:
        conn.tan_method = result.tan_methods[0].code if result.tan_methods else None
    # FT-5: TAN-Medien beim Synchronisieren; gibt es nur eines, wird es genommen
    conn.tan_media = list(dict.fromkeys(result.tan_media))
    if conn.tan_medium not in conn.tan_media:
        conn.tan_medium = conn.tan_media[0] if len(conn.tan_media) == 1 else None
    conn.status = "synchronized"
    conn.last_synced_at = utcnow()
    conn.version += 1


def _set_challenge(conn: BankConnection, run: BankSyncRun, ch: bk.TanChallenge) -> None:
    run.state = "tan_required"
    run.tan_challenge = ch.text[:500]
    run.decoupled = ch.decoupled
    run.tan_image = ch.image if ch.image and len(ch.image) <= 512_000 else None
    run.tan_image_type = ch.image_type if run.tan_image else None
    run.resume_state = encrypt_secret(json.dumps(ch.state), f"{_STATE_CONTEXT}:{run.id}")
    run.expires_at = utcnow() + TAN_TIMEOUT
    _store_client_state(conn, ch.client_state)
    _messages(run, ch.messages)


def _audit_run(db: Session, run: BankSyncRun, action: str, actor: Actor) -> None:
    details: dict[str, object] = {"kind": run.kind, "state": run.state, "simulation": run.simulation}
    if run.kind == "statement":
        details.update(
            {
                "finance_account_id": str(run.finance_account_id),
                "date_from": run.date_from.isoformat() if run.date_from else None,
                "date_to": run.date_to.isoformat() if run.date_to else None,
                "statement_import_id": str(run.statement_import_id) if run.statement_import_id else None,
            }
        )
    if run.error:
        details["error"] = run.error
    audit.record(db, action, actor, object_type="bank_sync_run", object_id=run.id, details=details)


def start_sync(db: Session, conn: BankConnection, pin: str, actor: Actor) -> BankSyncRun:
    adapter = _ready(db, conn)
    run = _new_run(conn, adapter, "sync", actor)
    db.add(run)
    try:
        result = adapter.sync(_login(conn), pin, conn.tan_method)
    except bk.BankError as err:
        _on_error(db, conn, run, err)
    else:
        if isinstance(result, bk.TanChallenge):
            _set_challenge(conn, run, result)
        else:
            _apply_result(db, conn, run, result, actor)
    db.flush()
    _audit_run(db, run, "banking.run_started", actor)
    return run


def start_statement(
    db: Session,
    conn: BankConnection,
    finance_account_id: uuid.UUID,
    date_from: date,
    date_to: date,
    pin: str,
    actor: Actor,
) -> BankSyncRun:
    if conn.status == "created":
        raise bad_request("Bitte den Bankzugang zuerst synchronisieren.")
    linked = next((a for a in accounts_of(db, conn.id) if a.finance_account_id == finance_account_id), None)
    if linked is None:
        raise bad_request(
            "Dieses Vereinskonto ist mit keinem Konto des Bankzugangs verknüpft.",
            {"finance_account_id": "Konto nicht verknüpft"},
        )
    today = berlin_today()
    errors: dict[str, str] = {}
    adapter = _adapter(db, conn)
    if date_to > today:
        errors["date_to"] = "Liegt in der Zukunft"
    if date_from > date_to:
        errors["date_from"] = "Liegt nach dem Ende des Zeitraums"
    if date_from < today - timedelta(days=adapter.max_history_days):
        errors["date_from"] = f"Höchstens {adapter.max_history_days} Tage zurück"
    if errors:
        raise bad_request("Bitte den Zeitraum prüfen.", errors)
    adapter = _ready(db, conn)
    run = _new_run(conn, adapter, "statement", actor)
    run.finance_account_id = finance_account_id
    run.iban = linked.iban
    run.date_from, run.date_to = date_from, date_to
    db.add(run)
    try:
        result = adapter.fetch_statement(_login(conn), pin, conn.tan_method, linked.iban, date_from, date_to, today)
    except bk.BankError as err:
        _on_error(db, conn, run, err)
    else:
        if isinstance(result, bk.TanChallenge):
            _set_challenge(conn, run, result)
        else:
            db.flush()
            _apply_result(db, conn, run, result, actor)
    db.flush()
    _audit_run(db, run, "banking.run_started", actor)
    return run


def submit(db: Session, run: BankSyncRun, conn: BankConnection, pin: str, tan: str | None, actor: Actor) -> BankSyncRun:
    """Freigabe: TAN eingeben bzw. entkoppelte Freigabe prüfen. Die TAN wird nur an den Adapter weitergereicht."""
    expire_runs(db, conn)
    if run.state != "tan_required" or run.resume_state is None:
        raise bad_request("Der Vorgang ist nicht mehr offen.")
    adapter = _adapter(db, conn)
    if run.decoupled:
        tan = None
    elif not tan:
        raise bad_request("Bitte die TAN eingeben.", {"tan": "Pflichtfeld"})
    state = json.loads(decrypt_secret(run.resume_state, f"{_STATE_CONTEXT}:{run.id}"))
    try:
        result = adapter.resume(state, _login(conn), pin, tan)
    except bk.ApprovalPending as pending:
        run.checks += 1
        _messages(run, pending.messages)
        if pending.state is not None:  # FinTS: der Dialog ist eine Nachricht weiter
            run.resume_state = encrypt_secret(json.dumps(pending.state), f"{_STATE_CONTEXT}:{run.id}")
        _store_client_state(conn, pending.client_state)
        if run.checks >= MAX_APPROVAL_CHECKS:
            _finish(run, "expired", "Die Freigabe wurde zu oft geprüft, ohne dass sie erteilt wurde.")
        else:
            run.error = pending.message
            run.version += 1
    except bk.BankError as err:
        _on_error(db, conn, run, err)
    else:
        run.error = None
        if isinstance(result, bk.TanChallenge):  # die Bank verlangt eine weitere Freigabe
            run.checks = 0
            _set_challenge(conn, run, result)
            run.version += 1
        else:
            _apply_result(db, conn, run, result, actor)
    db.flush()
    if run.state != "tan_required":
        _audit_run(db, run, "banking.run_finished", actor)
    return run


def cancel(db: Session, run: BankSyncRun, conn: BankConnection, actor: Actor) -> None:
    expire_runs(db, conn)
    if run.state != "tan_required":
        raise bad_request("Der Vorgang ist nicht mehr offen.")
    _finish(run, "cancelled", "Von Ihnen abgebrochen.")
    _audit_run(db, run, "banking.run_finished", actor)
