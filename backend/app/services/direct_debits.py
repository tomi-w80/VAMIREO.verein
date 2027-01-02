"""Lastschriftstapel, Datei pain.008.001.08, Gutschrift und Rücklastschrift (Phase 0.4.2, V-F-06, F-3 bis F-8).

Ablauf: **vorbereiten** (Rechnungen mit Zahlungsart Lastschrift, die am Einzugstag fällig, vorab informiert und durch
ein gültiges Mandat gedeckt sind) → **freigeben** (Vier-Augen-Prinzip einschaltbar, F-5) → **exportieren** (Datei
pain.008.001.08 nach Schemaprüfung, verschlüsselt mit SHA-256 abgelegt, nie neu erzeugt; Mandate gelten als genutzt)
→ Datei selbst im Onlinebanking hochladen (keine Bankverbindung, V-F-04) → **Gutschrift zuordnen** (Sammelgutschrift
aus dem Kontoauszug oder Einzelgutschriften über die Ende-zu-Ende-Referenz) → bei **Rücklastschrift** wird die
Zuordnung gelöst und die Forderung ist wieder offen; keine Gebühren für das Mitglied (F-8). Die Rückbuchung wird mit
der Gutschrift verrechnet, damit der Betrag nicht erneut zugeordnet werden kann.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import pain008, sepa
from app.models import (
    AccountTransaction,
    Contact,
    DirectDebitBatch,
    DirectDebitItem,
    FinanceAccount,
    Invoice,
    InvoiceDelivery,
    MemberBankAccount,
    SepaMandate,
    TransactionOffset,
)
from app.services import audit, finance, mandates
from app.services import member_bank as banksvc
from app.services.audit import Actor
from app.services.billing import get_settings
from app.services.delivery import SENT
from app.services.organization import get_organization

BATCH_STATUS_LABELS = {
    "prepared": "vorbereitet",
    "approved": "freigegeben",
    "exported": "exportiert",
    "booked": "gebucht",
    "cancelled": "verworfen",
}
ITEM_STATUS_LABELS = {"pending": "offen", "paid": "bezahlt", "returned": "zurückgegeben", "cancelled": "verworfen"}
#: Häufige Rückgabegründe (ISO 20022), frei ergänzbar
RETURN_REASONS = {
    "AC01": "IBAN fehlerhaft",
    "AC04": "Konto erloschen",
    "AC06": "Konto gesperrt",
    "AM04": "Deckung unzureichend",
    "MD01": "Kein gültiges Mandat",
    "MD06": "Widerspruch durch den Zahler",
    "MS02": "Widerspruch durch den Zahler (ohne Angabe von Gründen)",
    "MS03": "Sonstige Gründe",
    "SL01": "Lastschriftsperre",
}
FOUR_EYES_MESSAGE = (
    "Vier-Augen-Prinzip: Wer den Stapel vorbereitet oder geändert hat, kann ihn nicht freigeben. Bitte eine zweite "
    "Person mit dem Recht „Lastschriftstapel freigeben“ beauftragen."
)
_E2E_CHARS = re.compile(r"[^A-Za-z0-9+?/:().,'-]")


def _money(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"))


def _ctx(batch_id: uuid.UUID) -> str:
    return f"direct_debit_batches:{batch_id}"


def _person_name(c: Contact) -> str:
    if c.kind == "person":
        return " ".join(p for p in (c.first_name, c.last_name) if p) or (c.last_name or "")
    return c.last_name or ""


# -------------------------------------------------------------------------------------------- Kandidaten


@dataclass
class Candidate:
    invoice: Invoice
    contact: Contact
    amount: Decimal
    sent_on: date | None
    mandate: SepaMandate | None
    problem: str | None


def sent_on(db: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, date]:
    """Tag des ersten zählenden Versands je Rechnung (Berliner Datum) – Beginn der Vorabinformationsfrist (F-3)."""
    if not invoice_ids:
        return {}
    when = func.coalesce(InvoiceDelivery.processed_at, InvoiceDelivery.printed_at, InvoiceDelivery.requested_at)
    rows = db.execute(
        select(InvoiceDelivery.invoice_id, func.min(func.timezone("Europe/Berlin", when)))
        .where(
            InvoiceDelivery.invoice_id.in_(invoice_ids),
            InvoiceDelivery.kind == "invoice",
            InvoiceDelivery.status.in_(SENT),
        )
        .group_by(InvoiceDelivery.invoice_id)
    )
    return {r[0]: r[1].date() for r in rows}


def _active_invoice_ids(db: Session) -> set[uuid.UUID]:
    return set(db.scalars(select(DirectDebitItem.invoice_id).where(DirectDebitItem.status.in_(("pending", "paid")))))


def debit_invoices(db: Session) -> list[Invoice]:
    """Festgeschriebene Rechnungen mit Zahlungsart Lastschrift, die in keiner laufenden Lastschrift stecken."""
    busy = _active_invoice_ids(db)
    q = (
        select(Invoice)
        .where(Invoice.status == "finalized", Invoice.text_snapshot["payment_method"].astext == "direct_debit")
        .order_by(Invoice.due_date, Invoice.number)
    )
    return [inv for inv in db.scalars(q) if inv.id not in busy]


def check_invoice(
    db: Session, inv: Invoice, collection_date: date, open_amount: Decimal, sent: date | None, days: int
) -> tuple[SepaMandate | None, str | None]:
    if open_amount <= 0:
        return None, "Die Rechnung ist bereits ausgeglichen."
    if inv.due_date and inv.due_date > collection_date:
        return None, f"Erst fällig am {inv.due_date:%d.%m.%Y}."
    if sent is None:
        return None, "Die Rechnung ist noch nicht versendet (Vorabinformation fehlt)."
    if sent + timedelta(days=days) > collection_date:
        earliest = pain008.next_business_day(sent + timedelta(days=days))
        return None, f"Vorabinformation läuft noch: Einzug frühestens am {earliest:%d.%m.%Y}."
    if inv.recipient_contact_id is None:  # bereinigt nach dem Löschkonzept (0.9.3)
        return None, "Die Rechnung ist nach dem Löschkonzept bereinigt."
    mandate, problem = mandates.usable_mandate(db, inv.recipient_contact_id, collection_date)
    if mandate is None:
        return None, problem
    return mandate, None


def candidates(db: Session, collection_date: date) -> list[Candidate]:
    invs = debit_invoices(db)
    ids = [i.id for i in invs]
    sums = finance.receivable_sums(db, ids)
    sent = sent_on(db, ids)
    days = get_settings(db).prenotification_days
    out = []
    for inv in invs:
        open_amount = sums[inv.id].open_amount(inv.total)
        mandate, problem = check_invoice(db, inv, collection_date, open_amount, sent.get(inv.id), days)
        contact = db.get(Contact, inv.recipient_contact_id)
        assert contact is not None
        out.append(Candidate(inv, contact, open_amount, sent.get(inv.id), mandate, problem))
    return out


# ------------------------------------------------------------------------------------------------ Stapel


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    creditor_account_id: uuid.UUID
    collection_date: date
    invoice_ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)
    note: str | None = Field(default=None, max_length=500)


def _check_collection_date(d: date) -> None:
    today = berlin_today()
    if d <= today:
        raise bad_request(
            "Der Einzugstag muss in der Zukunft liegen (Einreichung spätestens einen Bankarbeitstag vorher).",
            {"collection_date": "Nicht heute oder früher"},
        )
    if not pain008.is_business_day(d):
        nxt = pain008.next_business_day(d)
        raise bad_request(
            f"Der Einzugstag ist kein Bankarbeitstag. Nächster möglicher Tag: {nxt:%d.%m.%Y}.",
            {"collection_date": "Kein Bankarbeitstag (Wochenende oder TARGET2-Feiertag)"},
        )


def _creditor_account(db: Session, account_id: uuid.UUID) -> FinanceAccount:
    acc = db.get(FinanceAccount, account_id)
    if acc is None or acc.kind != "bank" or not acc.active or not acc.iban:
        raise bad_request(
            "Bitte ein aktives Bankkonto des Vereins wählen.", {"creditor_account_id": "Bankkonto erforderlich"}
        )
    return acc


def _creditor_id(db: Session) -> str:
    cid = get_organization(db).creditor_id
    if not cid:
        raise bad_request(
            "Für Lastschriften fehlt die Gläubiger-Identifikationsnummer des Vereins (sys → Organisation)."
        )
    return sepa.normalize(cid)


def _end_to_end(db: Session, inv: Invoice) -> str:
    base = _E2E_CHARS.sub("", inv.number or "")[:30] or uuid.uuid4().hex[:12]
    ref, n = base, 1
    while db.scalar(select(DirectDebitItem.id).where(DirectDebitItem.end_to_end_id == ref)) is not None:
        n += 1
        ref = f"{base}-{n}"
    return ref


def create_batch(db: Session, body: BatchIn, actor: Actor) -> DirectDebitBatch:
    _check_collection_date(body.collection_date)
    _creditor_id(db)
    acc = _creditor_account(db, body.creditor_account_id)
    ids = list(dict.fromkeys(body.invoice_ids))
    by_id = {c.invoice.id: c for c in candidates(db, body.collection_date)}
    problems = []
    for inv_id in ids:
        c = by_id.get(inv_id)
        if c is None:
            problems.append(
                "Eine Rechnung ist nicht (mehr) für die Lastschrift vorgesehen oder steckt schon in einem Stapel."
            )
        elif c.problem:
            problems.append(f"{c.invoice.number}: {c.problem}")
    if problems:
        raise bad_request("Der Stapel lässt sich so nicht anlegen. " + " ".join(problems[:5]), code="not_collectible")
    batch = DirectDebitBatch(
        id=uuid7(),
        creditor_account_id=acc.id,
        collection_date=body.collection_date,
        note=(body.note or "").strip() or None,
        created_by=actor.user_id,
        prepared_by=actor.user_id,
    )
    db.add(batch)
    db.flush()
    for inv_id in ids:
        c = by_id[inv_id]
        assert c.mandate is not None
        account = db.get(MemberBankAccount, c.mandate.bank_account_id)
        assert account is not None
        db.add(
            DirectDebitItem(
                id=uuid7(),
                batch_id=batch.id,
                invoice_id=c.invoice.id,
                mandate_id=c.mandate.id,
                amount=c.amount,
                end_to_end_id=_end_to_end(db, c.invoice),
                remittance=pain008.sepa_text(c.invoice.payment_reference or c.invoice.number, 140),
                debtor_name=pain008.sepa_text(account.account_holder or _person_name(c.contact), 70) or "Unbekannt",
                iban_masked=account.iban_masked,
            )
        )
        db.flush()
    audit.record(db, "finance.debit_batch_created", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details={"collection_date": body.collection_date.isoformat(), "count": len(ids)})  # fmt: skip
    return batch


def get_batch(db: Session, batch_id: uuid.UUID, lock: bool = False) -> DirectDebitBatch:
    q = select(DirectDebitBatch).where(DirectDebitBatch.id == batch_id)
    batch = db.scalar(q.with_for_update() if lock else q)
    if batch is None:
        raise not_found()
    return batch


def items_of(db: Session, batch_id: uuid.UUID) -> list[DirectDebitItem]:
    return list(
        db.scalars(
            select(DirectDebitItem).where(DirectDebitItem.batch_id == batch_id).order_by(DirectDebitItem.created_at)
        )
    )


def totals(items: list[DirectDebitItem]) -> tuple[int, Decimal]:
    active = [i for i in items if i.status != "cancelled"]
    return len(active), _money(sum((i.amount for i in active), Decimal("0")))


def _check_version(batch: DirectDebitBatch, version: int) -> None:
    if batch.version != version:
        raise conflict()


def remove_item(db: Session, batch: DirectDebitBatch, item_id: uuid.UUID, version: int, actor: Actor) -> None:
    _check_version(batch, version)
    if batch.status != "prepared":
        raise bad_request("Positionen lassen sich nur aus einem vorbereiteten Stapel entfernen.")
    item = db.get(DirectDebitItem, item_id)
    if item is None or item.batch_id != batch.id or item.status != "pending":
        raise not_found()
    item.status = "cancelled"
    batch.prepared_by = actor.user_id
    batch.updated_at = utcnow()
    db.flush()
    if totals(items_of(db, batch.id))[0] == 0:
        raise bad_request("Der Stapel wäre leer. Bitte stattdessen den Stapel verwerfen.")
    audit.record(db, "finance.debit_item_removed", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details={"invoice_id": str(item.invoice_id)})  # fmt: skip


def cancel_batch(db: Session, batch: DirectDebitBatch, version: int, reason: str, actor: Actor) -> None:
    _check_version(batch, version)
    if batch.status not in ("prepared", "approved"):
        raise bad_request(
            "Ein exportierter Stapel lässt sich nicht mehr verwerfen. Nicht eingelöste Lastschriften bitte als "
            "Rücklastschrift erfassen."
        )
    text = (reason or "").strip()
    if len(text) < 3:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    for item in items_of(db, batch.id):
        if item.status == "pending":
            item.status = "cancelled"
    batch.status, batch.cancelled_at, batch.cancelled_by, batch.cancel_reason = (
        "cancelled", utcnow(), actor.user_id, text[:500]
    )  # fmt: skip
    db.flush()
    audit.record(db, "finance.debit_batch_cancelled", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details={"reason": text[:500]})  # fmt: skip


def _recheck(db: Session, batch: DirectDebitBatch) -> None:
    """Vor Freigabe und Export: Rechnungen noch offen, Mandate noch nutzbar, Einzugstag noch möglich."""
    _check_collection_date(batch.collection_date)
    problems = []
    items = [i for i in items_of(db, batch.id) if i.status == "pending"]
    sums = finance.receivable_sums(db, [i.invoice_id for i in items])
    for item in items:
        inv = db.get(Invoice, item.invoice_id)
        m = db.get(SepaMandate, item.mandate_id)
        assert inv is not None and m is not None
        if inv.status != "finalized":
            problems.append(f"{inv.number}: Rechnung ist storniert.")
        elif sums[inv.id].open_amount(inv.total) < item.amount:
            problems.append(f"{inv.number}: Der offene Betrag ist kleiner als der Lastschriftbetrag.")
        elif p := mandates.usable_problem(db, m, batch.collection_date):
            problems.append(f"{inv.number}: {p}")
    if problems:
        raise bad_request(
            "Bitte die betroffenen Positionen entfernen: " + " ".join(problems[:5]), code="not_collectible"
        )


def approve(db: Session, batch: DirectDebitBatch, version: int, actor: Actor) -> None:
    _check_version(batch, version)
    if batch.status != "prepared":
        raise bad_request("Freigeben lässt sich nur ein vorbereiteter Stapel.")
    if get_settings(db).debit_four_eyes and actor.user_id in {batch.created_by, batch.prepared_by}:
        raise bad_request(FOUR_EYES_MESSAGE, code="four_eyes")
    _recheck(db, batch)
    batch.status, batch.approved_at, batch.approved_by = "approved", utcnow(), actor.user_id
    db.flush()
    audit.record(db, "finance.debit_batch_approved", actor, object_type="direct_debit_batch", object_id=batch.id)


def approval_blocked(db: Session, batch: DirectDebitBatch, user_id: uuid.UUID | None) -> bool:
    return get_settings(db).debit_four_eyes and user_id is not None and user_id in {batch.created_by, batch.prepared_by}


def _amendment(db: Session, m: SepaMandate, current_iban: str, creditor_id: str) -> pain008.Amendment | None:
    original = mandates.original_iban(m) if m.amendment_pending else None
    if original and sepa.normalize(original) == sepa.normalize(current_iban):
        original = None
    original_cid = m.creditor_id if sepa.normalize(m.creditor_id) != creditor_id else None
    if not original and not original_cid:
        return None
    # Anderes Institut: Kennzeichen SMNDA statt der ursprünglichen IBAN (DK-Datenformat)
    new_agent = bool(original) and sepa.normalize(original or "")[4:12] != sepa.normalize(current_iban)[4:12]
    return pain008.Amendment(
        original_iban=None if new_agent else original, new_debtor_agent=new_agent, original_creditor_id=original_cid
    )


def export(db: Session, batch: DirectDebitBatch, version: int, actor: Actor) -> None:
    """Datei pain.008.001.08 erzeugen, prüfen, verschlüsselt ablegen; Mandate als genutzt kennzeichnen."""
    _check_version(batch, version)
    if batch.status != "approved":
        raise bad_request("Exportieren lässt sich nur ein freigegebener Stapel.")
    _recheck(db, batch)
    org = get_organization(db)
    creditor_id = _creditor_id(db)
    acc = _creditor_account(db, batch.creditor_account_id)
    now = utcnow()
    message_id = f"VAM{batch.collection_date:%Y%m%d}{batch.id.hex[-12:].upper()}"
    debits = []
    items = [i for i in items_of(db, batch.id) if i.status == "pending"]
    used: list[SepaMandate] = []
    for item in items:
        m = db.get(SepaMandate, item.mandate_id)
        account = db.get(MemberBankAccount, m.bank_account_id) if m else None
        assert m is not None and account is not None
        iban = sepa.normalize(banksvc.reveal(account))
        debits.append(
            pain008.Debit(
                end_to_end_id=item.end_to_end_id,
                amount=item.amount,
                mandate_id=m.reference,
                signed_on=m.signed_on,
                debtor_name=item.debtor_name,
                debtor_iban=iban,
                debtor_bic=account.bic,
                remittance=item.remittance,
                sequence="OOFF" if m.mandate_type == "one_off" else "RCUR",
                amendment=_amendment(db, m, iban, creditor_id),
            )
        )
        used.append(m)
    doc = pain008.Pain008(
        message_id=message_id,
        created=now,
        collection_date=batch.collection_date,
        creditor=pain008.Creditor(
            name=acc.holder or org.bank_account_holder or org.name,
            iban=sepa.normalize(acc.iban or ""),
            bic=acc.bic,
            creditor_id=creditor_id,
        ),  # fmt: skip
        debits=debits,
    )
    try:
        data = pain008.build(doc)
    except pain008.Pain008Error as exc:
        raise bad_request(str(exc), code="pain008_invalid") from exc
    count, total = len(debits), doc.control_sum
    batch.message_id, batch.control_sum, batch.transaction_count = message_id, total, count
    batch.file_name = f"Lastschrift_{batch.collection_date:%Y-%m-%d}_{message_id}.xml"
    batch.file_sha256 = hashlib.sha256(data).hexdigest()
    batch.file_encrypted = crypto.encrypt_secret(data.decode("utf-8"), _ctx(batch.id))
    batch.status, batch.exported_at, batch.exported_by = "exported", now, actor.user_id
    for m in used:
        m.use_count += 1
        m.last_used_on = max(m.last_used_on or batch.collection_date, batch.collection_date)
        m.amendment_pending, m.original_iban_encrypted, m.original_creditor_id = False, None, None
        m.creditor_id = creditor_id
    db.flush()
    details = {"message_id": message_id, "count": count, "sum": str(total), "sha256": batch.file_sha256}
    audit.record(db, "finance.debit_batch_exported", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details=details)  # fmt: skip


def file_of(db: Session, batch: DirectDebitBatch, actor: Actor) -> bytes:
    if batch.purged_at is not None:
        raise bad_request("Die Datei dieses Stapels wurde nach dem Löschkonzept gelöscht.")
    if batch.file_encrypted is None:
        raise bad_request("Für diesen Stapel gibt es noch keine Datei.")
    data = crypto.decrypt_secret(batch.file_encrypted, _ctx(batch.id)).encode("utf-8")
    if hashlib.sha256(data).hexdigest() != batch.file_sha256:
        raise bad_request("Die gespeicherte Datei stimmt nicht mit ihrer Prüfsumme überein.")
    audit.record(db, "finance.debit_file_downloaded", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details={"sha256": batch.file_sha256})  # fmt: skip
    return data


# ---------------------------------------------------------------------------------- Gutschrift und Rückgabe


def _open_credit(db: Session, tx_id: uuid.UUID, account_id: uuid.UUID) -> tuple[AccountTransaction, Decimal]:
    tx = finance._lock_transaction(db, tx_id)
    if tx.account_id != account_id:
        raise bad_request("Die Gutschrift muss auf dem Konto des Stapels gebucht sein.")
    if tx.amount <= 0 or tx.reverses_id is not None or finance.reversal_of(db, tx.id) is not None:
        raise bad_request("Zuordnen lassen sich nur Zahlungseingänge, die nicht storniert sind.")
    return tx, _money(tx.amount - finance.allocated_sum(db, tx.id))


def _pay_item(db: Session, item: DirectDebitItem, tx: AccountTransaction, actor: Actor) -> None:
    alloc = finance.allocate(
        db,
        finance.AllocationIn(
            transaction_id=tx.id,
            invoice_id=item.invoice_id,
            amount=item.amount,
            note=f"Lastschrift {item.end_to_end_id}",
        ),  # fmt: skip
        actor,
    )
    item.status, item.credit_transaction_id, item.allocation_id = "paid", tx.id, alloc.id


def _maybe_booked(db: Session, batch: DirectDebitBatch) -> None:
    if all(i.status != "pending" for i in items_of(db, batch.id)) and batch.status == "exported":
        batch.status, batch.booked_at = "booked", utcnow()


def book_collective(db: Session, batch: DirectDebitBatch, version: int, tx_id: uuid.UUID, actor: Actor) -> None:
    """Sammelgutschrift zuordnen: alle offenen Positionen aus einem Umsatz bezahlen."""
    _check_version(batch, version)
    if batch.status != "exported":
        raise bad_request("Gutschriften lassen sich nur einem exportierten Stapel zuordnen.")
    tx, rest = _open_credit(db, tx_id, batch.creditor_account_id)
    pending = [i for i in items_of(db, batch.id) if i.status == "pending"]
    need = _money(sum((i.amount for i in pending), Decimal("0")))
    if not pending:
        raise bad_request("Im Stapel gibt es keine offene Position.")
    if rest < need:
        raise bad_request(
            f"Der nicht zugeordnete Rest der Gutschrift ({rest:.2f} €) reicht für die offenen Positionen "
            f"({need:.2f} €) nicht aus. Bereits zurückgegebene Lastschriften bitte zuerst als Rücklastschrift erfassen."
        )
    for item in pending:
        _pay_item(db, item, tx, actor)
    batch.settlement_transaction_id = tx.id
    _maybe_booked(db, batch)
    db.flush()
    audit.record(db, "finance.debit_batch_booked", actor, object_type="direct_debit_batch", object_id=batch.id,
                 details={"transaction_id": str(tx.id), "count": len(pending), "sum": str(need)})  # fmt: skip


def match_single_credits(db: Session, batch: DirectDebitBatch, version: int, actor: Actor) -> int:
    """Einzelgutschriften über die Ende-zu-Ende-Referenz aus dem Kontoauszug zuordnen (nur eindeutige Treffer)."""
    _check_version(batch, version)
    if batch.status != "exported":
        raise bad_request("Gutschriften lassen sich nur einem exportierten Stapel zuordnen.")
    matched = 0
    for item in [i for i in items_of(db, batch.id) if i.status == "pending"]:
        txs = list(
            db.scalars(
                select(AccountTransaction).where(
                    AccountTransaction.account_id == batch.creditor_account_id,
                    AccountTransaction.end_to_end_id == item.end_to_end_id,
                    AccountTransaction.amount == item.amount,
                    AccountTransaction.reverses_id.is_(None),
                )
            )
        )
        if len(txs) != 1:
            continue
        tx, rest = _open_credit(db, txs[0].id, batch.creditor_account_id)
        if rest < item.amount:
            continue
        _pay_item(db, item, tx, actor)
        matched += 1
    _maybe_booked(db, batch)
    db.flush()
    if matched:
        audit.record(db, "finance.debit_items_matched", actor, object_type="direct_debit_batch", object_id=batch.id,
                     details={"count": matched})  # fmt: skip
    return matched


class ReturnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    reason_code: str | None = Field(default=None, max_length=4)
    note: str | None = Field(default=None, max_length=500)
    #: Rückbuchung aus dem Kontoauszug (negativer Umsatz), wird mit der Gutschrift verrechnet
    return_transaction_id: uuid.UUID | None = None


def return_item(db: Session, batch: DirectDebitBatch, item_id: uuid.UUID, body: ReturnIn, actor: Actor) -> None:
    """Rücklastschrift (F-8): Zuordnung lösen, Forderung wieder offen, keine Gebühren für das Mitglied."""
    _check_version(batch, body.version)
    if batch.status not in ("exported", "booked"):
        raise bad_request("Rücklastschriften gibt es nur bei exportierten Stapeln.")
    item = db.scalar(select(DirectDebitItem).where(DirectDebitItem.id == item_id).with_for_update())
    if item is None or item.batch_id != batch.id:
        raise not_found()
    if item.status not in ("pending", "paid"):
        raise bad_request("Diese Position ist bereits zurückgegeben oder verworfen.")
    code = (body.reason_code or "").strip().upper() or None
    if code and not re.fullmatch(r"[A-Z0-9]{4}", code):
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"reason_code": "Vier Zeichen, z. B. MD06"})
    note = (body.note or "").strip() or None
    if not code and not note:
        raise bad_request("Bitte einen Rückgabegrund oder eine Notiz angeben.", {"reason_code": "Pflichtfeld"})
    if body.return_transaction_id is not None:
        if item.status != "paid" or item.credit_transaction_id is None:
            raise bad_request("Eine Rückbuchung lässt sich nur verrechnen, wenn die Gutschrift zugeordnet ist.")
        ret = finance._lock_transaction(db, body.return_transaction_id)
        if ret.account_id != batch.creditor_account_id or ret.amount >= 0 or ret.reverses_id is not None:
            raise bad_request("Die Rückbuchung muss eine Belastung auf dem Konto des Stapels sein.")
        if -ret.amount < item.amount:
            raise bad_request("Die Rückbuchung ist kleiner als der Lastschriftbetrag.")
        if db.scalar(select(TransactionOffset.id).where(TransactionOffset.debit_transaction_id == ret.id)):
            raise bad_request("Diese Rückbuchung ist bereits verrechnet.")
        if finance.transfer_of(db, ret.id) is not None:
            raise bad_request("Diese Belastung ist als Umbuchung zwischen Vereinskonten verknüpft.")
        item.return_transaction_id = ret.id
    reason = f"Rücklastschrift {code or ''} {note or ''}".strip()
    if item.status == "paid" and item.allocation_id is not None:
        finance.release_allocation(db, item.allocation_id, reason, actor, return_debit=True)
        if item.return_transaction_id is not None and item.credit_transaction_id is not None:
            db.add(
                TransactionOffset(
                    credit_transaction_id=item.credit_transaction_id, debit_transaction_id=item.return_transaction_id,
                    amount=item.amount, item_id=item.id, created_by=actor.user_id,
                )
            )  # fmt: skip
    item.status, item.returned_at, item.returned_by = "returned", utcnow(), actor.user_id
    item.return_reason_code, item.return_note = code, note
    _maybe_booked(db, batch)
    db.flush()
    audit.record(db, "finance.debit_returned", actor, object_type="invoice", object_id=item.invoice_id,
                 details={"batch_id": str(batch.id), "reason_code": code, "amount": str(item.amount)})  # fmt: skip
