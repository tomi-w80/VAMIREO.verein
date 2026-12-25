"""Umbuchungen zwischen Vereinskonten (Phase 0.4.3, V-F-07, docs/KONZEPT_PHASE_0.4.md §7, K-27 bis K-30).

Eine Umbuchung verknüpft einen Ausgang auf einem Vereinskonto mit dem Eingang desselben Betrags auf einem anderen.
Verknüpfte Umsätze zählen nicht als Einnahme oder Ausgabe und lassen sich keiner Rechnung zuordnen. Für Einzahlungen
aus der Kasse (oder Abhebungen in die Kasse) kann die Gegenbuchung im Kassenbuch gleich mit erzeugt werden.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.core.time import utcnow
from app.models import AccountTransaction, AccountTransfer, DirectDebitItem, FinanceAccount, TransactionOffset
from app.services import accounting, audit, finance, periods
from app.services.audit import Actor

#: Höchster Abstand der Buchungstage für Vorschläge (K-28)
SUGGEST_DAYS = 5
#: Höchster Abstand für die Auswahl beim Verknüpfen von Hand
CANDIDATE_DAYS = 14


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _blocked_reason(db: Session, tx: AccountTransaction) -> str | None:
    """Warum ein Umsatz nicht Teil einer Umbuchung sein kann (None = möglich)."""
    if tx.reverses_id is not None:
        return "Eine Storno-Buchung lässt sich nicht als Umbuchung verknüpfen."
    if finance.reversal_of(db, tx.id) is not None:
        return "Die Buchung ist storniert."
    if finance.transfer_of(db, tx.id) is not None:
        return "Die Buchung ist bereits als Umbuchung verknüpft."
    if accounting.has_splits(db, tx.id):
        return "Die Buchung ist bereits in Teilpositionen zugeordnet. Bitte zuerst die Teilpositionen entfernen."
    if tx.amount > 0 and finance.allocated_sum(db, tx.id) > 0:
        return "Der Zahlungseingang ist einer Rechnung zugeordnet oder verrechnet. Bitte zuerst die Zuordnung lösen."
    if tx.amount < 0:
        if db.scalar(select(TransactionOffset.id).where(TransactionOffset.debit_transaction_id == tx.id)):
            return "Die Belastung ist als Rücklastschrift verrechnet."
        if db.scalar(select(DirectDebitItem.id).where(DirectDebitItem.return_transaction_id == tx.id)):
            return "Die Belastung ist als Rücklastschrift erfasst."
    return None


def _lock_pair(db: Session, a: uuid.UUID, b: uuid.UUID) -> tuple[AccountTransaction, AccountTransaction]:
    # Feste Sperrreihenfolge (nach Kennung), damit sich zwei gleichzeitige Verknüpfungen nicht verklemmen
    first, second = sorted((a, b))
    locked = {first: finance._lock_transaction(db, first), second: finance._lock_transaction(db, second)}
    return locked[a], locked[b]


def link(db: Session, out_id: uuid.UUID, in_id: uuid.UUID, note: str | None, actor: Actor) -> AccountTransfer:
    out_tx, in_tx = _lock_pair(db, out_id, in_id)
    if out_tx.amount >= 0 or in_tx.amount <= 0:
        raise bad_request("Eine Umbuchung verknüpft einen Ausgang mit einem Eingang.")
    if out_tx.account_id == in_tx.account_id:
        raise bad_request("Ausgang und Eingang müssen auf verschiedenen Vereinskonten gebucht sein.")
    if -out_tx.amount != in_tx.amount:
        raise bad_request(f"Die Beträge stimmen nicht überein ({-out_tx.amount:.2f} € und {in_tx.amount:.2f} €).")
    for tx in (out_tx, in_tx):
        reason = _blocked_reason(db, tx)
        if reason:
            raise bad_request(reason)
        periods.ensure_open(db, tx.booking_date)
    transfer = AccountTransfer(
        out_transaction_id=out_tx.id, in_transaction_id=in_tx.id, note=_clean(note), created_by=actor.user_id
    )
    db.add(transfer)
    db.flush()
    audit.record(db, "finance.transfer_linked", actor, object_type="account_transfer", object_id=transfer.id,
                 details={"out_transaction_id": str(out_tx.id), "in_transaction_id": str(in_tx.id),
                          "amount": str(in_tx.amount)})  # fmt: skip
    return transfer


def create_cash_counterpart(
    db: Session, tx_id: uuid.UUID, cash_account_id: uuid.UUID, note: str | None, actor: Actor
) -> AccountTransfer:
    """Gegenbuchung im Kassenbuch erzeugen und verknüpfen, z. B. Einzahlung der Barkasse auf das Bankkonto."""
    tx = finance._lock_transaction(db, tx_id)
    acc = db.get(FinanceAccount, tx.account_id)
    cash = db.get(FinanceAccount, cash_account_id)
    assert acc is not None
    if cash is None or cash.kind != "cash":
        raise bad_request("Bitte eine Kasse wählen.", {"cash_account_id": "Keine Kasse"})
    if cash.id == acc.id:
        raise bad_request("Die Gegenbuchung muss in einer anderen Kasse liegen.", {"cash_account_id": "Gleiches Konto"})
    reason = _blocked_reason(db, tx)
    if reason:
        raise bad_request(reason)
    # Kassensicht: Abhebung vom Bankkonto kommt „von“ dort, Einzahlung geht „an“ das Bankkonto
    direction = "von" if tx.amount < 0 else "an"
    purpose = f"Umbuchung {direction} {acc.name}" + (f": {_clean(note)}" if _clean(note) else "")
    counter = finance.create_cash_entry(
        db,
        cash.id,
        finance.CashEntryIn(booking_date=tx.booking_date, amount=-tx.amount, purpose=purpose[:500]),
        actor,
    )
    out_id, in_id = (tx.id, counter.id) if tx.amount < 0 else (counter.id, tx.id)
    return link(db, out_id, in_id, note, actor)


def release(db: Session, transfer_id: uuid.UUID, reason: str, actor: Actor) -> AccountTransfer:
    t = db.scalar(select(AccountTransfer).where(AccountTransfer.id == transfer_id).with_for_update())
    if t is None:
        raise bad_request("Die Umbuchung gibt es nicht.")
    text = (reason or "").strip()
    if not text:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    if t.released_at is not None:
        raise bad_request("Die Umbuchung ist bereits gelöst.")
    for tx_id in (t.out_transaction_id, t.in_transaction_id):
        tx = db.get(AccountTransaction, tx_id)
        assert tx is not None
        periods.ensure_open(db, tx.booking_date)
    t.released_at, t.released_by, t.release_reason = utcnow(), actor.user_id, text[:500]
    db.flush()
    audit.record(db, "finance.transfer_released", actor, object_type="account_transfer", object_id=t.id,
                 details={"out_transaction_id": str(t.out_transaction_id),
                          "in_transaction_id": str(t.in_transaction_id)})  # fmt: skip
    return t


# ------------------------------------------------------------------------------------------------ Vorschläge


@dataclass
class TransferSuggestion:
    out_tx: AccountTransaction
    in_tx: AccountTransaction
    #: sure = IBAN des anderen Vereinskontos im Umsatz; possible = Kasse ↔ Bank mit gleichem Betrag
    confidence: str
    reason: str


def _free_transactions(db: Session, account_ids: list[uuid.UUID]) -> list[AccountTransaction]:
    """Umsätze, die noch Teil einer Umbuchung werden können (ohne Storno, Zuordnung, Verrechnung)."""
    if not account_ids:
        return []
    reversed_ = select(AccountTransaction.reverses_id).where(AccountTransaction.reverses_id.is_not(None))
    linked = (
        select(AccountTransfer.out_transaction_id)
        .where(AccountTransfer.released_at.is_(None))
        .union(select(AccountTransfer.in_transaction_id).where(AccountTransfer.released_at.is_(None)))
    )
    offsets = select(TransactionOffset.debit_transaction_id)
    returns = select(DirectDebitItem.return_transaction_id).where(DirectDebitItem.return_transaction_id.is_not(None))
    txs = list(
        db.scalars(
            select(AccountTransaction).where(
                AccountTransaction.account_id.in_(account_ids),
                AccountTransaction.reverses_id.is_(None),
                AccountTransaction.id.not_in(reversed_),
                AccountTransaction.id.not_in(linked),
                AccountTransaction.id.not_in(offsets),
                AccountTransaction.id.not_in(returns),
            )
        )
    )
    used = finance.allocated_sums(db, [t.id for t in txs if t.amount > 0])
    return [t for t in txs if t.amount < 0 or used.get(t.id, Decimal(0)) == 0]


def suggestions(db: Session) -> list[TransferSuggestion]:
    """Mögliche Umbuchungen: gleicher Betrag, Abstand höchstens fünf Tage, nie automatisch verknüpft (K-28)."""
    accounts = {a.id: a for a in db.scalars(select(FinanceAccount))}
    by_iban = {a.iban: a.id for a in accounts.values() if a.iban}
    txs = _free_transactions(db, list(accounts))
    ins: dict[Decimal, list[AccountTransaction]] = {}
    for t in txs:
        if t.amount > 0:
            ins.setdefault(t.amount, []).append(t)
    pairs: list[tuple[int, int, TransferSuggestion]] = []
    for o in (t for t in txs if t.amount < 0):
        for i in ins.get(-o.amount, []):
            if i.account_id == o.account_id or abs((i.booking_date - o.booking_date).days) > SUGGEST_DAYS:
                continue
            a_out, a_in = accounts[o.account_id], accounts[i.account_id]
            iban_match = (
                by_iban.get(o.counterparty_iban or "") == a_in.id or by_iban.get(i.counterparty_iban or "") == a_out.id
            )
            if iban_match:
                s = TransferSuggestion(o, i, "sure", "Die IBAN des anderen Vereinskontos steht im Umsatz")
            elif {a_out.kind, a_in.kind} == {"bank", "cash"}:
                s = TransferSuggestion(o, i, "possible", "Kasse und Bankkonto mit gleichem Betrag")
            else:
                continue
            pairs.append((0 if iban_match else 1, abs((i.booking_date - o.booking_date).days), s))
    pairs.sort(key=lambda p: (p[0], p[1], p[2].out_tx.booking_date))
    used: set[uuid.UUID] = set()
    out: list[TransferSuggestion] = []
    for _, _, s in pairs:
        if s.out_tx.id in used or s.in_tx.id in used:
            continue
        used.update((s.out_tx.id, s.in_tx.id))
        out.append(s)
    return out


def candidates(db: Session, tx: AccountTransaction) -> list[AccountTransaction]:
    """Gegenbuchungen zum Verknüpfen von Hand: anderes Vereinskonto, umgekehrter Betrag, bis 14 Tage Abstand."""
    others = [a.id for a in db.scalars(select(FinanceAccount).where(FinanceAccount.id != tx.account_id))]
    lo, hi = tx.booking_date - timedelta(days=CANDIDATE_DAYS), tx.booking_date + timedelta(days=CANDIDATE_DAYS)
    return sorted(
        (t for t in _free_transactions(db, others) if t.amount == -tx.amount and lo <= t.booking_date <= hi),
        key=lambda t: (abs((t.booking_date - tx.booking_date).days), t.booking_date),
    )


def transfer_counterparts(db: Session, transfers: list[AccountTransfer]) -> dict[uuid.UUID, AccountTransaction]:
    ids = {t.out_transaction_id for t in transfers} | {t.in_transaction_id for t in transfers}
    if not ids:
        return {}
    return {t.id: t for t in db.scalars(select(AccountTransaction).where(AccountTransaction.id.in_(ids)))}


def history(db: Session, tx_id: uuid.UUID) -> list[AccountTransfer]:
    return list(
        db.scalars(
            select(AccountTransfer)
            .where(or_(AccountTransfer.out_transaction_id == tx_id, AccountTransfer.in_transaction_id == tx_id))
            .order_by(AccountTransfer.created_at)
        )
    )
