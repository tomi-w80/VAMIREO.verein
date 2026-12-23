"""Versand festgeschriebener Rechnungen und Stornos (B-13 vom 21.12.2026, Version 0.3.4).

Festlegung: Wer eine gültige E-Mail-Adresse hat, erhält das Dokument als PDF per E-Mail; alle anderen kommen auf die
**Druckliste** für den Postversand (Sammel-PDF zum Drucken, danach „als versendet markieren“).

Ablauf:

1. ``request`` legt einen Versand an (Kanal und Adresse werden beim Anstoßen festgelegt) – schnell, auch für viele
   Rechnungen auf einmal.
2. ``process_pending`` bereitet ihn im Hintergrund vor (Celery, sofort angestoßen und minütlich als Rückfall): PDF aus
   dem Archiv (``rendered_documents``), bei E-Mail ein Auftrag in der zentralen Outbox mit dem PDF als Anhang. Die
   Outbox übernimmt Zustellung, Wiederholungen und Fehlermeldung an die Administration (TA-M03).

Schutz gegen Doppelversand: Je Dokument höchstens ein Erstversand (Unique-Index auf ``sequence``); der Outbox-Auftrag
trägt den Schlüssel ``invoice-delivery:<id>``, ein wiederholter Lauf erzeugt also keine zweite E-Mail. Erneutes
Versenden ist eine bewusste Handlung und legt einen weiteren Versand an.

Ein Storno wird nur versendet, wenn die Rechnung selbst hinausgegangen ist (E-Mail in der Outbox oder als gedruckt
markiert). Wird eine Rechnung storniert, deren Versand noch vorbereitet wird oder noch auf der Druckliste steht, nimmt
die Anwendung diesen Versand zurück.
"""

import logging
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict
from app.core.time import utcnow
from app.domain import sepa
from app.models import Contact, EmailMessage, Invoice, InvoiceCancellation, InvoiceDelivery
from app.services import audit, document_pdf, einvoice, outbox, smtp, templates
from app.services.audit import Actor
from app.services.documents import format_date, format_euro

log = logging.getLogger(__name__)

Kind = Literal["invoice", "cancellation"]
Channel = Literal["email", "print"]

# Eine Adresse, keine Liste und keine Kopfzeilen-Sonderzeichen (Importwerte werden nicht stillschweigend bereinigt)
_EMAIL = re.compile(r"[^@\s,;<>\"()\[\]]+@[^@\s,;<>\"()\[\]]+\.[^@\s,;<>\"()\[\]]+")

#: Ein Versand dieser Zustände gilt als „hinausgegangen“ (Voraussetzung für den Versand des Stornos)
SENT = ("queued", "printed")
#: Ein Versand dieser Zustände ist noch nicht abgeschlossen; solange gibt es keinen weiteren
OPEN = ("pending", "print_open")
#: Ein zurückgenommener oder gescheiterter Versand zählt nicht: das Dokument gilt wieder als „noch zu versenden“
NOT_COUNTING = ("withdrawn", "failed")
TEMPLATE_KEYS = {"invoice": "rechnung_versand", "cancellation": "storno_versand"}
REASON_NO_EMAIL = "keine E-Mail-Adresse"
REASON_INVALID_EMAIL = "E-Mail-Adresse ungültig"
REASON_CHOSEN = "Post ausdrücklich gewählt"


def valid_email(value: str | None) -> str | None:
    """Die Adresse, wenn sie als einzelne E-Mail-Adresse verwendbar ist, sonst None."""
    if not value:
        return None
    clean = value.strip()
    return clean if len(clean) <= 320 and _EMAIL.fullmatch(clean) else None


@dataclass(frozen=True)
class Route:
    channel: Channel
    to_address: str | None
    reason: str | None


def route_for(recipient: Contact, choice: Channel | None = None, einvoice_email: str | None = None) -> Route:
    """Versandweg nach B-13: E-Mail, wenn eine gültige Adresse hinterlegt ist, sonst Druckliste. Bei einer
    E-Rechnung (0.3.8) geht sie an die dafür angegebene Adresse, sonst an die allgemeine."""
    address = valid_email(einvoice_email) or valid_email(recipient.email)
    if choice == "print":
        return Route("print", None, REASON_CHOSEN)
    if address:
        return Route("email", address, None)
    if choice == "email":
        raise bad_request("Für den Empfänger ist keine gültige E-Mail-Adresse hinterlegt.", code="no_email_address")
    return Route("print", None, REASON_INVALID_EMAIL if (recipient.email or "").strip() else REASON_NO_EMAIL)


def smtp_ready(db: Session) -> bool:
    cfg = smtp.get_config(db)
    return bool(cfg.enabled and cfg.host and cfg.from_address)


def _deliveries(db: Session, invoice_id: uuid.UUID, kind: str) -> list[InvoiceDelivery]:
    return list(
        db.execute(
            select(InvoiceDelivery)
            .where(InvoiceDelivery.invoice_id == invoice_id, InvoiceDelivery.kind == kind)
            .order_by(InvoiceDelivery.sequence)
        ).scalars()
    )


def was_sent(db: Session, invoice_id: uuid.UUID) -> bool:
    return bool(
        db.execute(
            select(
                exists().where(
                    InvoiceDelivery.invoice_id == invoice_id,
                    InvoiceDelivery.kind == "invoice",
                    InvoiceDelivery.status.in_(SENT),
                )
            )
        ).scalar()
    )


def sendable_problem(db: Session, inv: Invoice, kind: str) -> str | None:
    """Warum das Dokument nicht versendet werden kann, sonst None."""
    if kind == "invoice":
        if inv.status != "finalized":
            return "Versendet werden nur festgeschriebene, nicht stornierte Rechnungen."
        return None
    if inv.status != "cancelled":
        return "Für diese Rechnung gibt es kein Storno."
    if not was_sent(db, inv.id):
        return "Das Storno wird nur versendet, wenn die Rechnung selbst versendet wurde."
    return None


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind = "invoice"
    #: None = automatisch nach B-13 (E-Mail, sonst Druckliste)
    channel: Channel | None = None
    #: bewusst erneut versenden, obwohl schon ein Versand besteht
    resend: bool = False


def request(
    db: Session, inv: Invoice, kind: str, actor: Actor, *, channel: Channel | None = None, resend: bool = False
) -> InvoiceDelivery:
    """Versand anlegen. Der Aufrufer committet; vorbereitet wird im Hintergrund (``process_pending``)."""
    db.execute(select(Invoice.id).where(Invoice.id == inv.id).with_for_update())
    if problem := sendable_problem(db, inv, kind):
        raise bad_request(problem, code="not_sendable")
    existing = _deliveries(db, inv.id, kind)
    if any(d.status in OPEN for d in existing):
        raise conflict("Der Versand dieses Dokuments wird noch vorbereitet oder steht auf der Druckliste.")
    if any(d.status not in NOT_COUNTING for d in existing) and not resend:
        raise conflict("Das Dokument wurde bereits versendet. Für einen weiteren Versand „Erneut versenden“ wählen.")
    recipient = db.get(Contact, inv.recipient_contact_id)
    assert recipient is not None
    route = route_for(recipient, channel, inv.einvoice_email)
    if route.channel == "email" and not smtp_ready(db):
        raise bad_request(
            "Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail). Bitte zuerst einrichten oder den Postweg "
            "wählen.",
            code="smtp_not_ready",
        )
    sequence = (existing[-1].sequence + 1) if existing else 1
    delivery = InvoiceDelivery(
        invoice_id=inv.id,
        kind=kind,
        sequence=sequence,
        channel=route.channel,
        status="pending",
        to_address=route.to_address,
        reason=route.reason,
        requested_by=actor.user_id,
    )
    savepoint = db.begin_nested()
    try:
        db.add(delivery)
        db.flush()
    except IntegrityError:
        savepoint.rollback()
        raise conflict("Das Dokument wird gerade schon versendet.") from None
    savepoint.commit()
    audit.record(
        db,
        "invoice.delivery.requested",
        actor,
        object_type="invoice",
        object_id=inv.id,
        details={"kind": kind, "channel": route.channel, "sequence": sequence, "number": inv.number},
    )
    return delivery


# ----------------------------------------------------------------------------------------------- Sammelversand


@dataclass
class Candidate:
    invoice: Invoice
    kind: str
    route: Route


def candidates(db: Session, invoice_ids: Iterable[uuid.UUID] | None = None) -> list[Candidate]:
    """Noch zu versendende Dokumente (``unsent_filter``). Mit ``invoice_ids`` nur diese Rechnungen."""
    stmt = select(Invoice).where(unsent_filter())
    if invoice_ids is not None:
        stmt = stmt.where(Invoice.id.in_(list(invoice_ids)))
    result: list[Candidate] = []
    for inv in db.execute(stmt.order_by(Invoice.number)).scalars():
        recipient = db.get(Contact, inv.recipient_contact_id)
        assert recipient is not None
        kind = "invoice" if inv.status == "finalized" else "cancellation"
        result.append(Candidate(inv, kind, route_for(recipient, None, inv.einvoice_email)))
    return result


def unsent_filter() -> ColumnElement[bool]:
    """SQL-Bedingung für „noch zu versenden“: festgeschriebene Rechnung ohne zählenden Versand bzw. Storno einer
    versendeten Rechnung ohne zählenden Versand des Stornos."""

    def counted(kind: str, statuses: tuple[str, ...] | None = None) -> ColumnElement[bool]:
        cond = [InvoiceDelivery.invoice_id == Invoice.id, InvoiceDelivery.kind == kind]
        cond.append(InvoiceDelivery.status.in_(statuses) if statuses else InvoiceDelivery.status.not_in(NOT_COUNTING))
        return select(InvoiceDelivery.id).where(*cond).exists()

    return ((Invoice.status == "finalized") & ~counted("invoice")) | (
        (Invoice.status == "cancelled") & counted("invoice", SENT) & ~counted("cancellation")
    )


# ------------------------------------------------------------------------------------------------ Vorbereitung


def _filename(number: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", number).strip("._") + ".pdf"


def _payment_note(inv: Invoice) -> str:
    texts = inv.text_snapshot or {}
    issuer = inv.issuer_snapshot or {}
    due = format_date(inv.due_date) if inv.due_date else ""
    if texts.get("payment_method") == "transfer" and issuer.get("iban"):
        holder = issuer.get("bank_account_holder") or issuer.get("name") or ""
        return (
            f"Bitte überweisen Sie den Betrag bis zum {due} auf das Konto IBAN {sepa.format_iban(issuer['iban'])} "
            f"({holder}), Verwendungszweck: {inv.payment_reference}. Mit dem GiroCode in der Rechnung geht das auch "
            "per Banking-App."
        )
    if texts.get("payment_method") == "direct_debit":
        return (
            f"Der Betrag wird am {due} per SEPA-Lastschrift von Ihrem Konto {texts.get('debit_iban_masked') or ''} "
            f"eingezogen (Mandatsreferenz {texts.get('mandate_reference') or ''}, Gläubiger-ID "
            f"{texts.get('creditor_id') or ''}). Bitte sorgen Sie für ausreichende Deckung."
        )
    term = texts.get("payment_term") or ""
    return f"Zahlungsart: {term}. Fällig am {due}." if term else f"Fällig am {due}."


def _recipient_name(inv: Invoice) -> str:
    snap = inv.recipient_snapshot or {}
    if snap.get("kind") == "person":
        return " ".join(p for p in (snap.get("title"), snap.get("first_name"), snap.get("last_name")) if p)
    return str(snap.get("last_name") or "")


def _mail_values(db: Session, inv: Invoice, kind: str) -> dict[str, str | None]:
    member = (inv.recipient_snapshot or {}).get("member") or {}
    values: dict[str, str | None] = {
        "name": _recipient_name(inv),
        "mitgliedsnummer": member.get("number") or (inv.recipient_snapshot or {}).get("number"),
        "dokument": (inv.text_snapshot or {}).get("document_title"),
        "rechnungsnummer": inv.number,
        "betrag": format_euro(inv.total),
        "faelligkeit": format_date(inv.due_date) if inv.due_date else None,
        "zahlungshinweis": _payment_note(inv) if kind == "invoice" else None,
    }
    if kind == "cancellation":
        c = db.execute(select(InvoiceCancellation).where(InvoiceCancellation.invoice_id == inv.id)).scalar_one()
        values["stornonummer"] = c.number
    return values


class _Withdraw(Exception):
    pass


def _prepare(db: Session, d: InvoiceDelivery) -> None:
    inv = db.get(Invoice, d.invoice_id)
    assert inv is not None
    if d.kind == "invoice" and inv.status != "finalized":
        raise _Withdraw("Rechnung inzwischen storniert")
    doc = document_pdf.archived_pdf(db, inv, d.kind)
    if d.channel == "print":
        d.status = "print_open"
        return
    assert d.to_address is not None
    attachments = [smtp.Attachment(_filename(doc.number), "application/pdf", doc.content)]
    # XRechnung (0.3.8): das geprüfte XML ist die eigentliche Rechnung, das PDF die lesbare Fassung. ZUGFeRD trägt
    # das XML bereits im PDF.
    e = einvoice.archived(db, inv.id, d.kind)
    if e is not None and e.format == "xrechnung":
        attachments.append(smtp.Attachment(einvoice.filename(e), "application/xml", e.xml))
    message_id = outbox.queue_mail(
        db,
        TEMPLATE_KEYS[d.kind],
        d.to_address,
        _mail_values(db, inv, d.kind),
        ("invoice", str(inv.id)),
        idempotency_key=f"invoice-delivery:{d.id}",
        created_by_user_id=d.requested_by,
        attachments=tuple(attachments),
    )
    if message_id is None:  # schon vorhanden (z. B. nach einem abgebrochenen Lauf)
        message_id = db.execute(
            select(EmailMessage.id).where(EmailMessage.idempotency_key == f"invoice-delivery:{d.id}")
        ).scalar_one()
    d.email_message_id = message_id
    d.status = "queued"


def process_pending(db: Session, limit: int | None = None, only: uuid.UUID | None = None) -> dict[str, int]:
    """Wartende Versände vorbereiten, je Versand in einer eigenen Transaktion. Parallel laufende Worker überspringen
    gesperrte Zeilen. Gibt die Zahl der vorbereiteten, zurückgenommenen und fehlgeschlagenen Versände zurück."""
    counts = {"queued": 0, "print": 0, "withdrawn": 0, "failed": 0}
    done = 0
    while limit is None or done < limit:
        d = db.execute(
            select(InvoiceDelivery)
            .where(InvoiceDelivery.status == "pending", *([InvoiceDelivery.id == only] if only else []))
            .order_by(InvoiceDelivery.requested_at, InvoiceDelivery.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if d is None:
            break
        done += 1
        savepoint = db.begin_nested()
        try:
            _prepare(db, d)
        except _Withdraw as exc:
            savepoint.rollback()
            d.status, d.error, d.withdrawn_at = "withdrawn", str(exc), utcnow()
            counts["withdrawn"] += 1
        except templates.TemplateError as exc:
            savepoint.rollback()
            d.status, d.error = "failed", f"E-Mail-Vorlage nicht verwendbar: {exc}"[:500]
            counts["failed"] += 1
        except Exception:  # noqa: BLE001 – ein fehlerhaftes Dokument darf den übrigen Versand nicht aufhalten
            savepoint.rollback()
            log.exception("Versand konnte nicht vorbereitet werden", extra={"delivery": str(d.id)})
            d.status, d.error = "failed", "Das PDF oder die E-Mail konnte nicht erzeugt werden (Protokoll prüfen)."
            counts["failed"] += 1
        else:
            savepoint.commit()
            counts["queued" if d.status == "queued" else "print"] += 1
        d.processed_at = utcnow()
        if d.status == "failed":
            audit.record(
                db,
                "invoice.delivery.failed",
                audit.SYSTEM,
                object_type="invoice",
                object_id=d.invoice_id,
                details={"kind": d.kind, "sequence": d.sequence},
                system=True,
            )
        db.commit()
    return counts


# --------------------------------------------------------------------------------------------------- Druckliste


def withdraw_open(db: Session, inv: Invoice, actor: Actor, reason: str) -> int:
    """Offene Versände einer Rechnung zurücknehmen (z. B. beim Storno). Gibt die Anzahl zurück."""
    rows = list(
        db.execute(
            select(InvoiceDelivery)
            .where(
                InvoiceDelivery.invoice_id == inv.id,
                InvoiceDelivery.kind == "invoice",
                InvoiceDelivery.status.in_(OPEN),
            )
            .with_for_update()
        ).scalars()
    )
    for d in rows:
        d.status, d.error, d.withdrawn_at, d.withdrawn_by = "withdrawn", reason, utcnow(), actor.user_id
    return len(rows)


def mark_printed(db: Session, deliveries: list[InvoiceDelivery], actor: Actor) -> int:
    count = 0
    now = utcnow()
    for d in deliveries:
        if d.status != "print_open":
            continue
        d.status, d.printed_at, d.printed_by = "printed", now, actor.user_id
        count += 1
        audit.record(
            db,
            "invoice.delivery.printed",
            actor,
            object_type="invoice",
            object_id=d.invoice_id,
            details={"kind": d.kind, "sequence": d.sequence},
        )
    return count


def withdraw(db: Session, d: InvoiceDelivery, actor: Actor) -> None:
    if d.status != "print_open":
        raise conflict("Nur Einträge der offenen Druckliste lassen sich herausnehmen.")
    d.status, d.withdrawn_at, d.withdrawn_by = "withdrawn", utcnow(), actor.user_id
    d.error = "von der Druckliste genommen"
    audit.record(
        db,
        "invoice.delivery.withdrawn",
        actor,
        object_type="invoice",
        object_id=d.invoice_id,
        details={"kind": d.kind, "sequence": d.sequence},
    )


def combined_pdf(db: Session, deliveries: list[InvoiceDelivery]) -> bytes:
    """Sammel-PDF der archivierten Dokumente in der gegebenen Reihenfolge."""
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for d in deliveries:
        inv = db.get(Invoice, d.invoice_id)
        assert inv is not None
        doc = document_pdf.archived_pdf(db, inv, d.kind)
        writer.append(PdfReader(BytesIO(doc.content)))
    writer.add_metadata({"/Title": "Druckliste", "/Producer": "VAMIREO.verein"})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------------ Anzeige


STATE_LABELS = {
    "pending": "wird vorbereitet",
    "email_waiting": "E-Mail in Warteschlange",
    "email_sent": "per E-Mail versendet",
    "email_failed": "E-Mail fehlgeschlagen",
    "print_open": "auf der Druckliste",
    "printed": "per Post versendet",
    "withdrawn": "zurückgenommen",
    "failed": "Vorbereitung fehlgeschlagen",
}


def state_of(d: InvoiceDelivery, message_status: str | None) -> str:
    if d.status != "queued":
        return d.status
    if message_status == "an_smtp_uebergeben":
        return "email_sent"
    if message_status in ("fehlgeschlagen", "abgebrochen"):
        return "email_failed"
    return "email_waiting"


def deliveries_for(db: Session, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[tuple[InvoiceDelivery, str]]]:
    """Versände je Rechnung mit abgeleitetem Zustand (inkl. Stand der Outbox), älteste zuerst."""
    result: dict[uuid.UUID, list[tuple[InvoiceDelivery, str]]] = {}
    if not invoice_ids:
        return result
    rows = db.execute(
        select(InvoiceDelivery, EmailMessage.status)
        .outerjoin(EmailMessage, EmailMessage.id == InvoiceDelivery.email_message_id)
        .where(InvoiceDelivery.invoice_id.in_(invoice_ids))
        .order_by(InvoiceDelivery.kind.desc(), InvoiceDelivery.sequence)
    ).all()
    for d, msg_status in rows:
        result.setdefault(d.invoice_id, []).append((d, state_of(d, msg_status)))
    return result


def pending_count(db: Session) -> int:
    return int(
        db.execute(
            select(func.count()).select_from(InvoiceDelivery).where(InvoiceDelivery.status == "pending")
        ).scalar_one()
    )


def print_open_count(db: Session) -> int:
    return int(
        db.execute(
            select(func.count()).select_from(InvoiceDelivery).where(InvoiceDelivery.status == "print_open")
        ).scalar_one()
    )
