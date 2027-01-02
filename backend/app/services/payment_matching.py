"""Zuordnungsvorschläge aus der Datenbank (Phase 0.4.3, V-F-07, F-7): Daten sammeln, Vorschläge berechnen, übernehmen.

Vorschläge werden bei jedem Abruf neu berechnet und nicht gespeichert. Übernommen wird ein Vorschlag nur, wenn er
beim Übernehmen noch genau so besteht (Kennung), damit niemand einen veralteten Vorschlag bestätigt.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.domain import payment_matching as pm
from app.models import AccountTransaction, Contact, DirectDebitItem, Invoice, MemberBankAccount, SepaMandate
from app.services import audit, finance, member_bank
from app.services.audit import Actor

#: Höchstzahl der Zahlungseingänge je Abruf
MAX_PAYMENTS = 1000


@dataclass
class Result:
    tx: AccountTransaction
    rest: Decimal
    suggestions: list[pm.Suggestion]


@dataclass
class Context:
    results: list[Result]
    invoices: dict[uuid.UUID, Invoice]
    open_amounts: dict[uuid.UUID, Decimal]
    contacts: dict[uuid.UUID, Contact]


def _open_invoices(db: Session) -> tuple[dict[uuid.UUID, Invoice], dict[uuid.UUID, Decimal]]:
    """Festgeschriebene Rechnungen mit offenem Betrag, die nicht in einer laufenden Lastschrift stecken (K-25)."""
    open_sql, _ = finance._open_amount_sql()
    busy = select(DirectDebitItem.invoice_id).where(DirectDebitItem.status == "pending")
    rows = db.execute(
        select(Invoice, open_sql).where(
            Invoice.status == finance.RECEIVABLE_STATUS,
            Invoice.total > 0,
            Invoice.number.is_not(None),
            open_sql > 0,
            Invoice.id.not_in(busy),
        )
    ).all()
    return {inv.id: inv for inv, _ in rows}, {inv.id: Decimal(o).quantize(pm.CENT) for inv, o in rows}


def _iban_contacts(db: Session, txs: list[AccountTransaction]) -> dict[uuid.UUID, tuple[uuid.UUID, ...]]:
    by_hmac: dict[str, list[uuid.UUID]] = {}
    for t in txs:
        if t.counterparty_iban:
            by_hmac.setdefault(member_bank.iban_hmac(t.counterparty_iban), []).append(t.id)
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    if by_hmac:
        for contact_id, h in db.execute(
            select(MemberBankAccount.contact_id, MemberBankAccount.iban_hmac).where(
                MemberBankAccount.iban_hmac.in_(list(by_hmac))
            )
        ):
            for tx_id in by_hmac.get(h or "", []):
                out.setdefault(tx_id, []).append(contact_id)
    return {k: tuple(dict.fromkeys(v)) for k, v in out.items()}


def _mandate_contacts(db: Session, txs: list[AccountTransaction]) -> dict[uuid.UUID, tuple[uuid.UUID, ...]]:
    refs = {t.mandate_reference for t in txs if t.mandate_reference}
    if not refs:
        return {}
    by_ref: dict[str, list[uuid.UUID]] = {}
    for contact_id, ref in db.execute(
        select(SepaMandate.contact_id, SepaMandate.reference).where(SepaMandate.reference.in_(refs))
    ):
        by_ref.setdefault(ref, []).append(contact_id)
    return {t.id: tuple(by_ref[t.mandate_reference]) for t in txs if t.mandate_reference in by_ref}


def compute(db: Session, transaction_ids: list[uuid.UUID] | None = None) -> Context:
    """Vorschläge für alle offenen Zahlungseingänge (oder die genannten)."""
    payments = finance.open_incoming(db, limit=MAX_PAYMENTS)
    if transaction_ids is not None:
        wanted = set(transaction_ids)
        payments = [(t, r) for t, r in payments if t.id in wanted]
    invoices, open_amounts = _open_invoices(db)
    # Bereinigte Rechnungen (Löschkonzept, ohne Kontakt) sind nie offen; sie werden dennoch ausgelassen
    invoices = {k: i for k, i in invoices.items() if i.contact_id is not None and i.recipient_contact_id is not None}
    contact_ids = {c for i in invoices.values() for c in (i.contact_id, i.recipient_contact_id) if c is not None}
    contacts = {c.id: c for c in db.scalars(select(Contact).where(Contact.id.in_(contact_ids)))} if contact_ids else {}
    idx = pm.build_index(
        (
            pm.OpenInvoice(
                id=inv.id,
                number=inv.number or "",
                open_amount=open_amounts[inv.id],
                contact_ids=tuple(dict.fromkeys(c for c in (inv.contact_id, inv.recipient_contact_id) if c)),
                payer_id=inv.recipient_contact_id,
            )
            for inv in invoices.values()
            if inv.recipient_contact_id is not None
        ),
        {c.id: [n for n in (c.number, c.debtor_number) if n] for c in contacts.values()},
    )
    txs = [t for t, _ in payments]
    ibans, mandates = _iban_contacts(db, txs), _mandate_contacts(db, txs)
    results = [
        Result(
            tx,
            rest,
            pm.suggest(
                pm.Payment(
                    id=tx.id,
                    rest=rest,
                    purpose=" ".join(x for x in (tx.purpose, tx.counterparty_name) if x),
                    iban_contacts=ibans.get(tx.id, ()),
                    mandate_contacts=mandates.get(tx.id, ()),
                ),
                idx,
            ),
        )
        for tx, rest in payments
    ]
    return Context(results, invoices, open_amounts, contacts)


def accept(db: Session, keys: list[str], actor: Actor) -> int:
    """Vorschläge übernehmen (je Vorschlag ein Klick oder mehrere ausgewählte, F-7). Gibt die Zahl der Zuordnungen."""
    if not keys:
        raise bad_request("Bitte mindestens einen Vorschlag wählen.")
    if len(set(keys)) != len(keys):
        raise bad_request("Jeder Vorschlag lässt sich nur einmal übernehmen.")
    tx_ids: list[uuid.UUID] = []
    for k in keys:
        try:
            tx_ids.append(uuid.UUID(k.split("|", 1)[0]))
        except ValueError:
            raise bad_request("Der Vorschlag ist ungültig.") from None
    if len(set(tx_ids)) != len(tx_ids):
        raise bad_request("Je Zahlungseingang lässt sich nur ein Vorschlag übernehmen.")
    current = {s.key: s for r in compute(db, tx_ids).results for s in r.suggestions}
    missing = [k for k in keys if k not in current]
    if missing:
        raise bad_request(
            "Mindestens ein Vorschlag besteht so nicht mehr (z. B. weil inzwischen etwas zugeordnet wurde). "
            "Bitte die Liste neu laden."
        )
    count = 0
    for k in keys:
        s = current[k]
        for invoice_id, amount in s.allocations:
            finance.allocate(
                db,
                finance.AllocationIn(
                    transaction_id=s.transaction_id,
                    invoice_id=invoice_id,
                    amount=amount,
                    note="Zuordnungsvorschlag übernommen",
                ),  # fmt: skip
                actor,
            )
            count += 1
        audit.record(db, "receivables.suggestion_accepted", actor, object_type="account_transaction",
                     object_id=s.transaction_id,
                     details={"invoices": [str(i) for i, _ in s.allocations], "signals": s.signals,
                              "confidence": s.confidence, "ambiguous": s.ambiguous})  # fmt: skip
    return count
