"""Dateiimport von Kontoauszügen (Phase 0.4.1, V-F-05, docs/KONZEPT_PHASE_0.4.md §5).

Ablauf: hochladen → Probelauf (Vorschau je Umsatz, nichts gebucht) → bei CSV Spalten zuordnen → vermutliche
Dubletten einzeln freigeben → übernehmen oder verwerfen. Übernommene Umsätze sind unveränderliche Buchungen
(``source = 'import'``); das Original bleibt mit Prüfsumme erhalten.

Dubletten (V-F-05): starke Bankreferenz je Konto (eindeutiger Index) → „Dublette“ (nie übernommen); sonst gleicher
Fingerabdruck (Buchungstag, Betrag, Gegen-IBAN, Verwendungszweck) bzw. gleicher Tag und Betrag →
„vermutliche Dublette“ (nur auf Entscheidung übernommen). Gleichlautende Umsätze werden gezählt, nicht gelöscht:
Kommt ein Fingerabdruck im Konto einmal und in der Datei zweimal vor, ist nur das erste Vorkommen verdächtig.
Vormerkungen werden nicht als Zahlung übernommen.
"""

import hashlib
import uuid
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.authz.principal import Actor
from app.core.errors import bad_request, conflict
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import bank_statements as bs
from app.domain import sepa
from app.models import AccountTransaction, FinanceAccount, StatementImport, StatementImportRow
from app.services import audit, periods, receipts

ACTION_LABELS = {
    "new": "neu",
    "duplicate": "Dublette",
    "possible_duplicate": "vermutliche Dublette",
    "pending": "Vormerkung",
    "outside": "außerhalb des Kontozeitraums",
    "error": "fehlerhaft",
}
ZERO = Decimal("0.00")


class StaleAnalysis(Exception):
    """Seit dem Probelauf haben sich die Umsätze des Kontos geändert; die Vorschau wurde neu berechnet."""


def _fmt_date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


# ---------------------------------------------------------------------------------------------------------------------
# CSV-Zuordnung


class CsvMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delimiter: str | None = Field(default=None, max_length=1)
    header_row: int | None = Field(default=None, ge=1, le=1000)
    columns: dict[str, str] = Field(default_factory=dict)
    date_format: str = "auto"
    decimal: str = ","
    pending_values: list[str] = Field(default_factory=lambda: list(bs.DEFAULT_PENDING), max_length=20)
    debit_values: list[str] = Field(default_factory=lambda: ["S", "Soll"], max_length=20)

    @field_validator("columns")
    @classmethod
    def _known(cls, value: dict[str, str]) -> dict[str, str]:
        unknown = [k for k in value if k not in bs.CSV_FIELDS]
        if unknown:
            raise ValueError("Unbekannte Felder: " + ", ".join(unknown))
        return {k: v for k, v in value.items() if v}

    @field_validator("date_format")
    @classmethod
    def _date_format(cls, value: str) -> str:
        if value != "auto" and value not in bs.DATE_FORMATS:
            raise ValueError("Unbekanntes Datumsformat")
        return value

    @field_validator("decimal")
    @classmethod
    def _decimal(cls, value: str) -> str:
        if value not in (",", "."):
            raise ValueError("Dezimalzeichen muss Komma oder Punkt sein")
        return value


def _initial_mapping(data: bytes, acc: FinanceAccount) -> dict[str, Any]:
    """Gespeichertes Profil des Kontos, wenn seine Spalten passen; sonst Vorschlag anhand der Spaltennamen."""
    rows, sep = bs.read_csv_rows(data)
    header_row = bs.guess_header_row(rows)
    headers = [h.strip() for h in rows[header_row - 1]] if rows else []
    profile = acc.csv_profile or {}
    if profile.get("columns") and set(profile["columns"].values()) <= set(headers):
        return {**profile, "header_row": profile.get("header_row") or header_row}
    return {**bs.suggest_mapping(headers), "delimiter": sep, "header_row": header_row}


# ---------------------------------------------------------------------------------------------------------------------
# Probelauf


def _entry_from_values(position: int, values: dict[str, Any]) -> bs.Entry:
    def d(key: str) -> date | None:
        raw = values.get(key)
        return date.fromisoformat(raw) if raw else None

    return bs.Entry(
        position=position,
        booking_date=d("booking_date"),
        value_date=d("value_date"),
        amount=Decimal(values["amount"]) if values.get("amount") is not None else None,
        currency=values.get("currency") or "EUR",
        counterparty_name=values.get("counterparty_name"),
        counterparty_iban=values.get("counterparty_iban"),
        counterparty_bic=values.get("counterparty_bic"),
        purpose=values.get("purpose"),
        booking_text=values.get("booking_text"),
        bank_reference=values.get("bank_reference"),
        end_to_end_id=values.get("end_to_end_id"),
        mandate_reference=values.get("mandate_reference"),
        pending=bool(values.get("pending")),
        reversal=bool(values.get("reversal")),
        errors=list(values.get("errors") or []),
    )


def _tx_keys(tx: AccountTransaction) -> tuple[str | None, str | None]:
    entry = bs.Entry(
        position=0,
        booking_date=tx.booking_date,
        amount=tx.amount,
        counterparty_name=tx.counterparty_name,
        counterparty_iban=tx.counterparty_iban,
        purpose=tx.purpose,
    )
    return tx.fingerprint or bs.fingerprint(entry), bs.loose_key(entry)


def classify(db: Session, acc: FinanceAccount, entries: list[bs.Entry]) -> list[tuple[str, list[str]]]:
    """Ergebnis je Umsatz: (Aktion, Hinweise). Reihenfolge wie in der Datei."""
    today = berlin_today()
    dated = [e.booking_date for e in entries if e.booking_date]
    existing_refs: dict[str, date] = {}
    fp_count: Counter[str] = Counter()
    loose_count: Counter[str] = Counter()
    if dated:
        txs = db.scalars(
            select(AccountTransaction).where(
                AccountTransaction.account_id == acc.id,
                AccountTransaction.reverses_id.is_(None),
                AccountTransaction.booking_date.between(min(dated), max(dated)),
            )
        ).all()
        for tx in txs:
            fp, loose = _tx_keys(tx)
            if fp:
                fp_count[fp] += 1
            if loose:
                loose_count[loose] += 1
        refs = [e.bank_reference for e in entries if e.bank_reference]
        if refs:
            for ref, day in db.execute(
                select(AccountTransaction.bank_reference, AccountTransaction.booking_date).where(
                    AccountTransaction.account_id == acc.id, AccountTransaction.bank_reference.in_(refs)
                )
            ):
                if ref:
                    existing_refs[ref] = day
    seen_refs: set[str] = set()
    fp_seen: Counter[str] = Counter()
    loose_seen: Counter[str] = Counter()
    out: list[tuple[str, list[str]]] = []
    for e in entries:
        if e.errors:
            out.append(("error", list(e.errors)))
            continue
        if e.pending:
            out.append(("pending", ["Vormerkung: wird nicht übernommen, erst der gebuchte Umsatz."]))
            continue
        assert e.booking_date is not None and e.amount is not None
        if e.booking_date < acc.opening_date:
            out.append(("outside", [
                f"Liegt vor dem Anfangsdatum des Kontos ({_fmt_date(acc.opening_date)}) "
                "und ist im Anfangssaldo enthalten."
            ]))  # fmt: skip
            continue
        if e.booking_date > today:
            out.append(("outside", ["Buchungstag liegt in der Zukunft."]))
            continue
        fp, loose = bs.fingerprint(e), bs.loose_key(e)
        if fp:
            fp_seen[fp] += 1
        if loose:
            loose_seen[loose] += 1
        if e.bank_reference:
            if e.bank_reference in seen_refs:
                out.append(("duplicate", [f"Bankreferenz {e.bank_reference} kommt in der Datei mehrfach vor."]))
                continue
            seen_refs.add(e.bank_reference)
            if e.bank_reference in existing_refs:
                day = existing_refs[e.bank_reference]
                out.append(("duplicate", [f"Bereits übernommen (Bankreferenz {e.bank_reference}, {_fmt_date(day)})."]))
                continue
        if fp and fp_seen[fp] <= fp_count[fp]:
            out.append(("possible_duplicate", [
                "Ein Umsatz mit gleichem Tag, Betrag, Gegenkonto und Verwendungszweck ist bereits erfasst."
            ]))  # fmt: skip
            continue
        if loose and loose_seen[loose] <= loose_count[loose]:
            out.append(("possible_duplicate", [
                "Ein Umsatz mit gleichem Tag und Betrag ist bereits erfasst "
                "(Gegenseite oder Verwendungszweck abweichend)."
            ]))  # fmt: skip
            continue
        out.append(("new", []))
    return out


def _account_problems(acc: FinanceAccount, result: bs.ParseResult) -> tuple[list[str], list[str]]:
    """Kontoangaben der Datei gegen das gewählte Konto prüfen: (Fehler, Hinweise)."""
    errors: list[str] = []
    warnings: list[str] = []
    own = sepa.normalize(acc.iban or "")
    found = False
    for stmt in result.statements:
        if stmt.account_iban:
            found = True
            if sepa.normalize(stmt.account_iban) != own:
                errors.append(
                    f"Die Datei gehört zum Konto {sepa.format_iban(stmt.account_iban)}, nicht zu "
                    f"{sepa.format_iban(own)}. Bitte das passende Konto wählen."
                )
        elif stmt.account_ref and "/" in stmt.account_ref:
            found = True
            blz, _, number = stmt.account_ref.partition("/")
            number = "".join(ch for ch in number if ch.isdigit())
            if own.startswith("DE") and (blz.strip() != own[4:12] or number.zfill(10) != own[12:22]):
                errors.append(
                    f"Die Datei gehört zu Bankleitzahl/Konto {stmt.account_ref}, nicht zu {sepa.format_iban(own)}. "
                    "Bitte das passende Konto wählen."
                )
    if not found:
        warnings.append("Die Datei enthält keine Kontoangabe. Bitte prüfen, ob das gewählte Konto stimmt.")
    for i, stmt in enumerate(result.statements, start=1):
        if stmt.balance_ok is False:
            label = stmt.statement_id or str(i)
            warnings.append(
                f"Auszug {label}: Anfangssaldo und Umsätze ergeben nicht den Endsaldo laut Datei. "
                "Möglicherweise fehlen Umsätze oder die Datei ist unvollständig."
            )
    return list(dict.fromkeys(errors)), warnings


def _counts(rows: list[StatementImportRow]) -> dict[str, Any]:
    counts: dict[str, Any] = {a: 0 for a in ACTION_LABELS}
    sum_in = sum_out = ZERO
    to_import = 0
    for r in rows:
        counts[r.action] += 1
        if r.action == "new" or (r.action == "possible_duplicate" and r.include):
            to_import += 1
            amount = Decimal(r.values["amount"])
            if amount > 0:
                sum_in += amount
            else:
                sum_out += amount
    counts.update(to_import=to_import, sum_in=str(sum_in), sum_out=str(sum_out), total=len(rows))
    return counts


def _analyze(db: Session, imp: StatementImport, acc: FinanceAccount) -> None:
    """Datei (neu) lesen, prüfen und die Vorschau ersetzen."""
    assert imp.source_data is not None
    db.execute(delete(StatementImportRow).where(StatementImportRow.import_id == imp.id))
    summary: dict[str, Any] = {"errors": [], "warnings": [], "statements": [], "headers": []}
    try:
        result = bs.parse(imp.source_data, own_iban=acc.iban, csv_mapping=imp.csv_mapping)
    except bs.StatementFormatError as exc:
        if imp.format != "csv":
            raise bad_request(str(exc)) from None
        summary["errors"].append(str(exc))
        imp.summary = {**summary, "counts": _counts([]), "needs_mapping": True}
        return
    if result.format == "csv":
        imp.csv_mapping = {
            **(imp.csv_mapping or {}),
            "delimiter": result.csv_delimiter,
            "header_row": result.csv_header_row,
            "columns": result.csv_columns,
        }
        summary["headers"] = result.headers
    errors, warnings = _account_problems(acc, result)
    summary["errors"] += errors
    summary["warnings"] += result.warnings + warnings
    summary["statements"] = [s.as_values() for s in result.statements]
    summary["needs_mapping"] = result.format == "csv" and not result.entries and bool(result.warnings)
    previous = db.scalar(
        select(StatementImport.applied_at).where(
            StatementImport.account_id == acc.id,
            StatementImport.file_sha256 == imp.file_sha256,
            StatementImport.status == "applied",
            StatementImport.id != imp.id,
        )
    )
    if previous:
        summary["warnings"].append("Diese Datei wurde für dieses Konto bereits übernommen; Dubletten sind markiert.")
    rows: list[StatementImportRow] = []
    for entry, (action, messages) in zip(result.entries, classify(db, acc, result.entries), strict=True):
        values = entry.as_values()
        values["errors"] = entry.errors
        values["fingerprint"] = bs.fingerprint(entry)
        rows.append(
            StatementImportRow(
                id=uuid7(), import_id=imp.id, position=entry.position, values=values, action=action,
                messages=messages, include=False,
            )
        )  # fmt: skip
    db.add_all(rows)
    summary["counts"] = _counts(rows)
    dates = [e.booking_date for e in result.entries if e.booking_date]
    summary["period"] = [min(dates).isoformat(), max(dates).isoformat()] if dates else None
    imp.summary = summary


def _bank_account(acc: FinanceAccount) -> None:
    if acc.kind != "bank":
        raise bad_request("Kontoauszüge lassen sich nur für Bankkonten importieren.")
    if not acc.active:
        raise bad_request("Das Konto ist deaktiviert.")


def create_import(db: Session, acc: FinanceAccount, data: bytes, file_name: str, actor: Actor) -> StatementImport:
    _bank_account(acc)
    if not data:
        raise bad_request("Die Datei ist leer.")
    if len(data) > bs.MAX_FILE_BYTES:
        raise bad_request(f"Die Datei ist größer als {bs.MAX_FILE_BYTES // (1024 * 1024)} MB.")
    kind = bs.detect_format(data)
    try:
        if kind in ("camt", "zip", "mt940"):
            fmt = bs.parse(data, own_iban=acc.iban).format
            mapping = None
        else:
            fmt = "csv"
            mapping = _initial_mapping(data, acc)
    except bs.StatementFormatError as exc:
        raise bad_request(str(exc)) from None
    imp = StatementImport(
        id=uuid7(),
        account_id=acc.id,
        format=fmt,
        file_name=(file_name or "kontoauszug")[:255],
        file_sha256=hashlib.sha256(data).hexdigest(),
        file_size=len(data),
        source_data=data,
        status="analyzed",
        csv_mapping=mapping,
        summary={},
        created_by=actor.user_id,
    )
    db.add(imp)
    db.flush()
    _analyze(db, imp, acc)
    db.flush()
    audit.record(
        db,
        "finance.statement_uploaded",
        actor,
        object_type="statement_import",
        object_id=imp.id,
        details={"account_id": str(acc.id), "format": fmt, "sha256": imp.file_sha256, "size": imp.file_size},
    )
    return imp


def _editable(imp: StatementImport, version: int) -> None:
    if imp.status != "analyzed":
        raise bad_request("Der Import ist bereits abgeschlossen.")
    if imp.version != version:
        raise conflict()


def set_mapping(db: Session, imp: StatementImport, version: int, mapping: CsvMapping, actor: Actor) -> None:
    _editable(imp, version)
    if imp.format != "csv":
        raise bad_request("Eine Spaltenzuordnung gibt es nur für CSV-Dateien.")
    acc = db.get(FinanceAccount, imp.account_id)
    assert acc is not None
    imp.csv_mapping = mapping.model_dump()
    _analyze(db, imp, acc)
    db.flush()
    audit.record(db, "finance.statement_mapping_changed", actor, object_type="statement_import", object_id=imp.id)


def set_include(
    db: Session, imp: StatementImport, row: StatementImportRow, version: int, include: bool, actor: Actor
) -> None:
    _editable(imp, version)
    if row.action != "possible_duplicate":
        raise bad_request("Nur vermutliche Dubletten lassen sich einzeln freigeben.")
    row.include = include
    db.flush()
    rows = db.scalars(select(StatementImportRow).where(StatementImportRow.import_id == imp.id)).all()
    imp.summary = {**imp.summary, "counts": _counts(list(rows))}
    db.flush()


def apply(db: Session, imp: StatementImport, version: int, actor: Actor) -> dict[str, Any]:
    """Neue (und freigegebene vermutliche) Umsätze als unveränderliche Buchungen übernehmen."""
    _editable(imp, version)
    acc = db.scalars(select(FinanceAccount).where(FinanceAccount.id == imp.account_id).with_for_update()).one()
    _bank_account(acc)
    if imp.summary.get("errors"):
        raise bad_request(
            "Der Import enthält Fehler und lässt sich nicht übernehmen: " + " ".join(imp.summary["errors"])
        )
    if imp.summary.get("needs_mapping"):
        raise bad_request("Bitte zuerst die Spalten für Buchungstag und Betrag zuordnen.")
    rows = list(
        db.scalars(
            select(StatementImportRow)
            .where(StatementImportRow.import_id == imp.id)
            .order_by(StatementImportRow.position)
        )
    )
    entries = [_entry_from_values(r.position, r.values) for r in rows]
    fresh = classify(db, acc, entries)
    if any(r.action != action for r, (action, _) in zip(rows, fresh, strict=True)):
        for r, (action, messages) in zip(rows, fresh, strict=True):
            if r.action != action:
                r.action, r.messages, r.include = action, messages, False
        imp.summary = {**imp.summary, "counts": _counts(rows)}
        raise StaleAnalysis
    taken = [
        e.booking_date
        for r, e in zip(rows, entries, strict=True)
        if e.booking_date is not None and (r.action == "new" or (r.action == "possible_duplicate" and r.include))
    ]
    locked = periods.locked_days(db, taken)
    if locked:
        raise bad_request(
            f"{len(locked)} Buchungstage liegen in einem abgeschlossenen Zeitraum (zuerst {locked[0]:%d.%m.%Y}). "
            "Übernahme erst nach dem Wiederöffnen.",
            code="period_locked",
        )
    created = 0
    for r, entry in zip(rows, entries, strict=True):
        if not (r.action == "new" or (r.action == "possible_duplicate" and r.include)):
            continue
        assert entry.booking_date is not None and entry.amount is not None
        tx = AccountTransaction(
            id=uuid7(),
            account_id=acc.id,
            booking_date=entry.booking_date,
            value_date=entry.value_date,
            amount=entry.amount,
            counterparty_name=entry.counterparty_name,
            purpose=entry.purpose,
            source="import",
            import_id=imp.id,
            booking_text=entry.booking_text,
            counterparty_iban=entry.counterparty_iban,
            counterparty_bic=entry.counterparty_bic,
            bank_reference=entry.bank_reference,
            end_to_end_id=entry.end_to_end_id,
            mandate_reference=entry.mandate_reference,
            fingerprint=r.values.get("fingerprint"),
            created_by=actor.user_id,
        )
        db.add(tx)
        r.transaction_id = tx.id
        created += 1
    db.flush()
    imp.status = "applied"
    imp.applied_at = utcnow()
    imp.applied_by = actor.user_id
    imp.summary = {**imp.summary, "counts": _counts(rows), "imported": created}
    if created:
        # bereits abgelegte Kontoauszüge (PDF) des Zeitraums auch mit den neuen Umsätzen verknüpfen (P-10)
        new_days = {e.booking_date for r, e in zip(rows, entries, strict=True) if r.transaction_id and e.booking_date}
        receipts.relink_statements(db, acc.id, new_days, actor)
    if imp.format == "csv" and imp.csv_mapping:
        acc.csv_profile = imp.csv_mapping
    db.flush()
    audit.record(
        db,
        "finance.statement_applied",
        actor,
        object_type="statement_import",
        object_id=imp.id,
        details={"account_id": str(acc.id), "imported": created, "sha256": imp.file_sha256},
    )
    return {"imported": created}


def discard(db: Session, imp: StatementImport, version: int, actor: Actor) -> None:
    """Probelauf verwerfen: Vorschau und Original werden gelöscht, gebucht wurde nichts."""
    _editable(imp, version)
    db.execute(delete(StatementImportRow).where(StatementImportRow.import_id == imp.id))
    imp.status = "discarded"
    imp.source_data = None
    imp.discarded_at = utcnow()
    imp.discarded_by = actor.user_id
    db.flush()
    audit.record(db, "finance.statement_discarded", actor, object_type="statement_import", object_id=imp.id)


def row_counts(db: Session, import_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).where(StatementImportRow.import_id == import_id)) or 0
