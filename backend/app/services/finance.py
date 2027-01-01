"""Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md).

Festlegungen K-1 bis K-8 (Konzept §4):

- Manuelle Buchungen nur auf Kassen (K-1); Buchungen sind unveränderlich, Korrektur durch Storno-Gegenbuchung (K-2).
- Ausgleich ohne Umsatz: Zahlung ohne erfassten Umsatz, Erlass, Ausbuchung – jeweils mit Begründung (K-3, K-4).
- Eine Rechnung mit Zuordnungen oder Ausgleichen wird erst nach deren Rücknahme storniert (K-5, ``billing.cancel``).
- Überzahlungen bleiben am Umsatz; eine Rechnung wird nie über ihren Betrag hinaus ausgeglichen (K-6).

Der Zahlungsstatus wird aus aktiven Zuordnungen und Ausgleichen berechnet. Zuordnen und Ausgleichen sperren die
beteiligten Zeilen (``FOR UPDATE``), damit parallele Vorgänge die Summen nicht überschreiten.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today, utcnow
from app.domain import sepa
from app.models import (
    AccountTransaction,
    AccountTransfer,
    Contact,
    Donation,
    DonationReceipt,
    DonationReceiptItem,
    FinanceAccount,
    Invoice,
    PaymentAllocation,
    ReceiptCounter,
    ReceivableSettlement,
    TransactionOffset,
)
from app.services import accounting, audit, ledger, periods
from app.services.audit import Actor

ZERO = Decimal("0.00")
#: Rechnungen, die eine Forderung sind (Beitragsrechnung, Rechnung über Erlöse); nur festgeschriebene
RECEIVABLE_STATUS = "finalized"
SETTLEMENT_LABELS = {
    "external_payment": "Zahlung ohne erfassten Umsatz",
    "waiver": "Erlass",
    "write_off": "Ausbuchung",
}
#: Altersstruktur nach Tagen seit Fälligkeit (K-7)
AGING_BUCKETS: tuple[tuple[str, str, int | None, int | None], ...] = (
    ("not_due", "nicht fällig", None, 0),
    ("d1_30", "1–30 Tage", 1, 30),
    ("d31_60", "31–60 Tage", 31, 60),
    ("d61_90", "61–90 Tage", 61, 90),
    ("d90_plus", "über 90 Tage", 91, None),
)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _reason(value: str) -> str:
    text = _clean(value)
    if not text:
        raise bad_request("Bitte eine Begründung angeben.", {"reason": "Pflichtfeld"})
    return text


def _money(value: Decimal) -> Decimal:
    if value != value.quantize(Decimal("0.01")):
        raise bad_request(
            "Beträge haben höchstens zwei Nachkommastellen.", {"amount": "Höchstens zwei Nachkommastellen"}
        )
    return value.quantize(Decimal("0.01"))


# ------------------------------------------------------------------------------------------------ Vereinskonten


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["bank", "cash"]
    name: str = Field(min_length=1, max_length=120)
    iban: str | None = Field(default=None, max_length=42)
    bic: str | None = Field(default=None, max_length=11)
    bank_name: str | None = Field(default=None, max_length=120)
    holder: str | None = Field(default=None, max_length=120)
    opening_balance: Decimal = Field(default=ZERO, max_digits=12, decimal_places=2)
    opening_date: date
    active: bool = True
    note: str | None = Field(default=None, max_length=500)
    #: Kürzel für die Belegnummer (P-5); leer = aus der Kontoart vorbelegt (BANK, KASSE, bei Bedarf mit Ziffer)
    short_code: str | None = Field(default=None, max_length=12)


def _short_code(db: Session, acc: FinanceAccount, body: AccountIn, errors: dict[str, str]) -> str:
    """Kürzel prüfen bzw. vorbelegen; nach dem ersten Beleg nicht mehr änderbar (Belegnummern bleiben eindeutig)."""
    wanted = (body.short_code or "").strip().upper()
    taken = set(db.scalars(select(FinanceAccount.short_code).where(FinanceAccount.id != acc.id)))
    if not wanted:
        if acc.id is not None and acc.short_code:
            return acc.short_code
        base, n = ("KASSE" if body.kind == "cash" else "BANK"), 1
        wanted = base
        while wanted in taken:
            n += 1
            wanted = f"{base}{n}"
        return wanted
    if not wanted.isascii() or not wanted.isalnum():
        errors["short_code"] = "Nur Buchstaben A–Z und Ziffern, höchstens 12 Zeichen"
    elif wanted in taken:
        errors["short_code"] = "Kürzel wird schon für ein anderes Konto verwendet"
    elif acc.id is not None and acc.short_code and wanted != acc.short_code:
        used = db.scalar(select(func.count()).select_from(ReceiptCounter).where(ReceiptCounter.account_id == acc.id))
        if used:
            errors["short_code"] = "Nach dem ersten Beleg nicht mehr änderbar"
    return wanted


def _apply_account(db: Session, acc: FinanceAccount, body: AccountIn) -> None:
    errors: dict[str, str] = {}
    name = _clean(body.name)
    if not name:
        errors["name"] = "Pflichtfeld"
    iban = sepa.normalize(body.iban) if body.iban and body.iban.strip() else None
    if body.kind == "bank":
        if not iban:
            errors["iban"] = "Pflichtfeld bei Bankkonten"
        elif not sepa.is_valid_iban(iban):
            errors["iban"] = "Keine gültige IBAN (Prüfziffer)"
    elif iban or _clean(body.bic) or _clean(body.bank_name):
        errors["iban"] = "Eine Kasse hat keine Bankverbindung"
    bic = _clean(body.bic)
    if bic:
        bic = bic.replace(" ", "").upper()
        if len(bic) not in (8, 11) or not bic.isalnum():
            errors["bic"] = "Keine gültige BIC (8 oder 11 Zeichen)"
    short_code = _short_code(db, acc, body, errors)
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    if acc.id is not None and acc.kind != body.kind and has_transactions(db, acc.id):
        raise bad_request(
            "Die Art eines Kontos mit Buchungen lässt sich nicht ändern.", {"kind": "Konto hat Buchungen"}
        )
    if acc.id is not None and has_transactions(db, acc.id):
        first = db.scalar(
            select(func.min(AccountTransaction.booking_date)).where(AccountTransaction.account_id == acc.id)
        )
        if first is not None and body.opening_date > first:
            raise bad_request(
                "Das Anfangsdatum darf nicht nach der ersten Buchung liegen.",
                {"opening_date": f"Spätestens {first:%d.%m.%Y}"},
            )
    acc.kind, acc.name, acc.iban, acc.bic = body.kind, name or "", iban, bic
    acc.bank_name = _clean(body.bank_name) if body.kind == "bank" else None
    acc.holder = _clean(body.holder) if body.kind == "bank" else None
    acc.opening_balance = _money(body.opening_balance)
    acc.opening_date, acc.active, acc.note = body.opening_date, body.active, _clean(body.note)
    acc.short_code = short_code


def has_transactions(db: Session, account_id: uuid.UUID) -> bool:
    return (db.scalar(select(func.count()).where(AccountTransaction.account_id == account_id)) or 0) > 0


def create_account(db: Session, body: AccountIn, actor: Actor) -> FinanceAccount:
    acc = FinanceAccount(currency="EUR", created_by=actor.user_id, updated_by=actor.user_id)
    _apply_account(db, acc, body)  # neu: id erst beim Speichern, also noch ohne Buchungen
    db.add(acc)
    db.flush()
    audit.record(
        db,
        "finance.account_created",
        actor,
        object_type="finance_account",
        object_id=acc.id,
        details={"kind": acc.kind, "name": acc.name},
    )
    return acc


def update_account(db: Session, acc: FinanceAccount, version: int, body: AccountIn, actor: Actor) -> FinanceAccount:
    if acc.version != version:
        raise conflict()
    _apply_account(db, acc, body)
    acc.updated_by = actor.user_id
    db.flush()
    audit.record(
        db,
        "finance.account_updated",
        actor,
        object_type="finance_account",
        object_id=acc.id,
        details={"kind": acc.kind, "name": acc.name, "active": acc.active},
    )
    return acc


def balances(db: Session, account_ids: list[uuid.UUID] | None = None) -> dict[uuid.UUID, tuple[Decimal, date | None]]:
    """Kontostand (Anfangssaldo + Buchungen) und letzter Buchungstag je Konto."""
    q = (
        select(
            FinanceAccount.id,
            FinanceAccount.opening_balance + func.coalesce(func.sum(AccountTransaction.amount), 0),
            func.max(AccountTransaction.booking_date),
        )
        .outerjoin(AccountTransaction, AccountTransaction.account_id == FinanceAccount.id)
        .group_by(FinanceAccount.id)
    )
    if account_ids is not None:
        q = q.where(FinanceAccount.id.in_(account_ids))
    return {row[0]: (Decimal(row[1]).quantize(Decimal("0.01")), row[2]) for row in db.execute(q)}


def balance_on(db: Session, acc: FinanceAccount, day: date) -> Decimal:
    """Kontostand in VAMIREO.verein am Ende eines Tages (für den Vergleich mit dem Saldo laut Bank, FT-4)."""
    total = db.scalar(
        select(func.coalesce(func.sum(AccountTransaction.amount), 0)).where(
            AccountTransaction.account_id == acc.id, AccountTransaction.booking_date <= day
        )
    )
    return (acc.opening_balance + Decimal(total or 0)).quantize(Decimal("0.01"))


def bank_balance_difference(db: Session, acc: FinanceAccount) -> Decimal | None:
    """Stand in VAMIREO.verein minus Saldo laut Bank am Tag des Bank-Saldos; ``None`` ohne Bank-Saldo."""
    if acc.bank_balance is None or acc.bank_balance_date is None:
        return None
    return balance_on(db, acc, acc.bank_balance_date) - acc.bank_balance


# ------------------------------------------------------------------------------------------------- Kassenbuch


class CashEntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    booking_date: date
    #: + Einnahme, − Ausgabe
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    counterparty_name: str | None = Field(default=None, max_length=140)
    purpose: str = Field(min_length=1, max_length=500)

    @field_validator("amount")
    @classmethod
    def _not_zero(cls, v: Decimal) -> Decimal:
        if v == 0:
            raise ValueError("Der Betrag darf nicht 0 sein")
        return v


def _lock_account(db: Session, account_id: uuid.UUID) -> FinanceAccount:
    acc = db.scalar(select(FinanceAccount).where(FinanceAccount.id == account_id).with_for_update())
    if acc is None:
        raise bad_request("Das Konto gibt es nicht.")
    return acc


def create_cash_entry(db: Session, account_id: uuid.UUID, body: CashEntryIn, actor: Actor) -> AccountTransaction:
    acc = _lock_account(db, account_id)
    if acc.kind != "cash":
        raise bad_request(
            "Buchungen von Hand gibt es nur im Kassenbuch. Bankumsätze kommen aus dem Kontoauszug (Import ab 0.4.1)."
        )
    if not acc.active:
        raise bad_request("Die Kasse ist deaktiviert.")
    errors: dict[str, str] = {}
    if body.booking_date < acc.opening_date:
        errors["booking_date"] = f"Frühestens am Anfangsdatum {acc.opening_date:%d.%m.%Y}"
    if body.booking_date > berlin_today():
        errors["booking_date"] = "Nicht in der Zukunft"
    elif periods.lock_on(db, body.booking_date) is not None:
        errors["booking_date"] = "Der Zeitraum ist abgeschlossen"
    purpose = _clean(body.purpose)
    if not purpose:
        errors["purpose"] = "Pflichtfeld"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    tx = AccountTransaction(
        account_id=acc.id,
        booking_date=body.booking_date,
        value_date=body.booking_date,
        amount=_money(body.amount),
        counterparty_name=_clean(body.counterparty_name),
        purpose=purpose,
        source="manual",
        created_by=actor.user_id,
    )
    db.add(tx)
    db.flush()
    audit.record(
        db,
        "finance.cash_entry_created",
        actor,
        object_type="account_transaction",
        object_id=tx.id,
        details={"account_id": str(acc.id), "amount": str(tx.amount), "booking_date": tx.booking_date.isoformat()},
    )
    return tx


def _lock_transaction(db: Session, tx_id: uuid.UUID) -> AccountTransaction:
    tx = db.scalar(select(AccountTransaction).where(AccountTransaction.id == tx_id).with_for_update())
    if tx is None:
        raise bad_request("Die Buchung gibt es nicht.")
    return tx


def reversal_of(db: Session, tx_id: uuid.UUID) -> AccountTransaction | None:
    return db.scalar(select(AccountTransaction).where(AccountTransaction.reverses_id == tx_id))


def reverse_cash_entry(db: Session, tx_id: uuid.UUID, reason: str, actor: Actor) -> AccountTransaction:
    """Storno einer Kassenbuchung oder eines importierten Umsatzes als Gegenbuchung mit heutigem Datum (K-2, K-10)."""
    tx = _lock_transaction(db, tx_id)
    text = _reason(reason)
    acc = db.get(FinanceAccount, tx.account_id)
    assert acc is not None
    if not ((tx.source == "manual" and acc.kind == "cash") or tx.source == "import"):
        raise bad_request("Nur Kassenbuchungen und importierte Umsätze lassen sich stornieren.")
    if tx.reverses_id is not None:
        raise bad_request("Eine Storno-Buchung lässt sich nicht stornieren.")
    if reversal_of(db, tx.id) is not None:
        raise bad_request("Die Buchung ist bereits storniert.")
    if transfer_of(db, tx.id) is not None:
        raise bad_request("Die Buchung ist als Umbuchung verknüpft. Bitte zuerst die Umbuchung lösen.")
    if allocated_sum(db, tx.id) > 0:
        raise bad_request("Die Buchung ist einer Rechnung zugeordnet. Bitte zuerst die Zuordnung lösen.")
    if accounting.has_splits(db, tx.id):
        raise bad_request("Die Buchung ist in Teilpositionen zugeordnet. Bitte zuerst die Teilpositionen entfernen.")
    if db.scalar(select(TransactionOffset.id).where(TransactionOffset.debit_transaction_id == tx.id)) is not None:
        raise bad_request("Die Buchung ist als Rücklastschrift verrechnet und lässt sich nicht stornieren.")
    today = berlin_today()
    periods.ensure_open(db, max(today, tx.booking_date))
    rev = AccountTransaction(
        account_id=tx.account_id,
        booking_date=max(today, tx.booking_date),
        value_date=max(today, tx.booking_date),
        amount=-tx.amount,
        counterparty_name=tx.counterparty_name,
        counterparty_iban=tx.counterparty_iban,
        purpose=f"Storno: {tx.purpose or ''}".strip()[:500],
        source="manual",
        reverses_id=tx.id,
        reversal_reason=text,
        created_by=actor.user_id,
    )
    db.add(rev)
    db.flush()
    audit.record(
        db,
        "finance.cash_entry_reversed" if tx.source == "manual" else "finance.imported_transaction_reversed",
        actor,
        object_type="account_transaction",
        object_id=tx.id,
        details={"reversal_id": str(rev.id), "amount": str(tx.amount)},
    )
    return rev


def transfer_of(db: Session, tx_id: uuid.UUID) -> AccountTransfer | None:
    """Aktive Umbuchung, an der ein Umsatz beteiligt ist (0.4.3)."""
    return db.scalar(
        select(AccountTransfer).where(
            AccountTransfer.released_at.is_(None),
            or_(AccountTransfer.out_transaction_id == tx_id, AccountTransfer.in_transaction_id == tx_id),
        )
    )


def transfers_of(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, AccountTransfer]:
    """Aktive Umbuchungen je beteiligtem Umsatz (Ausgang und Eingang)."""
    if not tx_ids:
        return {}
    out: dict[uuid.UUID, AccountTransfer] = {}
    for t in db.scalars(
        select(AccountTransfer).where(
            AccountTransfer.released_at.is_(None),
            or_(AccountTransfer.out_transaction_id.in_(tx_ids), AccountTransfer.in_transaction_id.in_(tx_ids)),
        )
    ):
        out[t.out_transaction_id] = t
        out[t.in_transaction_id] = t
    return out


def _transfer_in_sums(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Eingänge einer Umbuchung gelten als vollständig verbraucht: keiner Rechnung zuzuordnen (0.4.3)."""
    if not tx_ids:
        return {}
    rows = db.execute(
        select(AccountTransaction.id, AccountTransaction.amount)
        .join(AccountTransfer, AccountTransfer.in_transaction_id == AccountTransaction.id)
        .where(AccountTransfer.released_at.is_(None), AccountTransaction.id.in_(tx_ids))
    )
    return {r[0]: Decimal(r[1]) for r in rows}


def _offset_sums(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Mit Rücklastschriften verrechnete Beträge je Gutschrift (0.4.2): gelten als verbraucht."""
    if not tx_ids:
        return {}
    rows = db.execute(
        select(TransactionOffset.credit_transaction_id, func.sum(TransactionOffset.amount))
        .where(TransactionOffset.credit_transaction_id.in_(tx_ids))
        .group_by(TransactionOffset.credit_transaction_id)
    )
    return {r[0]: Decimal(r[1]) for r in rows}


def _donation_sums(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Von Hand erfasste Spenden je Umsatz (0.7.3): verbrauchen den Umsatz wie eine Zuordnung zu einer Rechnung."""
    if not tx_ids:
        return {}
    rows = db.execute(
        select(Donation.transaction_id, func.sum(Donation.amount))
        .where(Donation.transaction_id.in_(tx_ids), Donation.status == "active")
        .group_by(Donation.transaction_id)
    )
    return {r[0]: Decimal(r[1]) for r in rows}


def allocated_sum(db: Session, tx_id: uuid.UUID) -> Decimal:
    """Verbrauchter Betrag eines Umsatzes: aktive Zuordnungen plus Verrechnung mit Rücklastschriften."""
    value = db.scalar(
        select(func.coalesce(func.sum(PaymentAllocation.amount), 0)).where(
            PaymentAllocation.transaction_id == tx_id, PaymentAllocation.released_at.is_(None)
        )
    )
    offset = _offset_sums(db, [tx_id]).get(tx_id, Decimal(0))
    offset += _transfer_in_sums(db, [tx_id]).get(tx_id, Decimal(0))
    offset += _donation_sums(db, [tx_id]).get(tx_id, Decimal(0))
    return (Decimal(value or 0) + offset).quantize(Decimal("0.01"))


def allocated_sums(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    if not tx_ids:
        return {}
    rows = db.execute(
        select(PaymentAllocation.transaction_id, func.sum(PaymentAllocation.amount))
        .where(PaymentAllocation.transaction_id.in_(tx_ids), PaymentAllocation.released_at.is_(None))
        .group_by(PaymentAllocation.transaction_id)
    )
    out = {r[0]: Decimal(r[1]) for r in rows}
    for tx_id, amount in _offset_sums(db, tx_ids).items():
        out[tx_id] = out.get(tx_id, Decimal(0)) + amount
    for tx_id, amount in _transfer_in_sums(db, tx_ids).items():
        out[tx_id] = out.get(tx_id, Decimal(0)) + amount
    for tx_id, amount in _donation_sums(db, tx_ids).items():
        out[tx_id] = out.get(tx_id, Decimal(0)) + amount
    return {k: v.quantize(Decimal("0.01")) for k, v in out.items()}


def reversed_ids(db: Session, tx_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not tx_ids:
        return set()
    return set(db.scalars(select(AccountTransaction.reverses_id).where(AccountTransaction.reverses_id.in_(tx_ids))))


def open_incoming(db: Session, search: str | None = None, limit: int = 50) -> list[tuple[AccountTransaction, Decimal]]:
    """Zahlungseingänge mit noch nicht zugeordnetem Rest (nicht storniert, keine Storno-Buchung); erfasste Spenden
    verbrauchen den Umsatz wie eine Zuordnung (0.7.3)."""
    alloc = (
        select(PaymentAllocation.transaction_id, func.sum(PaymentAllocation.amount).label("used"))
        .where(PaymentAllocation.released_at.is_(None))
        .group_by(PaymentAllocation.transaction_id)
        .subquery()
    )
    offs = (
        select(TransactionOffset.credit_transaction_id, func.sum(TransactionOffset.amount).label("used"))
        .group_by(TransactionOffset.credit_transaction_id)
        .subquery()
    )
    dons = (
        select(Donation.transaction_id, func.sum(Donation.amount).label("used"))
        .where(Donation.status == "active")
        .group_by(Donation.transaction_id)
        .subquery()
    )
    rev = select(AccountTransaction.reverses_id).where(AccountTransaction.reverses_id.is_not(None))
    transferred = select(AccountTransfer.in_transaction_id).where(AccountTransfer.released_at.is_(None))
    rest = (
        AccountTransaction.amount
        - func.coalesce(alloc.c.used, 0)
        - func.coalesce(offs.c.used, 0)
        - func.coalesce(dons.c.used, 0)
    )
    q = (
        select(AccountTransaction, rest)
        .outerjoin(alloc, alloc.c.transaction_id == AccountTransaction.id)
        .outerjoin(offs, offs.c.credit_transaction_id == AccountTransaction.id)
        .outerjoin(dons, dons.c.transaction_id == AccountTransaction.id)
        .where(
            AccountTransaction.amount > 0,
            AccountTransaction.reverses_id.is_(None),
            AccountTransaction.id.not_in(rev),
            AccountTransaction.id.not_in(transferred),
            rest > 0,
        )
        .order_by(AccountTransaction.booking_date.desc(), AccountTransaction.created_at.desc())
        .limit(limit)
    )
    if search and search.strip():
        like = f"%{search.strip().lower()}%"
        q = q.where(
            or_(
                func.lower(func.coalesce(AccountTransaction.purpose, "")).like(like),
                func.lower(func.coalesce(AccountTransaction.counterparty_name, "")).like(like),
            )
        )
    return [(tx, Decimal(rest).quantize(Decimal("0.01"))) for tx, rest in db.execute(q)]


# ------------------------------------------------------------------------------------------------ offene Posten


@dataclass
class Receivable:
    paid: Decimal
    settled: Decimal

    def open_amount(self, total: Decimal) -> Decimal:
        return (total - self.paid - self.settled).quantize(Decimal("0.01"))


def receivable_sums(db: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, Receivable]:
    """Aktive Zuordnungen und Ausgleiche je Rechnung."""
    out = {i: Receivable(ZERO, ZERO) for i in invoice_ids}
    if not invoice_ids:
        return out
    for inv_id, s in db.execute(
        select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount))
        .where(PaymentAllocation.invoice_id.in_(invoice_ids), PaymentAllocation.released_at.is_(None))
        .group_by(PaymentAllocation.invoice_id)
    ):
        out[inv_id].paid = Decimal(s).quantize(Decimal("0.01"))
    for inv_id, s in db.execute(
        select(ReceivableSettlement.invoice_id, func.sum(ReceivableSettlement.amount))
        .where(ReceivableSettlement.invoice_id.in_(invoice_ids), ReceivableSettlement.revoked_at.is_(None))
        .group_by(ReceivableSettlement.invoice_id)
    ):
        out[inv_id].settled = Decimal(s).quantize(Decimal("0.01"))
    return out


def payment_status(inv: Invoice, sums: Receivable, today: date | None = None) -> tuple[str, Decimal, bool]:
    """(Status, offener Betrag, überfällig) einer festgeschriebenen Rechnung."""
    open_amount = sums.open_amount(inv.total)
    if open_amount <= 0:
        status = "paid"
    elif sums.paid + sums.settled > 0:
        status = "partial"
    else:
        status = "open"
    overdue = open_amount > 0 and inv.due_date is not None and inv.due_date < (today or berlin_today())
    return status, open_amount, overdue


def aging_bucket(due: date | None, today: date) -> str:
    days = (today - due).days if due else 0
    for key, _label, low, high in AGING_BUCKETS:
        if (low is None or days >= low) and (high is None or days <= high):
            return key
    return "not_due"


def has_payments(db: Session, invoice_id: uuid.UUID) -> bool:
    """Ob eine Rechnung aktive Zuordnungen oder Ausgleiche hat (Storno-Sperre K-5)."""
    s = receivable_sums(db, [invoice_id])[invoice_id]
    return s.paid + s.settled > 0


def _open_amount_sql():  # noqa: ANN202 – SQL-Ausdruck
    paid = (
        select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .where(PaymentAllocation.invoice_id == Invoice.id, PaymentAllocation.released_at.is_(None))
        .scalar_subquery()
    )
    settled = (
        select(func.coalesce(func.sum(ReceivableSettlement.amount), 0))
        .where(ReceivableSettlement.invoice_id == Invoice.id, ReceivableSettlement.revoked_at.is_(None))
        .scalar_subquery()
    )
    return Invoice.total - paid - settled, paid + settled


def list_receivables(
    db: Session,
    *,
    state: Literal["open", "overdue", "partial", "paid", "all"] = "open",
    search: str | None = None,
    contact_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[tuple[Invoice, Contact, Contact]], int, Decimal, dict[str, Decimal]]:
    """Festgeschriebene Rechnungen als offene Posten mit Filter; dazu Anzahl, offene Summe und Altersstruktur."""
    from sqlalchemy.orm import aliased

    member, recipient = aliased(Contact), aliased(Contact)
    open_expr, covered = _open_amount_sql()
    today = berlin_today()
    conds = [Invoice.status == RECEIVABLE_STATUS]
    if state == "open":
        conds.append(open_expr > 0)
    elif state == "overdue":
        conds += [open_expr > 0, Invoice.due_date < today]
    elif state == "partial":
        conds += [open_expr > 0, covered > 0]
    elif state == "paid":
        conds.append(open_expr <= 0)
    if contact_id is not None:
        conds.append(or_(Invoice.contact_id == contact_id, Invoice.recipient_contact_id == contact_id))
    if search and search.strip():
        like = f"%{search.strip().lower()}%"
        conds.append(
            or_(
                func.lower(func.coalesce(Invoice.number, "")).like(like),
                func.lower(func.coalesce(recipient.last_name, "")).like(like),
                func.lower(func.coalesce(recipient.first_name, "")).like(like),
                func.lower(func.coalesce(recipient.number, "")).like(like),
                func.lower(func.coalesce(member.last_name, "")).like(like),
            )
        )
    base = (
        select(Invoice, member, recipient)
        .join(member, member.id == Invoice.contact_id)
        .join(recipient, recipient.id == Invoice.recipient_contact_id)
        .where(and_(*conds))
    )
    count = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    open_sum_q = (
        select(func.coalesce(func.sum(case((open_expr > 0, open_expr), else_=0)), 0))
        .select_from(Invoice)
        .join(member, member.id == Invoice.contact_id)
        .join(recipient, recipient.id == Invoice.recipient_contact_id)
        .where(and_(*conds))
    )
    open_sum = Decimal(db.scalar(open_sum_q) or 0).quantize(Decimal("0.01"))
    # Altersstruktur über alle offenen Posten (unabhängig vom Filter)
    aging = {key: ZERO for key, *_ in AGING_BUCKETS}
    for due, amount in db.execute(
        select(Invoice.due_date, open_expr).where(Invoice.status == RECEIVABLE_STATUS, open_expr > 0)
    ):
        key = aging_bucket(due, today)
        aging[key] = (aging[key] + Decimal(amount)).quantize(Decimal("0.01"))
    rows = db.execute(
        base.order_by(Invoice.due_date.asc().nulls_last(), Invoice.number)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(r[0], r[1], r[2]) for r in rows], count, open_sum, aging


def _lock_receivable(db: Session, invoice_id: uuid.UUID) -> Invoice:
    inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update(of=Invoice))
    if inv is None:
        raise bad_request("Die Rechnung gibt es nicht.")
    if inv.status != RECEIVABLE_STATUS:
        raise bad_request("Zahlungen lassen sich nur festgeschriebenen, nicht stornierten Rechnungen zuordnen.")
    return inv


class AllocationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    invoice_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=500)


def allocate(db: Session, body: AllocationIn, actor: Actor) -> PaymentAllocation:
    """Zahlungseingang einer Rechnung zuordnen (Teilbetrag möglich, K-6)."""
    # Sperrreihenfolge: erst Umsatz, dann Rechnung (gleiche Reihenfolge überall)
    tx = _lock_transaction(db, body.transaction_id)
    inv = _lock_receivable(db, body.invoice_id)
    amount = _money(body.amount)
    if tx.amount <= 0 or tx.reverses_id is not None:
        raise bad_request("Zuordnen lassen sich nur Zahlungseingänge.")
    if reversal_of(db, tx.id) is not None:
        raise bad_request("Die Buchung ist storniert.")
    if transfer_of(db, tx.id) is not None:
        raise bad_request(
            "Der Umsatz ist eine Umbuchung zwischen Vereinskonten und lässt sich keiner Rechnung zuordnen."
        )
    rest = (tx.amount - allocated_sum(db, tx.id)).quantize(Decimal("0.01"))
    open_amount = receivable_sums(db, [inv.id])[inv.id].open_amount(inv.total)
    errors: dict[str, str] = {}
    if amount > rest:
        errors["amount"] = f"Höchstens der nicht zugeordnete Rest des Umsatzes ({rest:.2f} €)"
    elif amount > open_amount:
        errors["amount"] = f"Höchstens der offene Betrag der Rechnung ({open_amount:.2f} €)"
    if errors:
        raise bad_request("Der Betrag ist zu hoch.", errors)
    alloc = PaymentAllocation(
        transaction_id=tx.id, invoice_id=inv.id, amount=amount, note=_clean(body.note), created_by=actor.user_id
    )
    db.add(alloc)
    db.flush()
    audit.record(
        db,
        "receivables.allocated",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={
            "allocation_id": str(alloc.id),
            "transaction_id": str(tx.id),
            "amount": str(amount),
            "number": inv.number,
        },
    )
    ledger.prefill(db, tx.id, actor)  # Vorbelegung der Buchung aus der Rechnung (P-4)
    return alloc


def release_allocation(
    db: Session, alloc_id: uuid.UUID, reason: str, actor: Actor, *, return_debit: bool = False
) -> PaymentAllocation:
    alloc = db.scalar(select(PaymentAllocation).where(PaymentAllocation.id == alloc_id).with_for_update())
    if alloc is None:
        raise bad_request("Die Zuordnung gibt es nicht.")
    text = _reason(reason)
    if alloc.released_at is not None:
        raise bad_request("Die Zuordnung ist bereits gelöst.")
    if not return_debit:
        # 0.7.3: Eine bestätigte Zuwendung bleibt belegt; die Bestätigung wird zuerst storniert (Korrektur durch
        # Storno). Eine Rücklastschrift löst die Zuordnung trotzdem; die Bestätigung zeigt das dann als Hinweis.
        confirmed = db.scalar(
            select(DonationReceipt.number)
            .join(DonationReceiptItem, DonationReceiptItem.receipt_id == DonationReceipt.id)
            .where(
                DonationReceiptItem.allocation_id == alloc.id,
                DonationReceiptItem.active.is_(True),
                DonationReceipt.status == "released",
            )
        )
        if confirmed:
            raise bad_request(
                f"Die Zahlung ist in der Zuwendungsbestätigung {confirmed} bestätigt. Bitte zuerst die Bestätigung "
                "stornieren (Spenden → Bestätigungen).",
                code="donation_confirmed",
            )
    alloc.released_at, alloc.released_by, alloc.release_reason = utcnow(), actor.user_id, text
    db.flush()
    audit.record(
        db,
        "receivables.allocation_released",
        actor,
        object_type="invoice",
        object_id=alloc.invoice_id,
        details={"allocation_id": str(alloc.id), "amount": str(alloc.amount)},
    )
    ledger.prefill(db, alloc.transaction_id, actor)
    return alloc


class SettlementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_id: uuid.UUID
    kind: Literal["external_payment", "waiver", "write_off"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    settled_on: date
    reason: str = Field(min_length=1, max_length=2000)


def settle(db: Session, body: SettlementIn, actor: Actor) -> ReceivableSettlement:
    """Ausgleich ohne Umsatz mit Begründung (K-3, K-4)."""
    inv = _lock_receivable(db, body.invoice_id)
    text = _reason(body.reason)
    amount = _money(body.amount)
    open_amount = receivable_sums(db, [inv.id])[inv.id].open_amount(inv.total)
    if amount > open_amount:
        raise bad_request("Der Betrag ist zu hoch.", {"amount": f"Höchstens der offene Betrag ({open_amount:.2f} €)"})
    if body.settled_on > berlin_today():
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"settled_on": "Nicht in der Zukunft"})
    s = ReceivableSettlement(
        invoice_id=inv.id,
        kind=body.kind,
        amount=amount,
        settled_on=body.settled_on,
        reason=text,
        created_by=actor.user_id,
    )
    db.add(s)
    db.flush()
    audit.record(
        db,
        "receivables.settled",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"settlement_id": str(s.id), "kind": s.kind, "amount": str(amount), "number": inv.number},
    )
    return s


def revoke_settlement(db: Session, settlement_id: uuid.UUID, reason: str, actor: Actor) -> ReceivableSettlement:
    s = db.scalar(select(ReceivableSettlement).where(ReceivableSettlement.id == settlement_id).with_for_update())
    if s is None:
        raise bad_request("Den Ausgleich gibt es nicht.")
    text = _reason(reason)
    if s.revoked_at is not None:
        raise bad_request("Der Ausgleich ist bereits zurückgenommen.")
    s.revoked_at, s.revoked_by, s.revoke_reason = utcnow(), actor.user_id, text
    db.flush()
    audit.record(
        db,
        "receivables.settlement_revoked",
        actor,
        object_type="invoice",
        object_id=s.invoice_id,
        details={"settlement_id": str(s.id), "kind": s.kind, "amount": str(s.amount)},
    )
    return s


def history(
    db: Session, invoice_id: uuid.UUID
) -> tuple[list[tuple[PaymentAllocation, AccountTransaction, FinanceAccount]], list[ReceivableSettlement]]:
    allocs = db.execute(
        select(PaymentAllocation, AccountTransaction, FinanceAccount)
        .join(AccountTransaction, AccountTransaction.id == PaymentAllocation.transaction_id)
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .where(PaymentAllocation.invoice_id == invoice_id)
        .order_by(PaymentAllocation.created_at)
    ).all()
    settlements = db.scalars(
        select(ReceivableSettlement)
        .where(ReceivableSettlement.invoice_id == invoice_id)
        .order_by(ReceivableSettlement.created_at)
    ).all()
    return [(a, t, f) for a, t, f in allocs], list(settlements)


def allocations_of_transaction(db: Session, tx_id: uuid.UUID) -> list[tuple[PaymentAllocation, Invoice]]:
    rows = db.execute(
        select(PaymentAllocation, Invoice)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.transaction_id == tx_id)
        .order_by(PaymentAllocation.created_at)
    ).all()
    return [(a, i) for a, i in rows]
