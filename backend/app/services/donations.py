"""Spenden und Zuwendungsbestätigungen (Phase 0.7.3, V-S-01, Entscheidungen E-1 bis E-8 vom 29.12.2026).

**Zuwendungen** (E-3) sind

- aktive Zahlungszuordnungen zu festgeschriebenen Rechnungen über eine Spende aus dem Pool; über einen Beitrag nur,
  wenn Mitgliedsbeiträge abziehbar sind (E-1, Einstellung). Der zzgl. Betrag gehört zum Beitrag (E-2). Zuwendender
  ist der Zahler (Rechnungsempfänger), Tag der Zuwendung der Buchungstag des Umsatzes;
- von Hand aus einem Zahlungseingang oder einer Kassenbuchung erfasste Spenden (``Donation``). Sie verbrauchen den
  Umsatz wie eine Zuordnung zu einer Rechnung.

Ohne erfassten Umsatz keine Zuwendung; „Zahlung ohne erfassten Umsatz“ zählt nicht. Nur Geldzuwendungen (E-7).

**Bestätigungen** (E-4): Sammelbestätigung je Zuwendendem und abgeschlossenem Kalenderjahr, Einzelbestätigung für
eine Zuwendung. Jede Zuwendung wird höchstens einmal bestätigt. Ablauf: Entwurf (``donations.manage``) → Freigabe
(``donations.confirm``) mit Nummer, Datum, Momentaufnahmen und archiviertem PDF → Versand: mit Unterschrift nur über
die Druckliste, maschinell erstellt per E-Mail, sonst Druckliste (E-5). Korrektur nur durch Storno mit Grund; danach
ist die Zuwendung wieder offen. Die Freigabe ist gesperrt, solange die Angaben zur Steuerbegünstigung fehlen oder der
Bescheid zu alt ist (E-6).
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pypdf import PdfReader, PdfWriter
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today, utcnow
from app.domain import donations as dom
from app.models import (
    AccountTransaction,
    Contact,
    ContributionType,
    Donation,
    DonationReceipt,
    DonationReceiptDelivery,
    DonationReceiptItem,
    EmailMessage,
    Invoice,
    PaymentAllocation,
    Setting,
)
from app.services import audit, billing, delivery, finance, outbox, smtp
from app.services.audit import Actor
from app.services.documents import allocate_number, format_date, format_euro
from app.services.letterhead import layout_snapshot
from app.services.organization import get_organization

SETTINGS_KEY = "donations"
TEMPLATE_KEY = "zuwendungsbestaetigung_versand"
ZERO = Decimal("0.00")
STATUS_LABELS = {"draft": "Entwurf", "released": "freigegeben", "cancelled": "storniert", "discarded": "verworfen"}
DELIVERY_LABELS = {
    "queued": "per E-Mail versendet",
    "print_open": "auf der Druckliste",
    "printed": "gedruckt und versendet",
    "withdrawn": "zurückgenommen",
}
STALE_MESSAGE = "Der Entwurf ist nicht mehr aktuell: {reason}. Bitte den Entwurf mit Grund verwerfen und neu erstellen."


def _money(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"))


def _reason(value: str) -> str:
    text = " ".join((value or "").split())
    if not text:
        raise bad_request("Bitte einen Grund angeben.", field_errors={"reason": "Pflichtfeld"})
    return text[:500]


def _clean(value: str | None) -> str | None:
    return (" ".join(value.split()) or None) if isinstance(value, str) else value


# ------------------------------------------------------------------------------------------- Einstellungen


class DonationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: E-1: Mitgliedsbeiträge sind abziehbar und werden mit bestätigt (Voreinstellung aus)
    members_deductible: bool = False
    #: E-5: Unterschrift (Voreinstellung) oder maschinell erstellt ohne Unterschrift
    signature_mode: Literal["signature", "machine"] = "signature"
    #: Bestätigung des Vereins, dass das maschinelle Verfahren dem Finanzamt angezeigt ist
    machine_notified: bool = False
    signatory_name: str | None = Field(default=None, max_length=200)
    signatory_function: str | None = Field(default=None, max_length=100)
    #: Ort für „Ort, Datum“; leer = Ort des Vereins
    place: str | None = Field(default=None, max_length=100)

    @field_validator("signatory_name", "signatory_function", "place", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _machine(self) -> DonationSettings:
        if self.signature_mode == "machine" and not self.machine_notified:
            raise ValueError(
                "Maschinell erstellte Bestätigungen ohne Unterschrift nur, wenn das Verfahren dem Finanzamt "
                "angezeigt ist (bitte bestätigen)"
            )
        return self


class DonationSettingsIn(DonationSettings):
    version: int = Field(ge=0)


def get_settings(db: Session) -> DonationSettings:
    row = db.get(Setting, SETTINGS_KEY)
    if row is None or not isinstance(row.value, dict):
        return DonationSettings()
    return DonationSettings.model_validate(row.value)


def settings_version(db: Session) -> int:
    row = db.get(Setting, SETTINGS_KEY)
    return row.version if row is not None else 0


def save_settings(db: Session, body: DonationSettingsIn, actor: Actor) -> None:
    row = db.execute(select(Setting).where(Setting.key == SETTINGS_KEY).with_for_update()).scalar_one_or_none()
    if (row.version if row else 0) != body.version:
        raise conflict("Die Einstellungen wurden inzwischen geändert. Bitte neu laden.")
    before = get_settings(db).model_dump()
    value = DonationSettings.model_validate(body.model_dump(exclude={"version"})).model_dump()
    if row is None:
        db.add(Setting(key=SETTINGS_KEY, value=value, updated_by=actor.user_id))
    else:
        row.value, row.updated_by = value, actor.user_id
    db.flush()
    changed = {k: {"before": before.get(k), "after": v} for k, v in value.items() if before.get(k) != v}
    audit.record(db, "donations.settings_changed", actor, object_type="setting", details={"changed": changed})


# ------------------------------------------------------------------------------------------- Zuwendungen


@dataclass
class Zuwendung:
    source: Literal["allocation", "donation"]
    id: uuid.UUID
    contact_id: uuid.UUID
    transaction_id: uuid.UUID
    kind: str
    donation_date: date
    amount: Decimal
    label: str
    purpose: str | None = None
    invoice_id: uuid.UUID | None = None
    invoice_number: str | None = None
    #: wirksame Bestätigung (Entwurf oder freigegeben)
    receipt_id: uuid.UUID | None = None
    receipt_number: str | None = None
    receipt_status: str | None = None


def _qualifying_kinds(cfg: DonationSettings) -> tuple[str, ...]:
    return ("donation", "contribution") if cfg.members_deductible else ("donation",)


def _active_items(db: Session) -> dict[tuple[str, uuid.UUID], tuple[DonationReceiptItem, DonationReceipt]]:
    rows = db.execute(
        select(DonationReceiptItem, DonationReceipt)
        .join(DonationReceipt, DonationReceipt.id == DonationReceiptItem.receipt_id)
        .where(DonationReceiptItem.active.is_(True))
    ).all()
    out: dict[tuple[str, uuid.UUID], tuple[DonationReceiptItem, DonationReceipt]] = {}
    for item, receipt in rows:
        if item.allocation_id is not None:
            out[("allocation", item.allocation_id)] = (item, receipt)
        if item.donation_id is not None:
            out[("donation", item.donation_id)] = (item, receipt)
    return out


def zuwendungen(
    db: Session,
    *,
    year: int | None = None,
    contact_id: uuid.UUID | None = None,
    cfg: DonationSettings | None = None,
) -> list[Zuwendung]:
    """Alle Zuwendungen (aus Rechnungen und von Hand), optional für ein Kalenderjahr bzw. einen Zuwendenden."""
    cfg = cfg or get_settings(db)
    kinds = _qualifying_kinds(cfg)
    q = (
        select(PaymentAllocation, Invoice, ContributionType, AccountTransaction.booking_date)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .join(ContributionType, ContributionType.id == Invoice.contribution_type_id)
        .join(AccountTransaction, AccountTransaction.id == PaymentAllocation.transaction_id)
        .where(
            PaymentAllocation.released_at.is_(None),
            Invoice.status == "finalized",
            ContributionType.kind.in_(kinds),
            AccountTransaction.amount > 0,
        )
    )
    dq = select(Donation).where(Donation.status == "active")
    if year is not None:
        start, end = date(year, 1, 1), date(year, 12, 31)
        q = q.where(AccountTransaction.booking_date.between(start, end))
        dq = dq.where(Donation.donation_date.between(start, end))
    if contact_id is not None:
        q = q.where(Invoice.recipient_contact_id == contact_id)
        dq = dq.where(Donation.contact_id == contact_id)
    out: list[Zuwendung] = []
    for alloc, inv, ctype, booked in db.execute(q).all():
        if inv.recipient_contact_id is None:  # bereinigt nach dem Löschkonzept (0.9.3)
            continue
        kind = "donation" if ctype.kind == "donation" else "membership_fee"
        out.append(
            Zuwendung(
                source="allocation",
                id=alloc.id,
                contact_id=inv.recipient_contact_id,
                transaction_id=alloc.transaction_id,
                kind=kind,
                donation_date=booked,
                amount=_money(alloc.amount),
                label=f"{ctype.name} (Rechnung {inv.number})",
                invoice_id=inv.id,
                invoice_number=inv.number,
            )
        )
    for d in db.scalars(dq):
        if d.contact_id is None:  # bereinigt nach dem Löschkonzept (0.9.3)
            continue
        out.append(
            Zuwendung(
                source="donation",
                id=d.id,
                contact_id=d.contact_id,
                transaction_id=d.transaction_id,
                kind="donation",
                donation_date=d.donation_date,
                amount=_money(d.amount),
                label="Spende" + (f": {d.purpose}" if d.purpose else ""),
                purpose=d.purpose,
            )
        )
    items = _active_items(db)
    for z in out:
        hit = items.get((z.source, z.id))
        if hit:
            z.receipt_id, z.receipt_number, z.receipt_status = hit[1].id, hit[1].number, hit[1].status
    out.sort(key=lambda z: (z.donation_date, z.label, str(z.id)))
    return out


def open_zuwendungen(db: Session, year: int, contact_id: uuid.UUID | None = None) -> list[Zuwendung]:
    return [z for z in zuwendungen(db, year=year, contact_id=contact_id) if z.receipt_id is None]


# ------------------------------------------------------------------------------------------- Spende von Hand


class DonationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: uuid.UUID
    contact_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    purpose: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("purpose", "note", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v) if isinstance(v, str) else v


def usable_contact(c: Contact | None) -> Contact:
    if c is None:
        raise bad_request("Den Kontakt gibt es nicht.", field_errors={"contact_id": "Unbekannter Kontakt"})
    if c.anonymized_at is not None or c.archived_at is not None:
        raise bad_request(
            "Für archivierte oder anonymisierte Kontakte lassen sich keine Spenden erfassen.",
            field_errors={"contact_id": "Kontakt archiviert oder anonymisiert"},
        )
    return c


def create_donation(db: Session, body: DonationIn, actor: Actor) -> Donation:
    tx = db.execute(
        select(AccountTransaction).where(AccountTransaction.id == body.transaction_id).with_for_update()
    ).scalar_one_or_none()
    if tx is None:
        raise bad_request("Den Umsatz gibt es nicht.", field_errors={"transaction_id": "Unbekannter Umsatz"})
    if tx.amount <= 0 or tx.reverses_id is not None or finance.reversal_of(db, tx.id) is not None:
        raise bad_request(
            "Spenden lassen sich nur aus Zahlungseingängen und Kassen-Einnahmen erfassen, die nicht storniert sind.",
            field_errors={"transaction_id": "Kein Eingang"},
        )
    if finance.transfer_of(db, tx.id) is not None:
        raise bad_request(
            "Umbuchungen zwischen Vereinskonten sind keine Spenden.", field_errors={"transaction_id": "Umbuchung"}
        )
    usable_contact(db.get(Contact, body.contact_id))
    rest = _money(tx.amount - finance.allocated_sum(db, tx.id))
    if body.amount > rest:
        raise bad_request(
            f"Vom Umsatz sind nur noch {format_euro(rest)} frei.",
            field_errors={"amount": f"höchstens {format_euro(rest)}"},
        )
    d = Donation(
        contact_id=body.contact_id,
        transaction_id=tx.id,
        amount=body.amount,
        donation_date=tx.booking_date,
        purpose=body.purpose,
        note=body.note,
        created_by=actor.user_id,
    )
    db.add(d)
    db.flush()
    audit.record(db, "donations.created", actor, object_type="donation", object_id=d.id,
                 details={"transaction_id": str(tx.id), "amount": f"{d.amount:.2f}",
                          "donation_date": d.donation_date.isoformat()})  # fmt: skip
    return d


def get_donation(db: Session, donation_id: uuid.UUID, *, lock: bool = False) -> Donation:
    stmt = select(Donation).where(Donation.id == donation_id)
    d = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    if d is None:
        raise not_found("Die Spende gibt es nicht.")
    return d


def cancel_donation(db: Session, d: Donation, version: int, reason: str, actor: Actor) -> None:
    if d.version != version:
        raise conflict("Die Spende wurde inzwischen geändert. Bitte neu laden.")
    if d.status != "active":
        raise bad_request("Die Spende ist bereits storniert.")
    hit = _active_items(db).get(("donation", d.id))
    if hit:
        raise bad_request(
            f"Die Spende steht in der Zuwendungsbestätigung {hit[1].number or '(Entwurf)'}. Bitte zuerst den Entwurf "
            "verwerfen bzw. die Bestätigung stornieren."
        )
    d.status, d.cancelled_at, d.cancelled_by, d.cancel_reason = "cancelled", utcnow(), actor.user_id, _reason(reason)
    db.flush()
    audit.record(db, "donations.cancelled", actor, object_type="donation", object_id=d.id,
                 details={"amount": f"{d.amount:.2f}"})  # fmt: skip


def confirmed_allocation(db: Session, allocation_id: uuid.UUID) -> str | None:
    """Nummer der freigegebenen Bestätigung, in der eine Zahlungszuordnung steht (sonst ``None``)."""
    return db.scalar(
        select(DonationReceipt.number)
        .join(DonationReceiptItem, DonationReceiptItem.receipt_id == DonationReceipt.id)
        .where(
            DonationReceiptItem.allocation_id == allocation_id,
            DonationReceiptItem.active.is_(True),
            DonationReceipt.status == "released",
        )
    )


# ------------------------------------------------------------------------------------------- Vorschläge


@dataclass
class Proposal:
    contact: Contact
    items: list[Zuwendung]
    total: Decimal
    problems: list[str] = field(default_factory=list)


def contact_problems(c: Contact) -> list[str]:
    problems = []
    if c.anonymized_at is not None:
        problems.append("Kontakt anonymisiert")
    elif not (c.street and c.postal_code and c.city):
        problems.append("Anschrift unvollständig (Name und Anschrift des Zuwendenden sind Pflicht)")
    return problems


def proposals(db: Session, year: int) -> list[Proposal]:
    """Zuwendende mit offenen Zuwendungen im Kalenderjahr (Vorschläge für Sammelbestätigungen)."""
    by_contact: dict[uuid.UUID, list[Zuwendung]] = {}
    for z in open_zuwendungen(db, year):
        by_contact.setdefault(z.contact_id, []).append(z)
    if not by_contact:
        return []
    contacts = {c.id: c for c in db.scalars(select(Contact).where(Contact.id.in_(list(by_contact))))}
    out = [
        Proposal(contacts[cid], items, _money(sum((z.amount for z in items), ZERO)), contact_problems(contacts[cid]))
        for cid, items in by_contact.items()
    ]
    out.sort(key=lambda p: (p.contact.last_name.lower(), (p.contact.first_name or "").lower(), str(p.contact.id)))
    return out


# ------------------------------------------------------------------------------------------- Entwürfe


def _items_for(receipt: DonationReceipt, zs: list[Zuwendung]) -> list[DonationReceiptItem]:
    return [
        DonationReceiptItem(
            receipt_id=receipt.id,
            position=i,
            allocation_id=z.id if z.source == "allocation" else None,
            donation_id=z.id if z.source == "donation" else None,
            transaction_id=z.transaction_id,
            kind=z.kind,
            donation_date=z.donation_date,
            amount=z.amount,
            label=z.label[:300],
            purpose=z.purpose,
            active=True,
        )
        for i, z in enumerate(zs, start=1)
    ]


def _new_receipt(
    db: Session, contact: Contact, kind: str, year: int, zs: list[Zuwendung], cfg: DonationSettings, actor: Actor
) -> DonationReceipt:
    problems = contact_problems(contact)
    if problems:
        raise bad_request(f"{billing._person_name(contact)}: {problems[0]}.")
    receipt = DonationReceipt(
        contact_id=contact.id,
        kind=kind,
        year=year,
        total=_money(sum((z.amount for z in zs), ZERO)),
        members_deductible=cfg.members_deductible,
        signature_mode=cfg.signature_mode,
        created_by=actor.user_id,
    )
    db.add(receipt)
    db.flush()
    db.add_all(_items_for(receipt, zs))
    db.flush()
    audit.record(db, "donations.receipt_drafted", actor, object_type="donation_receipt", object_id=receipt.id,
                 details={"kind": kind, "year": year, "items": len(zs), "total": f"{receipt.total:.2f}"})  # fmt: skip
    return receipt


class CollectiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=2000, le=2100)
    contact_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


def create_collective(db: Session, body: CollectiveIn, actor: Actor) -> list[DonationReceipt]:
    """Sammelbestätigungen je Zuwendendem für ein abgeschlossenes Kalenderjahr (E-4, FF-2)."""
    if body.year >= berlin_today().year:
        raise bad_request(
            "Sammelbestätigungen gibt es erst nach Ablauf des Kalenderjahres. Für einzelne Zuwendungen des laufenden "
            "Jahres bitte eine Einzelbestätigung erstellen.",
            field_errors={"year": "Kalenderjahr noch nicht abgeschlossen"},
        )
    cfg = get_settings(db)
    out = []
    for cid in dict.fromkeys(body.contact_ids):
        contact = db.get(Contact, cid)
        if contact is None:
            raise bad_request("Einen der Kontakte gibt es nicht.")
        zs = open_zuwendungen(db, body.year, cid)
        if not zs:
            raise bad_request(
                f"{billing._person_name(contact)} hat im Jahr {body.year} keine offenen Zuwendungen (mehr). Bitte die "
                "Liste neu laden."
            )
        out.append(_new_receipt(db, contact, "collective", body.year, zs, cfg, actor))
    return out


class SingleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["allocation", "donation"]
    id: uuid.UUID


def create_single(db: Session, body: SingleIn, actor: Actor) -> DonationReceipt:
    cfg = get_settings(db)
    match = [z for z in zuwendungen(db, cfg=cfg) if z.source == body.source and z.id == body.id]
    if not match:
        raise bad_request("Diese Zuwendung gibt es nicht oder sie ist nicht bestätigungsfähig.")
    z = match[0]
    if z.receipt_id is not None:
        raise bad_request(f"Die Zuwendung steht bereits in der Bestätigung {z.receipt_number or '(Entwurf)'}.")
    contact = db.get(Contact, z.contact_id)
    assert contact is not None
    return _new_receipt(db, contact, "single", z.donation_date.year, [z], cfg, actor)


def get_receipt(db: Session, receipt_id: uuid.UUID, *, lock: bool = False) -> DonationReceipt:
    stmt = select(DonationReceipt).where(DonationReceipt.id == receipt_id)
    r = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    if r is None:
        raise not_found("Die Zuwendungsbestätigung gibt es nicht.")
    return r


def items_of(db: Session, receipt_id: uuid.UUID) -> list[DonationReceiptItem]:
    return list(
        db.scalars(
            select(DonationReceiptItem)
            .where(DonationReceiptItem.receipt_id == receipt_id)
            .order_by(DonationReceiptItem.position)
        )
    )


def _check_version(r: DonationReceipt, version: int) -> None:
    if r.version != version:
        raise conflict("Die Zuwendungsbestätigung wurde inzwischen geändert. Bitte neu laden.")


def list_receipts(
    db: Session, *, status: str | None = None, year: int | None = None, contact_id: uuid.UUID | None = None
) -> list[DonationReceipt]:
    q = select(DonationReceipt)
    if status:
        q = q.where(DonationReceipt.status == status)
    if year:
        q = q.where(DonationReceipt.year == year)
    if contact_id:
        q = q.where(DonationReceipt.contact_id == contact_id)
    return list(db.scalars(q.order_by(DonationReceipt.created_at.desc(), DonationReceipt.id).limit(1000)))


def _deactivate_items(db: Session, receipt_id: uuid.UUID) -> None:
    for item in items_of(db, receipt_id):
        item.active = False
    db.flush()


def discard(db: Session, r: DonationReceipt, version: int, reason: str, actor: Actor) -> None:
    _check_version(r, version)
    if r.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich verwerfen.")
    r.status, r.discarded_at, r.discarded_by, r.discard_reason = "discarded", utcnow(), actor.user_id, _reason(reason)
    _deactivate_items(db, r.id)
    audit.record(db, "donations.receipt_discarded", actor, object_type="donation_receipt", object_id=r.id)


# ------------------------------------------------------------------------------------------- Freigabe


def issues_of(db: Session, r: DonationReceipt) -> list[str]:
    """Zuwendungen einer Bestätigung, die inzwischen nicht mehr belegt sind (z. B. Rücklastschrift)."""
    if r.status not in ("draft", "released"):
        return []
    out = []
    for item in items_of(db, r.id):
        if item.allocation_id is not None:
            alloc = db.get(PaymentAllocation, item.allocation_id)
            if alloc is None or alloc.released_at is not None or _money(alloc.amount) != _money(item.amount):
                out.append(f"Zuwendung vom {format_date(item.donation_date)}: Zahlungszuordnung gelöst oder geändert")
        elif item.donation_id is not None:
            d = db.get(Donation, item.donation_id)
            if d is None or d.status != "active" or _money(d.amount) != _money(item.amount):
                out.append(f"Zuwendung vom {format_date(item.donation_date)}: Spende storniert oder geändert")
        if finance.reversal_of(db, item.transaction_id) is not None:
            out.append(f"Zuwendung vom {format_date(item.donation_date)}: Umsatz storniert")
    return out


def release_problems(db: Session, r: DonationReceipt, today: date | None = None) -> list[str]:
    """Hindernisse der Freigabe; leer = freigabefähig."""
    today = today or berlin_today()
    org = get_organization(db)
    problems = list(dom.check_exemption(org.model_dump(), today).problems)
    contact = db.get(Contact, r.contact_id)
    assert contact is not None
    problems += [f"Zuwendender: {p}" for p in contact_problems(contact)]
    cfg = get_settings(db)
    if r.members_deductible != cfg.members_deductible:
        problems.append(STALE_MESSAGE.format(reason="die Einstellung zu Mitgliedsbeiträgen wurde geändert"))
    if r.signature_mode != cfg.signature_mode:
        problems.append(STALE_MESSAGE.format(reason="die Einstellung zur Unterschrift wurde geändert"))
    problems += [STALE_MESSAGE.format(reason=i) for i in issues_of(db, r)]
    if not r.members_deductible and any(i.kind == "membership_fee" for i in items_of(db, r.id)):
        problems.append(STALE_MESSAGE.format(reason="Mitgliedsbeiträge sind nicht (mehr) bestätigungsfähig"))
    return problems


def issuer_of(db: Session, cfg: DonationSettings) -> dict[str, Any]:
    org = get_organization(db)
    data = org.model_dump(mode="json")
    return {
        **billing.issuer_snapshot(org),
        "layout": layout_snapshot(db),
        "tax_office": org.tax_office,
        "exemption_kind": org.exemption_kind,
        "exemption_notice_date": data.get("exemption_notice_date"),
        "exemption_period": org.exemption_period,
        "tax_privileged_purposes": org.tax_privileged_purposes,
        "signatory_name": cfg.signatory_name,
        "signatory_function": cfg.signatory_function,
        "place": cfg.place or org.city,
    }


def release(db: Session, r: DonationReceipt, version: int, actor: Actor) -> None:
    _check_version(r, version)
    if r.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich freigeben.")
    today = berlin_today()
    problems = release_problems(db, r, today)
    if problems:
        raise bad_request(problems[0], code="release_blocked")
    contact = db.get(Contact, r.contact_id)
    assert contact is not None
    cfg = get_settings(db)
    r.number = allocate_number(db, "donation_receipt", today)
    r.receipt_date = today
    r.recipient_snapshot = billing._address(contact)
    r.issuer_snapshot = issuer_of(db, cfg)
    pdf = render_pdf(db, r)
    r.pdf, r.pdf_sha256 = pdf, hashlib.sha256(pdf).hexdigest()
    r.status, r.released_at, r.released_by = "released", utcnow(), actor.user_id
    db.flush()
    audit.record(db, "donations.receipt_released", actor, object_type="donation_receipt", object_id=r.id,
                 details={"number": r.number, "kind": r.kind, "year": r.year, "total": f"{r.total:.2f}"})  # fmt: skip


def cancel(db: Session, r: DonationReceipt, version: int, reason: str, actor: Actor) -> None:
    """Storno einer freigegebenen Bestätigung (Korrektur nur durch Storno); die Zuwendungen sind danach wieder offen."""
    _check_version(r, version)
    if r.status != "released":
        raise bad_request("Nur freigegebene Bestätigungen lassen sich stornieren.")
    text = _reason(reason)
    for d in deliveries_of(db, [r.id])[r.id]:
        if d.status == "print_open":
            d.status, d.withdrawn_at, d.withdrawn_by = "withdrawn", utcnow(), actor.user_id
    r.status, r.cancelled_at, r.cancelled_by, r.cancel_reason = "cancelled", utcnow(), actor.user_id, text
    _deactivate_items(db, r.id)
    audit.record(db, "donations.receipt_cancelled", actor, object_type="donation_receipt", object_id=r.id,
                 details={"number": r.number})  # fmt: skip


# ------------------------------------------------------------------------------------------- PDF


def render_pdf(db: Session, r: DonationReceipt) -> bytes:
    from app.services import donation_pdf

    draft = r.status == "draft" and r.number is None
    if draft:
        contact = db.get(Contact, r.contact_id)
        assert contact is not None
        issuer, recipient = issuer_of(db, get_settings(db)), billing._address(contact)
        number, receipt_date = "(Entwurf)", berlin_today()
    else:
        issuer, recipient = dict(r.issuer_snapshot or {}), dict(r.recipient_snapshot or {})
        number, receipt_date = r.number or "", r.receipt_date or berlin_today()
    data = donation_pdf.ReceiptData(
        collective=r.kind == "collective",
        number=number,
        receipt_date=receipt_date,
        year=r.year,
        issuer=issuer,
        recipient=recipient,
        items=items_of(db, r.id),
        total=_money(r.total),
        members_deductible=r.members_deductible,
        signature_mode=r.signature_mode,
        draft=draft,
    )
    return donation_pdf.render(db, data)


def pdf_of(db: Session, r: DonationReceipt) -> bytes:
    """Archiviertes PDF einer freigegebenen (auch stornierten) Bestätigung bzw. Vorschau eines Entwurfs."""
    if r.status in ("released", "cancelled"):
        assert r.pdf is not None
        if hashlib.sha256(r.pdf).hexdigest() != r.pdf_sha256:
            raise conflict("Das archivierte PDF ist beschädigt (Prüfsumme stimmt nicht).")
        return r.pdf
    if r.status == "discarded":
        raise bad_request("Verworfene Entwürfe haben kein PDF.")
    return render_pdf(db, r)


def filename(r: DonationReceipt) -> str:
    base = r.number or f"Entwurf-Zuwendungsbestaetigung-{r.year}"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") + ".pdf"


# ------------------------------------------------------------------------------------------- Versand


def deliveries_of(db: Session, receipt_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[DonationReceiptDelivery]]:
    out: dict[uuid.UUID, list[DonationReceiptDelivery]] = {i: [] for i in receipt_ids}
    if receipt_ids:
        for d in db.scalars(
            select(DonationReceiptDelivery)
            .where(DonationReceiptDelivery.receipt_id.in_(receipt_ids))
            .order_by(DonationReceiptDelivery.sequence)
        ):
            out[d.receipt_id].append(d)
    return out


def message_states(db: Session, deliveries: list[DonationReceiptDelivery]) -> dict[uuid.UUID, str]:
    ids = [d.email_message_id for d in deliveries if d.email_message_id]
    if not ids:
        return {}
    return {
        mid: st for mid, st in db.execute(select(EmailMessage.id, EmailMessage.status).where(EmailMessage.id.in_(ids)))
    }


def send(
    db: Session, r: DonationReceipt, actor: Actor, *, channel: delivery.Channel | None = None, resend: bool = False
) -> DonationReceiptDelivery:
    db.execute(select(DonationReceipt.id).where(DonationReceipt.id == r.id).with_for_update())
    if r.status != "released":
        raise bad_request("Nur freigegebene Bestätigungen lassen sich versenden.", code="not_sendable")
    existing = deliveries_of(db, [r.id])[r.id]
    if any(d.status == "print_open" for d in existing):
        raise conflict("Die Bestätigung steht noch auf der Druckliste.")
    if any(d.status != "withdrawn" for d in existing) and not resend:
        raise conflict("Die Bestätigung wurde bereits versendet. Für einen weiteren Versand „Erneut versenden“ wählen.")
    contact = db.get(Contact, r.contact_id)
    assert contact is not None
    if r.signature_mode == "signature":
        # E-5: eigenhändig zu unterschreiben – nur über die Druckliste
        route = delivery.Route("print", None, "Bestätigung mit Unterschrift: ausdrucken, unterschreiben, per Post")
    else:
        route = delivery.route_for(contact, channel)
    if route.channel == "email" and not delivery.smtp_ready(db):
        raise bad_request(
            "Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail). Bitte zuerst einrichten oder den Postweg "
            "wählen.",
            code="smtp_not_ready",
        )
    d = DonationReceiptDelivery(
        receipt_id=r.id,
        sequence=(existing[-1].sequence + 1) if existing else 1,
        channel=route.channel,
        status="print_open",
        to_address=route.to_address,
        reason=(route.reason or "")[:200] or None,
        requested_by=actor.user_id,
    )
    db.add(d)
    db.flush()
    if route.channel == "email":
        assert route.to_address is not None
        message_id = outbox.queue_mail(
            db,
            TEMPLATE_KEY,
            route.to_address,
            {
                "name": billing._person_name(contact),
                "dokument": dom.TITLE_COLLECTIVE if r.kind == "collective" else "Zuwendungsbestätigung",
                "bestaetigungsnummer": r.number,
                "summe": format_euro(r.total),
            },
            ("donation_receipt", str(r.id)),
            idempotency_key=f"donation-receipt-delivery:{d.id}",
            created_by_user_id=actor.user_id,
            attachments=(smtp.Attachment(filename(r), "application/pdf", pdf_of(db, r)),),
        )
        assert message_id is not None
        d.email_message_id, d.status = message_id, "queued"
        db.flush()
    audit.record(db, "donations.delivery_requested", actor, object_type="donation_receipt", object_id=r.id,
                 details={"number": r.number, "channel": route.channel, "sequence": d.sequence})  # fmt: skip
    return d


def unsent_receipts(db: Session) -> list[DonationReceipt]:
    counted = select(DonationReceiptDelivery.receipt_id).where(DonationReceiptDelivery.status != "withdrawn")
    return list(
        db.scalars(
            select(DonationReceipt)
            .where(DonationReceipt.status == "released", DonationReceipt.id.not_in(counted))
            .order_by(DonationReceipt.number)
        )
    )


def print_list(db: Session) -> list[DonationReceiptDelivery]:
    return list(
        db.scalars(
            select(DonationReceiptDelivery)
            .where(DonationReceiptDelivery.status == "print_open")
            .order_by(DonationReceiptDelivery.requested_at, DonationReceiptDelivery.id)
        )
    )


def _open_print(db: Session, ids: list[uuid.UUID]) -> list[DonationReceiptDelivery]:
    rows = list(
        db.scalars(
            select(DonationReceiptDelivery)
            .where(DonationReceiptDelivery.id.in_(ids))
            .with_for_update()
            .order_by(DonationReceiptDelivery.id)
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
        audit.record(db, "donations.delivery_printed", actor, object_type="donation_receipt", object_id=d.receipt_id,
                     details={"sequence": d.sequence})  # fmt: skip
    db.flush()
    return len(rows)


def withdraw(db: Session, delivery_id: uuid.UUID, actor: Actor) -> None:
    d = _open_print(db, [delivery_id])[0]
    d.status, d.withdrawn_at, d.withdrawn_by = "withdrawn", utcnow(), actor.user_id
    db.flush()
    audit.record(db, "donations.delivery_withdrawn", actor, object_type="donation_receipt", object_id=d.receipt_id,
                 details={"sequence": d.sequence})  # fmt: skip


def combined_pdf(db: Session, deliveries: list[DonationReceiptDelivery]) -> bytes:
    writer = PdfWriter()
    for d in deliveries:
        r = db.get(DonationReceipt, d.receipt_id)
        assert r is not None
        reader = PdfReader(io.BytesIO(pdf_of(db, r)))
        for page in reader.pages:
            writer.add_page(page)
        if len(reader.pages) % 2:  # Duplexdruck: jede Bestätigung beginnt auf einem neuen Blatt
            writer.add_blank_page()
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def search_contacts(db: Session, q: str, limit: int = 20) -> list[Contact]:
    """Zuwendende suchen (Name, Nummer, Ort); ohne archivierte und anonymisierte Kontakte."""
    term = f"%{' '.join(q.split())}%"
    return list(
        db.scalars(
            select(Contact)
            .where(
                Contact.archived_at.is_(None),
                Contact.anonymized_at.is_(None),
                or_(
                    Contact.last_name.ilike(term),
                    Contact.first_name.ilike(term),
                    Contact.number.ilike(term),
                    Contact.city.ilike(term),
                ),
            )
            .order_by(Contact.last_name, Contact.first_name, Contact.id)
            .limit(limit)
        )
    )
