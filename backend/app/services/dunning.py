"""Mahnwesen und Stundung (Phase 0.7.1, V-B-07, Entscheidungen C-1 bis C-8 vom 29.12.2026).

Ablauf: Die Vorschlagsliste wird bei jedem Abruf neu berechnet (``overview``). Aus ausgewählten Vorschlägen entstehen
Entwürfe je Zahler (``create_drafts``, Recht ``billing.prepare``). Die Freigabe (``release``, ``billing.approve``,
Vier-Augen-Schalter B-11) prüft jede Rechnung erneut, vergibt die Nummer, setzt Datum und Frist, speichert
Momentaufnahmen und das PDF und legt bei einer Mahngebühr einen Rechnungsentwurf über den Erlös an (C-2). Versendet
wird per E-Mail, sonst über die Druckliste (``send``, ``invoices.send``). Nichts geschieht automatisch.

Stundung (C-5) je Rechnung mit Datum und Grund (``receivables.manage``); eine neue Stundung ersetzt die bisherige.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pypdf import PdfReader, PdfWriter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today, to_berlin, utcnow
from app.domain import dunning as dom
from app.models import (
    BankSyncRun,
    Contact,
    DirectDebitItem,
    DunningDelivery,
    DunningItem,
    DunningLetter,
    EmailMessage,
    FinanceAccount,
    Invoice,
    InvoiceDeferral,
    RevenueItem,
    Setting,
    StatementImport,
)
from app.services import (
    audit,
    billing,
    delivery,
    document_pdf,
    finance,
    notifications,
    outbox,
    payment_matching,
    revenues,
    smtp,
)
from app.services.audit import Actor
from app.services.documents import allocate_number, format_date, format_euro
from app.services.letterhead import layout_snapshot
from app.services.organization import get_organization

SETTINGS_KEY = "dunning"
ZERO = Decimal("0.00")
TEMPLATE_KEY = "mahnung_versand"
FOUR_EYES_MESSAGE = (
    "Vier-Augen-Prinzip: Sie haben diesen Entwurf erzeugt. Die Freigabe muss eine andere Person erteilen."
)
STATUS_LABELS = {"draft": "Entwurf", "released": "freigegeben", "discarded": "verworfen"}
DELIVERY_LABELS = {
    "queued": "per E-Mail versendet",
    "print_open": "auf der Druckliste",
    "printed": "gedruckt und versendet",
    "withdrawn": "zurückgenommen",
}


def _money(v: Decimal) -> Decimal:
    return v.quantize(dom.CENT)


def _reason(value: str) -> str:
    v = " ".join((value or "").split())
    if not v:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    return v[:500]


# ------------------------------------------------------------------------------------------------ Einstellungen


class LevelText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class DunningSettings(BaseModel):
    #: Wartezeit je Stufe in Tagen (C-1): Erinnerung nach Fälligkeit, 1. und 2. Mahnung nach dem letzten Schreiben
    waits: list[int] = Field(default_factory=lambda: [14, 14, 14], min_length=3, max_length=3)
    #: neue Zahlungsfrist je Schreiben in Tagen (C-1)
    deadline_days: int = Field(default=14, ge=1, le=90)
    #: Mindestbetrag je Zahler (C-8)
    min_amount: Decimal = Field(default=Decimal("1.00"), ge=0, le=Decimal("100000"))
    #: Mahngebühr je Stufe (C-2); 0 = keine
    fees: list[Decimal] = Field(default_factory=lambda: [ZERO, ZERO, ZERO], min_length=3, max_length=3)
    #: Erlös für die Mahngebühr (Pflicht, sobald eine Gebühr hinterlegt ist)
    fee_revenue_item_id: uuid.UUID | None = None
    texts: list[LevelText] = Field(
        default_factory=lambda: [LevelText(**dom.DEFAULT_TEXTS[i]) for i in (1, 2, 3)], min_length=3, max_length=3
    )
    closing: str = Field(default=dom.DEFAULT_CLOSING, max_length=2000)

    @field_validator("waits")
    @classmethod
    def _waits(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 365 for d in v):
            raise ValueError("Bitte je Stufe 0 bis 365 Tage angeben.")
        return v

    @field_validator("fees")
    @classmethod
    def _fees(cls, v: list[Decimal]) -> list[Decimal]:
        if any(f < 0 or f > Decimal("1000") or f != f.quantize(dom.CENT) for f in v):
            raise ValueError("Bitte Beträge von 0 bis 1.000 € mit höchstens zwei Nachkommastellen angeben.")
        return [_money(f) for f in v]

    @field_validator("min_amount")
    @classmethod
    def _min(cls, v: Decimal) -> Decimal:
        if v != v.quantize(dom.CENT):
            raise ValueError("Bitte höchstens zwei Nachkommastellen angeben.")
        return _money(v)

    @property
    def timing(self) -> dom.Timing:
        return dom.Timing((self.waits[0], self.waits[1], self.waits[2]), self.deadline_days)

    def fee(self, level: int) -> Decimal:
        return self.fees[level - 1]

    def text(self, level: int) -> LevelText:
        return self.texts[level - 1]


class DunningSettingsIn(DunningSettings):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_settings(db: Session) -> DunningSettings:
    row = db.get(Setting, SETTINGS_KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return DunningSettings.model_validate({k: v for k, v in data.items() if k in DunningSettings.model_fields})


def settings_version(db: Session) -> int:
    row = db.get(Setting, SETTINGS_KEY)
    return row.version if row else 0


def save_settings(db: Session, body: DunningSettingsIn, actor: Actor) -> None:
    row = db.get(Setting, SETTINGS_KEY)
    if (row.version if row else 0) != body.version:
        raise conflict()
    errors: dict[str, str] = {}
    for i, t in enumerate(body.texts):
        for f in ("subject", "body"):
            if problems := dom.text_problems(getattr(t, f)):
                errors[f"texts.{i}.{f}"] = "; ".join(problems)
    if problems := dom.text_problems(body.closing):
        errors["closing"] = "; ".join(problems)
    if any(f > 0 for f in body.fees):
        item = db.get(RevenueItem, body.fee_revenue_item_id) if body.fee_revenue_item_id else None
        if item is None or not item.active:
            errors["fee_revenue_item_id"] = "Für eine Mahngebühr bitte einen aktiven Erlös wählen."
    if errors:
        raise bad_request("Bitte die markierten Angaben prüfen.", errors)
    new = DunningSettings.model_validate(body.model_dump(exclude={"version"}))
    value = new.model_dump(mode="json")
    if row is None:
        db.add(Setting(key=SETTINGS_KEY, value=value, updated_by=actor.user_id))
    else:
        row.value, row.updated_by = value, actor.user_id
    db.flush()
    audit.record(
        db,
        "dunning.settings_changed",
        actor,
        details={
            "waits": new.waits,
            "deadline_days": new.deadline_days,
            "min_amount": f"{new.min_amount:.2f}",
            "fees": [f"{f:.2f}" for f in new.fees],
        },
    )


# ------------------------------------------------------------------------------------------------ Stundung


class DeferralIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    until: date
    reason: str = Field(min_length=1, max_length=500)


def active_deferrals(db: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, InvoiceDeferral]:
    if not invoice_ids:
        return {}
    rows = db.scalars(
        select(InvoiceDeferral).where(InvoiceDeferral.invoice_id.in_(invoice_ids), InvoiceDeferral.revoked_at.is_(None))
    )
    return {d.invoice_id: d for d in rows}


def defer(db: Session, invoice_id: uuid.UUID, body: DeferralIn, actor: Actor) -> InvoiceDeferral:
    inv = finance._lock_receivable(db, invoice_id)
    reason = _reason(body.reason)
    today = berlin_today()
    if body.until < today:
        raise bad_request("Die Stundung muss heute oder später enden.", {"until": "Datum in der Vergangenheit"})
    if body.until > today + timedelta(days=3 * 366):
        raise bad_request("Eine Stundung reicht höchstens drei Jahre.", {"until": "zu weit in der Zukunft"})
    sums = finance.receivable_sums(db, [inv.id])[inv.id]
    if sums.open_amount(inv.total) <= 0:
        raise bad_request("Die Rechnung ist bereits ausgeglichen.")
    previous = active_deferrals(db, [inv.id]).get(inv.id)
    if previous is not None:
        previous.revoked_at, previous.revoked_by = utcnow(), actor.user_id
        previous.revoke_reason = f"ersetzt durch Stundung bis {format_date(body.until)}"
        db.flush()
    d = InvoiceDeferral(invoice_id=inv.id, until=body.until, reason=reason, created_by=actor.user_id)
    db.add(d)
    db.flush()
    audit.record(
        db,
        "receivables.deferred",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"number": inv.number, "until": body.until.isoformat(), "replaced": previous is not None},
    )
    return d


def revoke_deferral(db: Session, deferral_id: uuid.UUID, reason: str, actor: Actor) -> InvoiceDeferral:
    d = db.scalar(select(InvoiceDeferral).where(InvoiceDeferral.id == deferral_id).with_for_update())
    if d is None:
        raise not_found()
    if d.revoked_at is not None:
        raise bad_request("Die Stundung ist bereits aufgehoben.")
    d.revoked_at, d.revoked_by, d.revoke_reason = utcnow(), actor.user_id, _reason(reason)
    db.flush()
    inv = db.get(Invoice, d.invoice_id)
    audit.record(
        db,
        "receivables.deferral_revoked",
        actor,
        object_type="invoice",
        object_id=d.invoice_id,
        details={"number": inv.number if inv else None, "until": d.until.isoformat()},
    )
    return d


def deferral_history(db: Session, invoice_id: uuid.UUID) -> list[InvoiceDeferral]:
    return list(
        db.scalars(
            select(InvoiceDeferral).where(InvoiceDeferral.invoice_id == invoice_id).order_by(InvoiceDeferral.created_at)
        )
    )


# ------------------------------------------------------------------------------------------------ Stand je Rechnung


@dataclass
class LevelInfo:
    level: int
    last_letter_date: date | None
    last_deadline: date | None
    last_number: str | None


def levels_of(db: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, LevelInfo]:
    """Höchste Stufe und letztes freigegebenes Schreiben je Rechnung."""
    out: dict[uuid.UUID, LevelInfo] = {}
    if not invoice_ids:
        return out
    rows = db.execute(
        select(DunningItem.invoice_id, DunningItem.level, DunningLetter.letter_date, DunningLetter.deadline,
               DunningLetter.number)
        .join(DunningLetter, DunningLetter.id == DunningItem.letter_id)
        .where(DunningItem.invoice_id.in_(invoice_ids), DunningLetter.status == "released")
        .order_by(DunningLetter.letter_date, DunningLetter.number)
    )  # fmt: skip
    for inv_id, level, letter_date, deadline, number in rows:
        cur = out.get(inv_id)
        out[inv_id] = LevelInfo(max(level, cur.level if cur else 0), letter_date, deadline, number)
    return out


def _draft_invoice_ids(db: Session, except_letter: uuid.UUID | None = None) -> set[uuid.UUID]:
    q = (
        select(DunningItem.invoice_id)
        .join(DunningLetter, DunningLetter.id == DunningItem.letter_id)
        .where(DunningLetter.status == "draft")
    )
    if except_letter is not None:
        q = q.where(DunningLetter.id != except_letter)
    return set(db.scalars(q))


def _suggested_invoice_ids(db: Session) -> set[uuid.UUID]:
    """Rechnungen, für die ein Zuordnungsvorschlag besteht (C-4) – ein Zahlungseingang könnte schon da sein."""
    ctx = payment_matching.compute(db)
    return {inv_id for r in ctx.results for s in r.suggestions for inv_id, _ in s.allocations}


def states(db: Session, today: date, *, except_letter: uuid.UUID | None = None) -> dict[uuid.UUID, dom.InvoiceState]:
    """Mahnrelevanter Stand aller festgeschriebenen Rechnungen mit offenem Betrag."""
    open_sql, _ = finance._open_amount_sql()
    rows = db.execute(
        select(Invoice, open_sql).where(
            Invoice.status == finance.RECEIVABLE_STATUS,
            Invoice.number.is_not(None),
            Invoice.total > 0,
            open_sql > 0,
        )
    ).all()
    if not rows:
        return {}
    ids = [inv.id for inv, _ in rows]
    levels = levels_of(db, ids)
    deferrals = active_deferrals(db, ids)
    drafts = _draft_invoice_ids(db, except_letter)
    suggested = _suggested_invoice_ids(db)
    pending = set(
        db.scalars(
            select(DirectDebitItem.invoice_id).where(
                DirectDebitItem.invoice_id.in_(ids), DirectDebitItem.status == "pending"
            )
        )
    )
    returned: dict[uuid.UUID, date] = {}
    for inv_id, at in db.execute(
        select(DirectDebitItem.invoice_id, func.max(DirectDebitItem.returned_at))
        .where(DirectDebitItem.invoice_id.in_(ids), DirectDebitItem.status == "returned")
        .group_by(DirectDebitItem.invoice_id)
    ):
        if at is not None:
            returned[inv_id] = to_berlin(at).date()
    payer_ids = {inv.recipient_contact_id for inv, _ in rows}
    unavailable = set(
        db.scalars(
            select(Contact.id).where(
                Contact.id.in_(payer_ids), (Contact.archived_at.is_not(None)) | (Contact.anonymized_at.is_not(None))
            )
        )
    )
    out: dict[uuid.UUID, dom.InvoiceState] = {}
    for inv, open_amount in rows:
        lv = levels.get(inv.id)
        d = deferrals.get(inv.id)
        assert inv.number is not None and inv.issue_date is not None
        out[inv.id] = dom.InvoiceState(
            id=inv.id,
            number=inv.number,
            payer_id=inv.recipient_contact_id,
            invoice_date=inv.issue_date,
            total=inv.total,
            open_amount=_money(Decimal(open_amount)),
            due_date=inv.due_date,
            level=lv.level if lv else 0,
            last_letter_date=lv.last_letter_date if lv else None,
            last_deadline=lv.last_deadline if lv else None,
            deferred_until=d.until if d else None,
            debit_collectable=(inv.text_snapshot or {}).get("payment_method") == "direct_debit",
            returned_on=returned.get(inv.id),
            in_open_batch=inv.id in pending,
            has_suggestion=inv.id in suggested,
            in_draft=inv.id in drafts,
            payer_unavailable=inv.recipient_contact_id in unavailable,
        )
    return out


# ------------------------------------------------------------------------------------------------ Aktualität


@dataclass
class Freshness:
    has_bank_accounts: bool
    last_at: datetime | None
    stale: bool


def freshness(db: Session) -> Freshness:
    """Wie aktuell die Bankumsätze sind (C-4): letzter übernommener Kontoauszug-Import oder Bankabruf."""
    has_bank = bool(
        db.scalar(
            select(func.count()).select_from(FinanceAccount).where(FinanceAccount.kind == "bank", FinanceAccount.active)
        )
    )
    imported = db.scalar(select(func.max(StatementImport.applied_at)).where(StatementImport.status == "applied"))
    synced = db.scalar(select(func.max(BankSyncRun.finished_at)).where(BankSyncRun.state == "completed"))
    last = max((x for x in (imported, synced) if x is not None), default=None)
    stale = has_bank and (last is None or utcnow() - last > timedelta(days=dom.STALE_DAYS))
    return Freshness(has_bank, last, stale)


# ------------------------------------------------------------------------------------------------ Übersicht


@dataclass
class Overview:
    ready: list[dom.Proposal]
    small: list[dom.Proposal]
    #: überfällige Rechnungen, die heute aus einem Sperrgrund nicht gemahnt werden
    held: list[dom.Assessment]
    contacts: dict[uuid.UUID, Contact]
    freshness: Freshness
    settings: DunningSettings


def overview(db: Session, today: date | None = None) -> Overview:
    today = today or berlin_today()
    cfg = get_settings(db)
    st = states(db, today)
    assessments = [dom.assess(s, today, cfg.timing) for s in st.values()]
    ready, small = dom.proposals(assessments, cfg.min_amount)
    in_proposals = {a.invoice.id for p in ready + small for a in p.due + p.held}
    held = [
        a
        for a in assessments
        if a.blocked is not None
        and a.invoice.id not in in_proposals
        and a.invoice.due_date is not None
        and a.invoice.due_date < today
    ]
    held.sort(key=lambda a: (a.invoice.due_date or today, a.invoice.number))
    payer_ids = {p.payer_id for p in ready + small} | {a.invoice.payer_id for a in held}
    contacts = {c.id: c for c in db.scalars(select(Contact).where(Contact.id.in_(payer_ids)))} if payer_ids else {}
    return Overview(ready, small, held, contacts, freshness(db), cfg)


def notify_proposals(db: Session, today: date | None = None) -> int:
    """Hinweis „Mahnvorschläge liegen vor“ an alle mit ``billing.prepare``, höchstens einmal je Tag (NB-1)."""
    today = today or berlin_today()
    count = len(overview(db, today).ready)
    if count:
        users = [u.id for u in notifications.users_with_permission(db, "billing.prepare")]
        notifications.notify(
            db,
            users,
            type="dunning.proposals",
            text=f"{count} Mahnvorschläge liegen vor und können als Entwurf angelegt werden.",
            dedup_key=f"dunning.proposals:{today.isoformat()}",
            link="/abrechnung/mahnungen",
        )
    return count


# ------------------------------------------------------------------------------------------------ Entwürfe


class DraftsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payer_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    #: trotz älterem Kontoauszug mahnen (C-4)
    confirm_stale: bool = False


def create_drafts(db: Session, body: DraftsIn, actor: Actor) -> list[DunningLetter]:
    if len(set(body.payer_ids)) != len(body.payer_ids):
        raise bad_request("Jeder Zahler lässt sich nur einmal wählen.")
    # Rechnungen der gewählten Zahler sperren, damit parallel kein zweiter Entwurf entsteht
    db.execute(
        select(Invoice.id)
        .where(Invoice.recipient_contact_id.in_(body.payer_ids), Invoice.status == finance.RECEIVABLE_STATUS)
        .with_for_update()
    )
    ov = overview(db)
    if ov.freshness.stale and not body.confirm_stale:
        raise bad_request(
            "Der letzte Kontoauszug ist älter als 7 Tage. Bitte zuerst die Umsätze aktualisieren oder ausdrücklich "
            "bestätigen, dass trotzdem gemahnt wird.",
            code="stale",
        )
    by_payer = {p.payer_id: p for p in ov.ready}
    missing = [pid for pid in body.payer_ids if pid not in by_payer]
    if missing:
        raise bad_request(
            "Für mindestens einen Zahler gibt es keinen Vorschlag mehr (z. B. weil inzwischen gezahlt oder schon ein "
            "Entwurf angelegt wurde). Bitte die Liste neu laden."
        )
    letters = []
    for pid in body.payer_ids:
        p = by_payer[pid]
        letter = DunningLetter(
            contact_id=pid,
            level=p.level,
            status="draft",
            total=p.total,
            fee=ov.settings.fee(p.level),
            stale_confirmed=ov.freshness.stale,
            created_by=actor.user_id,
        )
        db.add(letter)
        db.flush()
        for pos, a in enumerate(p.due, start=1):
            inv = a.invoice
            assert a.next_level is not None and a.anchor is not None
            db.add(
                DunningItem(
                    letter_id=letter.id,
                    invoice_id=inv.id,
                    position=pos,
                    level=a.next_level,
                    invoice_number=inv.number,
                    invoice_date=inv.invoice_date,
                    due_date=inv.due_date or a.anchor,
                    total=inv.total,
                    open_amount=inv.open_amount,
                )
            )
        db.flush()
        audit.record(
            db,
            "dunning.drafted",
            actor,
            object_type="dunning_letter",
            object_id=letter.id,
            details={"level": p.level, "total": f"{p.total:.2f}", "invoices": [a.invoice.number for a in p.due],
                     "stale_confirmed": ov.freshness.stale},
        )  # fmt: skip
        letters.append(letter)
    notifications.notify_approval(
        db,
        creator=actor.user_id,
        text=f"{len(letters)} Mahnungsentwürfe warten auf Ihre Freigabe.",
        dedup_key=f"approval.dunning:{letters[0].id}",
        link="/abrechnung/mahnungen",
    )
    return letters


def get_letter(db: Session, letter_id: uuid.UUID, *, lock: bool = False) -> DunningLetter:
    stmt = select(DunningLetter).where(DunningLetter.id == letter_id)
    letter = db.scalar(stmt.with_for_update() if lock else stmt)
    if letter is None:
        raise not_found()
    return letter


def items_of(db: Session, letter_id: uuid.UUID) -> list[DunningItem]:
    return list(
        db.scalars(select(DunningItem).where(DunningItem.letter_id == letter_id).order_by(DunningItem.position))
    )


def _check_version(letter: DunningLetter, version: int) -> None:
    if letter.version != version:
        raise conflict()


def list_letters(
    db: Session,
    status: Literal["draft", "released", "discarded", "all"] = "draft",
    contact_id: uuid.UUID | None = None,
    limit: int = 200,
) -> list[DunningLetter]:
    q = select(DunningLetter)
    if status != "all":
        q = q.where(DunningLetter.status == status)
    if contact_id is not None:
        q = q.where(DunningLetter.contact_id == contact_id)
    order = DunningLetter.created_at.desc() if status != "released" else DunningLetter.released_at.desc()
    return list(db.scalars(q.order_by(order).limit(limit)))


def discard(db: Session, letter: DunningLetter, version: int, reason: str, actor: Actor) -> None:
    _check_version(letter, version)
    if letter.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich verwerfen.")
    letter.status, letter.discarded_at, letter.discarded_by = "discarded", utcnow(), actor.user_id
    letter.discard_reason = _reason(reason)
    db.flush()
    audit.record(db, "dunning.discarded", actor, object_type="dunning_letter", object_id=letter.id,
                 details={"level": letter.level, "reason": letter.discard_reason})  # fmt: skip


def approval_blocked(db: Session, letter: DunningLetter, user_id: uuid.UUID | None) -> bool:
    return billing.get_settings(db).four_eyes and user_id is not None and letter.created_by == user_id


def _person_name(c: Contact) -> str:
    return " ".join(p for p in (c.first_name, c.last_name) if p) if c.kind == "person" else c.last_name


def _values(letter: DunningLetter, contact: Contact, org_name: str, deadline: date, fee: Decimal) -> dict[str, str]:
    return {
        "anrede": contact.salutation or "",
        "name": _person_name(contact),
        "mitgliedsnummer": contact.number or "",
        "summe": format_euro(letter.total),
        "frist": format_date(deadline),
        "stufe": dom.LEVEL_LABELS[letter.level],
        "vereinsname": org_name,
        "gebuehr": format_euro(fee) if fee > 0 else "",
    }


def _recheck(db: Session, letter: DunningLetter, today: date) -> list[DunningItem]:
    """Freigabe nur, wenn jede Rechnung noch genau so mahnfähig ist wie im Entwurf."""
    items = items_of(db, letter.id)
    db.execute(select(Invoice.id).where(Invoice.id.in_([i.invoice_id for i in items])).with_for_update())
    cfg = get_settings(db)
    st = states(db, today, except_letter=letter.id)
    for item in items:
        s = st.get(item.invoice_id)
        a = dom.assess(s, today, cfg.timing) if s is not None else None
        if (
            a is None
            or a.blocked is not None
            or a.next_level != item.level
            or s is None
            or s.open_amount != item.open_amount
        ):
            why = a.blocked if a is not None and a.blocked else "bezahlt, storniert oder geändert"
            raise bad_request(
                f"Rechnung {item.invoice_number}: {why}. Seit dem Entwurf hat sich etwas geändert; bitte den Entwurf "
                "verwerfen und neu erzeugen.",
                code="changed",
            )
    if freshness(db).stale and not letter.stale_confirmed:
        raise bad_request(
            "Der letzte Kontoauszug ist inzwischen älter als 7 Tage. Bitte den Entwurf verwerfen und nach dem "
            "Aktualisieren der Umsätze neu erzeugen.",
            code="stale",
        )
    return items


def _fee_invoice(db: Session, letter: DunningLetter, cfg: DunningSettings, actor: Actor) -> Invoice | None:
    if letter.fee <= 0:
        return None
    item = db.get(RevenueItem, cfg.fee_revenue_item_id) if cfg.fee_revenue_item_id else None
    if item is None or not item.active:
        raise bad_request(
            "Für die Mahngebühr ist kein aktiver Erlös hinterlegt (Finanzen → Mahnungen → Einstellungen)."
        )
    return revenues.create_draft(
        db,
        revenues.RevenueInvoiceIn(
            recipient_contact_id=letter.contact_id,
            service_start=letter.letter_date or berlin_today(),
            subject=f"Mahngebühr zur {dom.LEVEL_LABELS[letter.level]} {letter.number}",
            lines=[
                revenues.LineIn(
                    revenue_item_id=item.id,
                    unit_price=letter.fee,
                    label=f"Mahngebühr {dom.LEVEL_LABELS[letter.level]}",
                    detail=letter.number,
                )
            ],
        ),  # fmt: skip
        actor,
    )


def release(db: Session, letter: DunningLetter, version: int, actor: Actor) -> None:
    _check_version(letter, version)
    if letter.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich freigeben.")
    if approval_blocked(db, letter, actor.user_id):
        raise bad_request(FOUR_EYES_MESSAGE, code="four_eyes")
    today = berlin_today()
    _recheck(db, letter, today)
    cfg = get_settings(db)
    contact = db.get(Contact, letter.contact_id)
    assert contact is not None
    org = get_organization(db)
    number = allocate_number(db, "dunning", today)
    deadline = today + timedelta(days=cfg.deadline_days)
    values = _values(letter, contact, org.name, deadline, letter.fee)
    text = cfg.text(letter.level)
    letter.number, letter.letter_date, letter.deadline = number, today, deadline
    letter.payment_reference = (f"{number}, {contact.number}" if contact.number else number)[:140]
    letter.recipient_snapshot = billing._address(contact)
    letter.issuer_snapshot = {**billing.issuer_snapshot(org), "layout": layout_snapshot(db)}
    fee_note = ""
    if letter.fee > 0:
        fee_note = (
            f"Für diese {dom.LEVEL_LABELS[letter.level]} berechnen wir eine Mahngebühr von {format_euro(letter.fee)}; "
            "Sie erhalten dafür eine gesonderte Rechnung."
        )
    letter.text_snapshot = {
        "title": dom.LEVEL_LABELS[letter.level],
        "subject": dom.render(text.subject, values),
        "body": dom.render(text.body, values),
        "closing": dom.render(cfg.closing, values),
        "fee_note": fee_note,
    }
    fee_invoice = _fee_invoice(db, letter, cfg, actor)
    letter.fee_invoice_id = fee_invoice.id if fee_invoice else None
    pdf = render_pdf(db, letter)
    letter.pdf, letter.pdf_sha256 = pdf, hashlib.sha256(pdf).hexdigest()
    letter.status, letter.released_at, letter.released_by = "released", utcnow(), actor.user_id
    db.flush()
    audit.record(
        db,
        "dunning.released",
        actor,
        object_type="dunning_letter",
        object_id=letter.id,
        details={"number": number, "level": letter.level, "total": f"{letter.total:.2f}",
                 "deadline": deadline.isoformat(), "fee_invoice": str(fee_invoice.id) if fee_invoice else None},
    )  # fmt: skip


# ------------------------------------------------------------------------------------------------ PDF


def _document(
    db: Session, letter: DunningLetter, items: list[DunningItem]
) -> tuple[document_pdf.DocumentData, bytes | None]:
    """Druckdaten: freigegeben aus den Momentaufnahmen, als Entwurf (Vorschau) aus den aktuellen Daten."""
    if letter.status == "released":
        issuer, recipient, texts = (
            dict(letter.issuer_snapshot or {}),
            dict(letter.recipient_snapshot or {}),
            dict(letter.text_snapshot or {}),
        )  # noqa: E501
        number, letter_date, deadline = letter.number or "", letter.letter_date or berlin_today(), letter.deadline
        reference = letter.payment_reference or number
    else:
        cfg = get_settings(db)
        contact = db.get(Contact, letter.contact_id)
        assert contact is not None
        org = get_organization(db)
        letter_date = berlin_today()
        deadline = letter_date + timedelta(days=cfg.deadline_days)
        values = _values(letter, contact, org.name, deadline, letter.fee)
        issuer = {**billing.issuer_snapshot(org), "layout": layout_snapshot(db)}
        recipient = billing._address(contact)
        text = cfg.text(letter.level)
        texts = {
            "title": dom.LEVEL_LABELS[letter.level],
            "subject": dom.render(text.subject, values),
            "body": dom.render(text.body, values),
            "closing": dom.render(cfg.closing, values),
            "fee_note": f"Mahngebühr {format_euro(letter.fee)} (gesonderte Rechnung)" if letter.fee > 0 else "",
        }
        number, reference = "(Entwurf)", "Entwurf"
    layout, letterhead_id = document_pdf._layout_of(issuer.get("layout"))
    info = [("Nummer", number), ("Datum", format_date(letter_date))]
    if recipient.get("number"):
        info.append(("Mitgliedsnummer", str(recipient["number"])))
    if deadline:
        info.append(("Zahlungsfrist", format_date(deadline)))
    positions = [
        document_pdf.Position(
            f"Rechnung {i.invoice_number} vom {format_date(i.invoice_date)}",
            i.open_amount,
            f"fällig am {format_date(i.due_date)}; Rechnungsbetrag {format_euro(i.total)}"
            + (f"; offen {format_euro(i.open_amount)}" if i.open_amount != i.total else ""),
        )
        for i in items
    ]
    data = document_pdf.DocumentData(
        title=texts.get("title", dom.LEVEL_LABELS[letter.level]),
        number=number,
        issue_date=letter_date,
        recipient=recipient,
        issuer=issuer,
        layout=layout,
        info=info,
        subject=texts.get("subject", ""),
        intro=texts.get("body", ""),
        positions=positions,
        total_label="Offener Betrag",
        total=letter.total,
        payment_note=texts.get("fee_note", ""),
        transfer_reference=reference if issuer.get("iban") else None,
        due_date=deadline,
        closing=texts.get("closing", ""),
    )
    return data, document_pdf._letterhead_bytes(db, letterhead_id)


def render_pdf(db: Session, letter: DunningLetter) -> bytes:
    data, letterhead = _document(db, letter, items_of(db, letter.id))
    return document_pdf.render(data, letterhead)


def pdf_of(db: Session, letter: DunningLetter) -> bytes:
    """Archiviertes PDF eines freigegebenen Schreibens bzw. Vorschau eines Entwurfs."""
    if letter.status == "released":
        assert letter.pdf is not None
        if hashlib.sha256(letter.pdf).hexdigest() != letter.pdf_sha256:
            raise conflict("Das archivierte PDF ist beschädigt (Prüfsumme stimmt nicht).")
        return letter.pdf
    if letter.status == "discarded":
        raise bad_request("Verworfene Entwürfe haben kein PDF.")
    return render_pdf(db, letter)


def filename(letter: DunningLetter) -> str:
    base = letter.number or f"Entwurf-{dom.LEVEL_LABELS[letter.level]}"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") + ".pdf"


# ------------------------------------------------------------------------------------------------ Versand


def deliveries_of(db: Session, letter_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[DunningDelivery]]:
    out: dict[uuid.UUID, list[DunningDelivery]] = {i: [] for i in letter_ids}
    if letter_ids:
        for d in db.scalars(
            select(DunningDelivery).where(DunningDelivery.letter_id.in_(letter_ids)).order_by(DunningDelivery.sequence)
        ):
            out[d.letter_id].append(d)
    return out


def message_states(db: Session, deliveries: list[DunningDelivery]) -> dict[uuid.UUID, str]:
    ids = [d.email_message_id for d in deliveries if d.email_message_id]
    if not ids:
        return {}
    rows = db.execute(select(EmailMessage.id, EmailMessage.status).where(EmailMessage.id.in_(ids))).all()
    return {mid: status for mid, status in rows}


def send(
    db: Session, letter: DunningLetter, actor: Actor, *, channel: delivery.Channel | None = None, resend: bool = False
) -> DunningDelivery:
    db.execute(select(DunningLetter.id).where(DunningLetter.id == letter.id).with_for_update())
    if letter.status != "released":
        raise bad_request("Nur freigegebene Schreiben lassen sich versenden.", code="not_sendable")
    existing = deliveries_of(db, [letter.id])[letter.id]
    if any(d.status == "print_open" for d in existing):
        raise conflict("Das Schreiben steht noch auf der Druckliste.")
    if any(d.status != "withdrawn" for d in existing) and not resend:
        raise conflict("Das Schreiben wurde bereits versendet. Für einen weiteren Versand „Erneut versenden“ wählen.")
    contact = db.get(Contact, letter.contact_id)
    assert contact is not None
    route = delivery.route_for(contact, channel)
    if route.channel == "email" and not delivery.smtp_ready(db):
        raise bad_request(
            "Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail). Bitte zuerst einrichten oder den Postweg "
            "wählen.",
            code="smtp_not_ready",
        )
    d = DunningDelivery(
        letter_id=letter.id,
        sequence=(existing[-1].sequence + 1) if existing else 1,
        channel=route.channel,
        status="print_open",
        to_address=route.to_address,
        reason=route.reason,
        requested_by=actor.user_id,
    )
    db.add(d)
    db.flush()
    if route.channel == "email":
        assert route.to_address is not None
        texts = letter.text_snapshot or {}
        message_id = outbox.queue_mail(
            db,
            TEMPLATE_KEY,
            route.to_address,
            {
                "name": _person_name(contact),
                "dokument": texts.get("title") or dom.LEVEL_LABELS[letter.level],
                "mahnnummer": letter.number,
                "summe": format_euro(letter.total),
                "frist": format_date(letter.deadline) if letter.deadline else None,
            },
            ("dunning_letter", str(letter.id)),
            idempotency_key=f"dunning-delivery:{d.id}",
            created_by_user_id=actor.user_id,
            attachments=(smtp.Attachment(filename(letter), "application/pdf", pdf_of(db, letter)),),
        )
        assert message_id is not None
        d.email_message_id, d.status = message_id, "queued"
        db.flush()
    audit.record(db, "dunning.delivery.requested", actor, object_type="dunning_letter", object_id=letter.id,
                 details={"number": letter.number, "channel": route.channel, "sequence": d.sequence})  # fmt: skip
    return d


def unsent_letters(db: Session) -> list[DunningLetter]:
    counted = select(DunningDelivery.letter_id).where(DunningDelivery.status != "withdrawn")
    return list(
        db.scalars(
            select(DunningLetter)
            .where(DunningLetter.status == "released", DunningLetter.id.not_in(counted))
            .order_by(DunningLetter.number)
        )
    )


def print_list(db: Session) -> list[DunningDelivery]:
    return list(
        db.scalars(
            select(DunningDelivery)
            .where(DunningDelivery.status == "print_open")
            .order_by(DunningDelivery.requested_at, DunningDelivery.id)
        )
    )


def _open_print(db: Session, ids: list[uuid.UUID]) -> list[DunningDelivery]:
    rows = list(
        db.scalars(
            select(DunningDelivery).where(DunningDelivery.id.in_(ids)).with_for_update().order_by(DunningDelivery.id)
        )
    )
    if len(rows) != len(set(ids)) or any(d.status != "print_open" for d in rows):
        raise bad_request("Mindestens ein Eintrag steht nicht mehr auf der Druckliste. Bitte die Liste neu laden.")
    return rows


def mark_printed(db: Session, ids: list[uuid.UUID], actor: Actor) -> int:
    rows = _open_print(db, ids)
    now = utcnow()
    for d in rows:
        d.status, d.printed_at, d.printed_by = "printed", now, actor.user_id
        audit.record(db, "dunning.delivery.printed", actor, object_type="dunning_letter", object_id=d.letter_id,
                     details={"sequence": d.sequence})  # fmt: skip
    db.flush()
    return len(rows)


def withdraw(db: Session, delivery_id: uuid.UUID, actor: Actor) -> None:
    d = _open_print(db, [delivery_id])[0]
    d.status, d.withdrawn_at, d.withdrawn_by = "withdrawn", utcnow(), actor.user_id
    db.flush()
    audit.record(db, "dunning.delivery.withdrawn", actor, object_type="dunning_letter", object_id=d.letter_id,
                 details={"sequence": d.sequence})  # fmt: skip


def combined_pdf(db: Session, deliveries: list[DunningDelivery]) -> bytes:
    writer = PdfWriter()
    for d in deliveries:
        letter = db.get(DunningLetter, d.letter_id)
        assert letter is not None
        reader = PdfReader(io.BytesIO(pdf_of(db, letter)))
        for page in reader.pages:
            writer.add_page(page)
        if len(reader.pages) % 2:  # Duplexdruck: jedes Schreiben beginnt auf einem neuen Blatt
            writer.add_blank_page()
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def summary_of(db: Session, letter: DunningLetter) -> dict[str, Any]:
    """Kurzangaben für Listen (Empfänger, Rechnungen, Versandstand)."""
    contact = db.get(Contact, letter.contact_id)
    items = items_of(db, letter.id)
    dels = deliveries_of(db, [letter.id])[letter.id]
    return {"contact": contact, "items": items, "deliveries": dels}
