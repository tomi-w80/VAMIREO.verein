"""Erlöse und Rechnungen über Erlöse (Phase 0.3.5, Festlegungen S-1 und S-2 vom 21.12.2026).

Der Verein hinterlegt seine Erlöse selbst (Bezeichnung, Einzelpreis netto, steuerliche Behandlung). Eine Rechnung
über Erlöse entsteht von Hand als **Entwurf** an ein Mitglied oder einen Kontakt, mit einer oder mehreren
Positionen aus diesen Erlösen. Danach gilt derselbe Weg wie bei Beitragsrechnungen: Freigabe (mit
Vier-Augen-Prinzip, B-11), Festschreibung mit Nummer aus dem Kreis „Rechnung“, PDF, Versand und Storno.

Die Anwendung trifft keine steuerliche Entscheidung: Steuersatz bzw. Befreiungshinweis kommen aus dem Erlös, die
Positionen halten sie als Kopie fest. Berechnung in ``app.domain.revenue``.
"""

from __future__ import annotations

import re
import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today
from app.domain import placeholders
from app.domain import revenue as dom
from app.models import Contact, Invoice, InvoiceLine, PaymentTerm, RevenueItem
from app.models.invoices import REVENUE_DOCUMENT
from app.services import audit, notifications
from app.services.audit import Actor

#: Platzhalter, die auf Rechnungen über Erlöse keinen Wert haben
UNAVAILABLE_PLACEHOLDERS = frozenset({"tarif"})
#: Texte eines Entwurfs: Betreff, Einleitung, Schluss, Zahlungshinweis (mit Platzhaltern)
TEXT_FIELDS = ("subject", "intro", "closing", "payment_note")
TEXT_LABELS = {"subject": "Betreff", "intro": "Einleitung", "closing": "Schluss", "payment_note": "Zahlungshinweis"}
DEFAULT_TEXTS = {"subject": "", "intro": "", "closing": "Mit freundlichen Grüßen\n{vereinsname}", "payment_note": ""}
MAX_LINES = 100


def _money(v: Decimal) -> Decimal:
    if v != v.quantize(dom.CENT):
        raise ValueError("Bitte höchstens zwei Nachkommastellen angeben.")
    return v


# --------------------------------------------------------------------------------------------- Erlöse pflegen


class RevenueItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=30)
    unit_price: Decimal = Field(ge=0, le=Decimal("9999999999.99"))
    tax_category: str = Field(pattern="^(S|E|O)$")
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, lt=100)
    tax_note: str | None = Field(default=None, max_length=300)
    active: bool = True

    _price = field_validator("unit_price")(_money)

    @field_validator("tax_rate")
    @classmethod
    def _rate(cls, v: Decimal) -> Decimal:
        if v != v.quantize(dom.CENT):
            raise ValueError("Bitte höchstens zwei Nachkommastellen angeben.")
        return v

    @field_validator("name", "description", "unit", "tax_note")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = " ".join(v.split()) if v is not None else None
        return v or None


def list_items(db: Session, *, include_inactive: bool = True) -> list[RevenueItem]:
    stmt = select(RevenueItem).order_by(RevenueItem.active.desc(), func.lower(RevenueItem.name))
    if not include_inactive:
        stmt = stmt.where(RevenueItem.active.is_(True))
    return list(db.execute(stmt).scalars())


def item_used(db: Session, item_id: uuid.UUID) -> bool:
    return bool(db.execute(select(exists().where(InvoiceLine.revenue_item_id == item_id))).scalar())


def save_item(
    db: Session, item: RevenueItem | None, version: int | None, body: RevenueItemIn, actor: Actor
) -> RevenueItem:
    if not body.name:
        raise bad_request("Bitte eine Bezeichnung angeben.", {"name": "Pflichtfeld"})
    errors = dom.check_tax(body.tax_category, body.tax_rate, body.tax_note)
    if errors:
        raise bad_request("Die steuerlichen Angaben sind unvollständig.", errors)
    clash = db.execute(
        select(RevenueItem.id).where(
            func.lower(RevenueItem.name) == body.name.lower(), RevenueItem.id != (item.id if item else None)
        )
    ).first()
    if clash:
        raise bad_request("Ein Erlös mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"})
    created = item is None
    if item is None:
        item = RevenueItem(created_by=actor.user_id)
        db.add(item)
    elif version != item.version:
        raise conflict()
    item.name, item.description, item.unit = body.name, body.description, body.unit
    item.unit_price = body.unit_price
    item.tax_category, item.tax_rate = body.tax_category, body.tax_rate
    item.tax_note = body.tax_note if body.tax_category != "S" else None
    item.active, item.updated_by = body.active, actor.user_id
    db.flush()
    audit.record(
        db,
        "revenue_item.created" if created else "revenue_item.updated",
        actor,
        object_type="revenue_item",
        object_id=item.id,
        details={
            "name": item.name,
            "unit_price": f"{item.unit_price:.2f}",
            "tax_category": item.tax_category,
            "tax_rate": f"{item.tax_rate:.2f}",
            "active": item.active,
        },
    )
    return item


def delete_item(db: Session, item: RevenueItem, version: int, actor: Actor) -> None:
    if version != item.version:
        raise conflict()
    if item_used(db, item.id):
        raise bad_request("Der Erlös wird in Rechnungen verwendet und lässt sich nur deaktivieren.")
    audit.record(
        db, "revenue_item.deleted", actor, object_type="revenue_item", object_id=item.id, details={"name": item.name}
    )
    db.delete(item)
    db.flush()


# ---------------------------------------------------------------------------------------- Rechnung als Entwurf


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revenue_item_id: uuid.UUID
    quantity: Decimal = Field(default=Decimal("1"), gt=0, le=Decimal("9999999.999"))
    #: leer = Bezeichnung, Beschreibung bzw. Einzelpreis des Erlöses
    label: str | None = Field(default=None, max_length=200)
    detail: str | None = Field(default=None, max_length=500)
    unit_price: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999.99"))

    @field_validator("quantity")
    @classmethod
    def _qty(cls, v: Decimal) -> Decimal:
        if v != v.quantize(Decimal("0.001")):
            raise ValueError("Bitte höchstens drei Nachkommastellen angeben.")
        return v

    @field_validator("unit_price")
    @classmethod
    def _price(cls, v: Decimal | None) -> Decimal | None:
        return _money(v) if v is not None else None

    @field_validator("label", "detail")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = v.strip() if v is not None else None
        return v or None


class RevenueInvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_contact_id: uuid.UUID
    #: Leistungsdatum bzw. Beginn des Leistungszeitraums (§ 14 UStG)
    service_start: date
    #: Ende des Leistungszeitraums; leer = Leistungsdatum
    service_end: date | None = None
    #: leer = Standard-Zahlungsart
    payment_term_id: uuid.UUID | None = None
    subject: str = Field(default="", max_length=200)
    intro: str = Field(default="", max_length=5000)
    closing: str = Field(default=DEFAULT_TEXTS["closing"], max_length=5000)
    payment_note: str = Field(default="", max_length=5000)
    lines: list[LineIn] = Field(min_length=1, max_length=MAX_LINES)
    #: E-Rechnung (0.3.8, S-5); nicht angegeben = Vorgabe des Empfängers
    einvoice_format: Literal["xrechnung", "zugferd"] | None = None
    buyer_reference: str | None = Field(default=None, max_length=200)
    einvoice_email: str | None = Field(default=None, max_length=320)

    @field_validator("buyer_reference", "einvoice_email")
    @classmethod
    def _strip_einvoice(cls, v: str | None) -> str | None:
        v = v.strip() if v is not None else None
        return v or None

    @model_validator(mode="after")
    def _period(self) -> RevenueInvoiceIn:
        if self.service_end is not None and self.service_end < self.service_start:
            raise ValueError("Das Ende des Leistungszeitraums liegt vor dem Beginn.")
        return self


class RevenueInvoiceUpdate(RevenueInvoiceIn):
    version: int


def text_problems(texts: dict[str, str]) -> dict[str, str]:
    """Fehler in den Texten eines Entwurfs je Feld (unbekannte oder hier nicht verfügbare Platzhalter)."""
    errors: dict[str, str] = {}
    for f in TEXT_FIELDS:
        value = texts.get(f, "")
        problems = [p.message for p in placeholders.check(value) if p.severity == "error"]
        problems += [
            f"Platzhalter {{{name}}} ist auf Rechnungen über Erlöse nicht verfügbar"
            for name in sorted(UNAVAILABLE_PLACEHOLDERS)
            if f"{{{name}}}" in value
        ]
        if problems:
            errors[f] = "; ".join(problems)
    return errors


def _recipient(db: Session, contact_id: uuid.UUID) -> Contact:
    c = db.get(Contact, contact_id)
    if c is None:
        raise bad_request("Der Empfänger existiert nicht.", {"recipient_contact_id": "Unbekannt"})
    if c.archived_at is not None:
        raise bad_request("Der Empfänger ist archiviert.", {"recipient_contact_id": "Archiviert"})
    return c


def _payment_term(db: Session, term_id: uuid.UUID | None) -> PaymentTerm | None:
    if term_id is None:
        return db.execute(
            select(PaymentTerm).where(PaymentTerm.is_default.is_(True), PaymentTerm.active.is_(True))
        ).scalar_one_or_none()
    term = db.get(PaymentTerm, term_id)
    if term is None or not term.active:
        raise bad_request("Die Zahlungsart ist nicht verfügbar.", {"payment_term_id": "Nicht verfügbar"})
    return term


def _build_lines(db: Session, body: RevenueInvoiceIn, allowed_inactive: set[uuid.UUID]) -> list[InvoiceLine]:
    items = {
        i.id: i
        for i in db.execute(
            select(RevenueItem).where(RevenueItem.id.in_({x.revenue_item_id for x in body.lines}))
        ).scalars()
    }
    lines: list[InvoiceLine] = []
    for pos, x in enumerate(body.lines, start=1):
        item = items.get(x.revenue_item_id)
        if item is None:
            raise bad_request(f"Position {pos}: Der Erlös existiert nicht.", {"lines": "Unbekannter Erlös"})
        if not item.active and item.id not in allowed_inactive:
            raise bad_request(f"Position {pos}: Der Erlös „{item.name}“ ist deaktiviert.", {"lines": "Deaktiviert"})
        price = x.unit_price if x.unit_price is not None else item.unit_price
        line = dom.Line(x.quantity, price, item.tax_category, item.tax_rate, item.tax_note)
        lines.append(
            InvoiceLine(
                position=pos,
                revenue_item_id=item.id,
                label=x.label or item.name,
                detail=x.detail if x.label is not None or x.detail is not None else item.description,
                quantity=x.quantity,
                unit=item.unit,
                unit_price=price,
                net_amount=line.net,
                tax_category=item.tax_category,
                tax_rate=item.tax_rate,
                tax_note=item.tax_note,
            )
        )
    return lines


def _domain_lines(lines: list[InvoiceLine]) -> list[dom.Line]:
    return [dom.Line(x.quantity, x.unit_price, x.tax_category, x.tax_rate, x.tax_note) for x in lines]


def _apply(db: Session, inv: Invoice, body: RevenueInvoiceIn, lines: list[InvoiceLine]) -> None:
    texts = {f: getattr(body, f) for f in TEXT_FIELDS}
    if errors := text_problems(texts):
        raise bad_request("Die Texte enthalten unzulässige Platzhalter.", errors)
    recipient = _recipient(db, body.recipient_contact_id)
    term = _payment_term(db, body.payment_term_id)
    t = dom.totals(_domain_lines(lines))
    inv.contact_id = inv.recipient_contact_id = recipient.id
    inv.period_start, inv.period_end = body.service_start, body.service_end or body.service_start
    inv.payment_term_id = term.id if term else None
    inv.base_amount, inv.additional_amount, inv.tax_total, inv.total = t.net, Decimal("0.00"), t.tax, t.gross
    inv.tax_summary = [g.as_dict() for g in t.groups]
    inv.draft_texts = texts
    inv.lines = lines
    _apply_einvoice(db, inv, body, recipient)


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _apply_einvoice(db: Session, inv: Invoice, body: RevenueInvoiceIn, recipient: Contact) -> None:
    """Format, Käuferreferenz und E-Mail der E-Rechnung: aus dem Formular oder – nicht angegeben – vom Empfänger.
    Steht beim Empfänger „Vorgabe des Vereins“, gilt das Format aus den Abrechnungseinstellungen (OE-22)."""
    given = body.model_fields_set
    fmt = body.einvoice_format if "einvoice_format" in given else recipient.einvoice_format
    if fmt == "default":
        from app.services import billing  # billing bindet revenues ein

        fmt = billing.get_settings(db).einvoice_default_format
    ref = body.buyer_reference if "buyer_reference" in given else recipient.einvoice_buyer_reference
    email = body.einvoice_email if "einvoice_email" in given else recipient.einvoice_email
    if email and not _EMAIL.fullmatch(email):
        raise bad_request(
            "Bitte prüfen Sie die markierten Eingaben.", {"einvoice_email": "Keine gültige E-Mail-Adresse"}
        )
    inv.einvoice_format = fmt
    inv.buyer_reference = ref if fmt else None
    inv.einvoice_email = email if fmt else None


def create_draft(db: Session, body: RevenueInvoiceIn, actor: Actor) -> Invoice:
    lines = _build_lines(db, body, set())
    inv = Invoice(
        document_type=REVENUE_DOCUMENT,
        origin="manual",
        status="draft",
        invoice_date=berlin_today(),
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    _apply(db, inv, body, lines)
    db.add(inv)
    db.flush()
    audit.record(
        db,
        "invoice.created",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"document_type": REVENUE_DOCUMENT, "total": f"{inv.total:.2f}", "lines": len(lines)},
    )
    notifications.notify_approval(
        db,
        creator=actor.user_id,
        text="Ein Rechnungsentwurf über Erlöse wartet auf Ihre Freigabe.",
        dedup_key=f"approval.invoice:{inv.id}",
        link="/abrechnung",
    )
    return inv


def update_draft(db: Session, inv: Invoice, body: RevenueInvoiceUpdate, actor: Actor) -> None:
    if inv.version != body.version:
        raise conflict()
    if not inv.is_revenue:
        raise bad_request("Beitragsrechnungen werden neu berechnet, nicht bearbeitet.")
    if inv.status != "draft":
        raise bad_request("Nur Entwürfe lassen sich bearbeiten. Bitte zuerst die Freigabe zurücknehmen.")
    lines = _build_lines(db, body, {x.revenue_item_id for x in inv.lines})
    inv.lines = []
    db.flush()  # alte Positionen zuerst löschen (eindeutige Positionsnummer)
    _apply(db, inv, body, lines)
    inv.updated_by = inv.recalculated_by = actor.user_id
    inv.invoice_date = berlin_today()
    db.flush()
    audit.record(
        db,
        "invoice.edited",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"total": f"{inv.total:.2f}", "lines": len(lines)},
    )


def copy_as_draft(db: Session, inv: Invoice, actor: Actor) -> Invoice:
    """Neuer Entwurf mit Empfänger, Leistungszeitraum, Texten und Positionen einer (stornierten) Rechnung."""
    copy = Invoice(
        document_type=REVENUE_DOCUMENT,
        origin="manual",
        status="draft",
        invoice_date=berlin_today(),
        contact_id=inv.recipient_contact_id,
        recipient_contact_id=inv.recipient_contact_id,
        period_start=inv.period_start,
        period_end=inv.period_end,
        payment_term_id=inv.payment_term_id,
        base_amount=inv.base_amount,
        additional_amount=Decimal("0.00"),
        tax_total=inv.tax_total,
        total=inv.total,
        tax_summary=list(inv.tax_summary or []),
        draft_texts=dict(inv.draft_texts or DEFAULT_TEXTS),
        einvoice_format=inv.einvoice_format,
        buyer_reference=inv.buyer_reference,
        einvoice_email=inv.einvoice_email,
        created_by=actor.user_id,
        updated_by=actor.user_id,
        lines=[
            InvoiceLine(
                position=x.position,
                revenue_item_id=x.revenue_item_id,
                label=x.label,
                detail=x.detail,
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                net_amount=x.net_amount,
                tax_category=x.tax_category,
                tax_rate=x.tax_rate,
                tax_note=x.tax_note,
            )
            for x in inv.lines
        ],
    )
    db.add(copy)
    db.flush()
    audit.record(
        db,
        "invoice.created",
        actor,
        object_type="invoice",
        object_id=copy.id,
        details={"document_type": REVENUE_DOCUMENT, "copy_of": inv.number, "total": f"{copy.total:.2f}"},
    )
    notifications.notify_approval(
        db,
        creator=actor.user_id,
        text="Ein Rechnungsentwurf über Erlöse wartet auf Ihre Freigabe.",
        dedup_key=f"approval.invoice:{copy.id}",
        link="/abrechnung",
    )
    return copy


# ------------------------------------------------------------------------------------------- Festschreibung


def finalize_problems(db: Session, inv: Invoice, org: Any) -> list[str]:
    """Zusätzliche Pflichtangaben einer Rechnung über Erlöse (§ 14 Abs. 4 UStG); leere Liste, wenn alles da ist."""
    problems: list[str] = []
    if not (org.tax_number or org.vat_id):
        problems.append(
            "Für Rechnungen über Erlöse fehlt die Steuernummer oder USt-IdNr. des Vereins (sys → Organisation)."
        )
    recipient = db.get(Contact, inv.recipient_contact_id)
    if recipient is not None and not (recipient.street and recipient.postal_code and recipient.city):
        problems.append("Die Anschrift des Empfängers ist unvollständig (Straße, PLZ und Ort).")
    if not inv.lines:
        problems.append("Die Rechnung hat keine Positionen.")
    return problems


def texts_for_snapshot(inv: Invoice) -> dict[str, str]:
    """Texte des Entwurfs in der Form der Textbausteine (``title`` = Betreff), für Prüfung und Momentaufnahme."""
    t = {**DEFAULT_TEXTS, **(inv.draft_texts or {})}
    return {
        "title": t["subject"],
        "line_label": "",
        "intro": t["intro"],
        "closing": t["closing"],
        "payment_note": t["payment_note"],
    }
