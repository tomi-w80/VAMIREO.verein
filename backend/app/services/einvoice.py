"""E-Rechnung zu Rechnungen über Erlöse (Phase 0.3.8, Festlegung S-5 vom 22.12.2026, ADR 0003).

Ablauf:

* Beim **Festschreiben** einer Rechnung über Erlöse mit gewähltem Format entsteht aus der Momentaufnahme das XML
  (XRechnung bzw. ZUGFeRD EN 16931). Das Prüfwerkzeug der KoSIT prüft es; nur eine angenommene Datei wird mit dem
  Prüfbericht archiviert. Fehlen Angaben, lehnt das Prüfwerkzeug ab oder ist es nicht erreichbar, wird die
  Rechnung **nicht** festgeschrieben (die Transaktion wird zurückgerollt, die Nummer bleibt frei).
* Beim **Stornieren** einer solchen Rechnung entsteht ebenso eine Gutschrift (Typ 381) mit Verweis auf die
  Rechnung.
* Beim Abruf des PDF bettet ZUGFeRD das archivierte XML ein (``document_pdf``); beim Versand per E-Mail hängt
  XRechnung das XML zusätzlich zum PDF an (``delivery``).

Beitragsrechnungen erhalten nie eine E-Rechnung (S-5).
"""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.domain import einvoice as dom
from app.models import EInvoiceDocument, Invoice, InvoiceCancellation
from app.services import einvoice_validator
from app.services.audit import Actor

#: Höchstens so viele Meldungen des Prüfwerkzeugs in der Fehlermeldung (der Rest steht im Bericht)
MAX_MESSAGES = 5

_GERMANY = {"", "de", "deu", "deutschland", "germany", "bundesrepublik deutschland", "brd"}


def country_code(value: str | None) -> str | None:
    """Ländercode (ISO 3166-1 alpha-2) aus dem freien Feld „Land“; ``None``, wenn er sich nicht ableiten lässt."""
    v = (value or "").strip()
    if v.casefold() in _GERMANY:
        return "DE"
    if len(v) == 2 and v.isalpha():
        return v.upper()
    return None


def _party_name(snap: dict[str, Any]) -> str:
    if snap.get("kind") == "person":
        return " ".join(p for p in (snap.get("first_name"), snap.get("last_name")) if p)
    return str(snap.get("last_name") or "")


def _seller(issuer: dict[str, Any]) -> dom.Seller:
    register = " ".join(p for p in (issuer.get("register_number"), issuer.get("register_court")) if p) or None
    return dom.Seller(
        name=issuer.get("name") or "",
        street=issuer.get("street"),
        postal_code=issuer.get("postal_code"),
        city=issuer.get("city"),
        country=issuer.get("country") or "DE",
        email=issuer.get("email"),
        phone=issuer.get("phone"),
        contact_name=issuer.get("contact_name"),
        vat_id=issuer.get("vat_id"),
        tax_number=issuer.get("tax_number"),
        register=register,
        iban=issuer.get("iban"),
        bic=issuer.get("bic"),
        account_holder=issuer.get("bank_account_holder"),
    )


def build(inv: Invoice, cancellation: InvoiceCancellation | None = None) -> tuple[dom.EInvoice, dict[str, str]]:
    """E-Rechnung aus der Momentaufnahme einer festgeschriebenen Rechnung (bzw. Gutschrift zum Storno) und
    die vorab erkennbar fehlenden Angaben."""
    assert inv.einvoice_format and inv.number and inv.issue_date
    recipient = inv.recipient_snapshot or {}
    texts = inv.text_snapshot or {}
    issuer = (cancellation.layout_snapshot or {}).get("issuer") if cancellation else None
    seller = _seller(issuer or inv.issuer_snapshot or {})
    country = country_code(recipient.get("country"))
    buyer = dom.Party(
        name=_party_name(recipient),
        street=recipient.get("street"),
        postal_code=recipient.get("postal_code"),
        city=recipient.get("city"),
        country=country or "DE",
        email=inv.einvoice_email or recipient.get("email"),
        line_two=recipient.get("district"),
    )
    taxes = [
        dom.EInvoiceTax(
            category=g["category"],
            rate=Decimal(g["rate"]),
            net=Decimal(g["net"]),
            tax=Decimal(g["tax"]),
            note=g.get("note"),
        )
        for g in (inv.tax_summary or [])
    ]
    lines = [
        dom.EInvoiceLine(
            position=x.position,
            name=x.label,
            detail=x.detail,
            quantity=x.quantity,
            unit=x.unit,
            unit_price=x.unit_price,
            net=x.net_amount,
            tax_category=x.tax_category,
            tax_rate=x.tax_rate,
        )
        for x in inv.lines
    ]
    common: dict[str, Any] = {
        "format": inv.einvoice_format,
        "seller": seller,
        "buyer": buyer,
        "buyer_reference": inv.buyer_reference,
        "period_start": inv.period_start,
        "period_end": inv.period_end,
        "lines": lines,
        "taxes": taxes,
        "net_total": inv.base_amount,
        "tax_total": inv.tax_total,
        "grand_total": inv.total,
    }
    if cancellation is None:
        e = dom.EInvoice(
            type_code=dom.INVOICE,
            number=inv.number,
            issue_date=inv.issue_date,
            due_date=inv.due_date,
            payment_terms=texts.get("payment_term"),
            payment_reference=inv.payment_reference,
            notes=[t for t in (texts.get("title"),) if t],
            **common,
        )
    else:
        e = dom.EInvoice(
            type_code=dom.CREDIT_NOTE,
            number=cancellation.number,
            issue_date=cancellation.issue_date,
            preceding_number=inv.number,
            preceding_date=inv.issue_date,
            notes=[f"Storno der Rechnung {inv.number}. Grund: {cancellation.reason}"],
            **common,
        )
    problems = dom.missing(e)
    if country is None:
        problems["buyer.country"] = (
            "Empfänger: Das Land lässt sich keinem Ländercode zuordnen. Bitte als Ländercode angeben (z. B. AT)."
        )
    return e, problems


def archived(db: Session, invoice_id: uuid.UUID, kind: str) -> EInvoiceDocument | None:
    return db.execute(
        select(EInvoiceDocument).where(EInvoiceDocument.invoice_id == invoice_id, EInvoiceDocument.kind == kind)
    ).scalar_one_or_none()


def _reject(message: str, details: list[str], code: str) -> Exception:
    return bad_request(message + (" " + " ".join(details) if details else ""), code=code)


def create(
    db: Session, inv: Invoice, actor: Actor, cancellation: InvoiceCancellation | None = None
) -> EInvoiceDocument:
    """E-Rechnung erzeugen, prüfen und archivieren. Wirft einen Fehler (400), wenn das nicht gelingt – der Aufrufer
    darf die Rechnung dann nicht festschreiben bzw. stornieren."""
    what = "die Gutschrift zum Storno" if cancellation else "die E-Rechnung"
    e, problems = build(inv, cancellation)
    if problems:
        raise _reject(f"Für {what} fehlen Angaben:", list(problems.values()), "einvoice_incomplete")
    xml = dom.build_cii(e)
    try:
        result = einvoice_validator.validate(xml)
    except einvoice_validator.ValidatorUnavailable as exc:
        raise _reject(
            f"{exc} Ohne Prüfung wird {what} nicht erstellt; bitte später erneut versuchen.",
            [],
            "einvoice_validator_unavailable",
        ) from exc
    if not result.accepted:
        messages = [f"[{m.code}] {m.text}" if m.code else m.text for m in result.errors[:MAX_MESSAGES]]
        more = len(result.errors) - len(messages)
        if more > 0:
            messages.append(f"(und {more} weitere)")
        raise _reject(f"Das Prüfwerkzeug hat {what} abgelehnt:", messages or ["(ohne Meldung)"], "einvoice_rejected")
    doc = EInvoiceDocument(
        invoice_id=inv.id,
        kind="cancellation" if cancellation else "invoice",
        format=e.format,
        number=e.number,
        xml=xml,
        sha256=hashlib.sha256(xml).hexdigest(),
        report=result.report,
        validator=(result.engine or "KoSIT Validator")[:100],
        created_by=actor.user_id,
    )
    db.add(doc)
    db.flush()
    return doc


def filename(doc: EInvoiceDocument) -> str:
    return f"{doc.number}.xml"
