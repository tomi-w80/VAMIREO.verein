"""PDF der festgeschriebenen Rechnungen und Stornos (V-B-06, S-4, B-14, ADR 0003).

Grundlage ist allein die Momentaufnahme der Festschreibung (Empfänger, Verein, Texte, Briefpapier und Satzspiegel);
spätere Änderungen an Stammdaten, Textbausteinen oder Briefpapier wirken nicht zurück. WeasyPrint setzt den Inhalt
lokal als PDF, pypdf legt ihn auf das Briefpapier des Vereins. Externe Ressourcen werden nie geladen: Der
Abrufer lässt nur eingebettete ``data:``-Adressen zu (V-G-04).

Das PDF entsteht beim ersten Abruf und wird danach unverändert archiviert (``rendered_documents``); jeder weitere
Abruf liefert dieselben Bytes.
"""

import hashlib
import html
import io
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import segno.helpers
from drafthorse.pdf import attach_xml
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from weasyprint import HTML
from weasyprint.urls import URLFetcher

from app.domain import contributions as dom
from app.domain import revenue as revdom
from app.domain import sepa
from app.models import EInvoiceDocument, Invoice, InvoiceCancellation, Letterhead, RenderedDocument
from app.services.documents import format_date, format_euro
from app.services.letterhead import DocumentLayout

_COUNTRIES = {
    "AT": "ÖSTERREICH",
    "BE": "BELGIEN",
    "CH": "SCHWEIZ",
    "CZ": "TSCHECHIEN",
    "DK": "DÄNEMARK",
    "ES": "SPANIEN",
    "FR": "FRANKREICH",
    "IT": "ITALIEN",
    "LU": "LUXEMBURG",
    "NL": "NIEDERLANDE",
    "PL": "POLEN",
}


@dataclass
class Position:
    label: str
    amount: Decimal
    detail: str | None = None


@dataclass
class LineRow:
    """Position einer Rechnung über Erlöse (0.3.5): Menge × Einzelpreis, Steuer, Betrag netto."""

    position: int
    label: str
    detail: str | None
    quantity: Decimal
    unit: str | None
    unit_price: Decimal
    tax: str
    amount: Decimal


@dataclass
class DocumentData:
    """Alles, was auf dem Dokument steht – bereits aus der Momentaufnahme aufgelöst."""

    title: str
    number: str
    issue_date: date
    recipient: dict[str, Any]
    issuer: dict[str, Any]
    layout: DocumentLayout
    info: list[tuple[str, str]] = field(default_factory=list)
    subject: str = ""
    intro: str = ""
    positions: list[Position] = field(default_factory=list)
    total_label: str = "Gesamtbetrag"
    total: Decimal = Decimal("0.00")
    payment_note: str = ""
    #: Überweisung: Verwendungszweck, Fälligkeit und GiroCode (B-14)
    transfer_reference: str | None = None
    #: Lastschrift (0.4.2): Mandatsreferenz, Gläubiger-ID, maskierte IBAN; Einzug am Fälligkeitstag
    debit: dict[str, str] | None = None
    due_date: date | None = None
    closing: str = ""
    #: Rechnung über Erlöse (0.3.5): Positionen mit Steuer, Summenzeilen und Steuerhinweise statt ``positions``
    lines: list[LineRow] = field(default_factory=list)
    totals: list[tuple[str, Decimal]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: Brief ohne Positionen und Zahlungsangaben, z. B. Rundschreiben (0.7.4); ohne Titel keine Überschrift
    letter_only: bool = False


# ------------------------------------------------------------------------------------------------- Bausteine


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _text(value: str) -> str:
    """Klartext der Textbausteine: Leerzeilen trennen Absätze, Zeilenumbrüche bleiben erhalten."""
    blocks = [b.strip() for b in (value or "").replace("\r\n", "\n").split("\n\n")]
    return "".join(f"<p>{'<br>'.join(_e(line) for line in b.split(chr(10)))}</p>" for b in blocks if b)


def address_lines(snapshot: dict[str, Any]) -> list[str]:
    """Anschrift nach DIN 5008 aus der Momentaufnahme des Empfängers."""
    lines: list[str] = []
    if snapshot.get("kind") == "person":
        if snapshot.get("salutation"):
            lines.append(snapshot["salutation"])
        name = " ".join(p for p in (snapshot.get("title"), snapshot.get("first_name"), snapshot.get("last_name")) if p)
        lines.append(name)
    else:
        lines.append(snapshot.get("last_name") or "")
    if snapshot.get("name_addition"):
        lines.append(snapshot["name_addition"])
    if snapshot.get("street"):
        lines.append(snapshot["street"])
    # Ortsteil hinter dem Ort, z. B. „01234 Teststadt OT Probedorf“ (ab 0.3.7)
    place = " ".join(p for p in (snapshot.get("postal_code"), snapshot.get("city"), snapshot.get("district")) if p)
    if place:
        lines.append(place)
    country = (snapshot.get("country") or "DE").upper()
    if country != "DE":
        lines.append(_COUNTRIES.get(country, country))
    return [line for line in lines if line]


def _sender_line(issuer: dict[str, Any]) -> str:
    place = " ".join(p for p in (issuer.get("postal_code"), issuer.get("city")) if p)
    return " · ".join(p for p in (issuer.get("name"), issuer.get("street"), place) if p)


def girocode_svg(issuer: dict[str, Any], amount: Decimal, reference: str) -> str | None:
    """GiroCode (EPC-QR-Code) als eingebettetes SVG; ``None``, wenn keine Bankverbindung vorliegt."""
    iban = issuer.get("iban")
    if not iban or amount <= 0:
        return None
    qr = segno.helpers.make_epc_qr(
        name=(issuer.get("bank_account_holder") or issuer.get("name") or "")[:70],
        iban=sepa.normalize(iban),
        amount=amount,
        text=reference[:140],
        bic=issuer.get("bic") or None,
    )
    return str(qr.svg_data_uri(border=0, dark="#000000"))


def _css(layout: DocumentLayout, with_letterhead: bool) -> str:
    head_height = layout.body_top - layout.address_top
    own_frame = (
        ""
        if with_letterhead
        else """
        @page :first { @top-left { content: element(issuer); vertical-align: bottom; padding-bottom: 6mm; } }
        @page { @bottom-left { content: element(footer); vertical-align: top; padding-top: 4mm; } }
        """
    )
    return f"""
    @page {{
        size: A4 portrait;
        margin: {layout.follow_top}mm {layout.margin_right}mm {layout.margin_bottom}mm {layout.margin_left}mm;
        @top-right {{ content: "Seite " counter(page) " von " counter(pages); font-size: 8pt;
                      vertical-align: bottom; padding-bottom: 4mm; }}
    }}
    @page :first {{
        margin-top: {layout.address_top}mm;
        @top-right {{ content: none; }}
    }}
    {own_frame}
    html {{ font-family: "DejaVu Sans", sans-serif; font-size: 10pt; line-height: 1.35; color: #000; }}
    p {{ margin: 0 0 3mm 0; }}
    .issuer {{ position: running(issuer); font-size: 13pt; font-weight: bold; }}
    .footer {{ position: running(footer); font-size: 7.5pt; color: #333; width: 100%; }}
    .footer td {{ vertical-align: top; padding-right: 6mm; }}
    .head {{ position: relative; height: {head_height}mm; }}
    .address {{ position: absolute; left: 0; top: 0; width: 85mm; }}
    .sender {{ font-size: 7pt; border-bottom: 0.3pt solid #000; padding-bottom: 0.5mm; margin-bottom: 3mm; }}
    .info {{ position: absolute; right: 0; top: 0; width: 75mm; border-collapse: collapse; font-size: 9pt; }}
    .info td {{ padding: 0 0 1mm 0; vertical-align: top; }}
    .info td.value {{ text-align: right; white-space: nowrap; padding-left: 3mm; }}
    h1 {{ font-size: 13pt; margin: 0 0 1mm 0; }}
    .subject {{ font-weight: bold; margin-bottom: 5mm; }}
    table.positions {{ width: 100%; border-collapse: collapse; margin: 4mm 0 5mm 0; }}
    .positions th {{ text-align: left; border-bottom: 0.6pt solid #000; padding: 1mm 0; font-size: 9pt; }}
    .positions td {{ padding: 1.5mm 0; border-bottom: 0.3pt solid #999; vertical-align: top; }}
    .positions .num {{ text-align: right; white-space: nowrap; padding-left: 4mm; }}
    .positions .detail {{ font-size: 8.5pt; color: #333; }}
    .positions tfoot td {{ font-weight: bold; border-bottom: none; border-top: 0.6pt solid #000; }}
    .positions .pos {{ width: 9mm; }}
    .lines tfoot tr.sub td {{ font-weight: normal; border-top: none; padding: 0.6mm 0; }}
    .lines tfoot tr.sub:first-child td {{ border-top: 0.6pt solid #000; padding-top: 1.5mm; }}
    .lines tfoot tr.grand td {{ border-top: 0.6pt solid #000; }}
    .tax-note {{ font-size: 9pt; }}
    .pay {{ display: table; width: 100%; margin: 4mm 0 5mm 0; page-break-inside: avoid;
            border: 0.4pt solid #666; padding: 3mm; }}
    .pay-text, .pay-qr {{ display: table-cell; vertical-align: top; }}
    .pay-qr {{ width: 34mm; text-align: center; font-size: 7pt; }}
    .pay-qr img {{ width: 30mm; height: 30mm; }}
    .pay h2 {{ font-size: 10pt; margin: 0 0 2mm 0; }}
    .pay table {{ border-collapse: collapse; font-size: 9pt; }}
    .pay td {{ padding: 0 4mm 0.8mm 0; vertical-align: top; }}
    .closing {{ margin-top: 6mm; page-break-inside: avoid; }}
    """


def build_html(d: DocumentData, with_letterhead: bool) -> str:
    issuer = d.issuer
    parts: list[str] = []
    if not with_letterhead:
        parts.append(f'<div class="issuer">{_e(issuer.get("name"))}</div>')
        contact = [_sender_line(issuer)] + [str(issuer[k]) for k in ("phone", "email", "website") if issuer.get(k)]
        bank = [
            str(issuer.get("bank_name") or ""),
            "IBAN " + sepa.format_iban(issuer["iban"]) if issuer.get("iban") else "",
            "BIC " + str(issuer["bic"]) if issuer.get("bic") else "",
        ]
        parts.append(
            '<table class="footer"><tr>'
            f"<td>{'<br>'.join(_e(x) for x in contact if x)}</td>"
            f"<td>{'<br>'.join(_e(x) for x in bank if x)}</td>"
            "</tr></table>"
        )
    sender = (
        f'<div class="sender">{_e(_sender_line(issuer))}</div>' if d.layout.sender_line and _sender_line(issuer) else ""
    )
    recipient = "<br>".join(_e(line) for line in address_lines(d.recipient))
    info = "".join(f'<tr><td>{_e(k)}</td><td class="value">{_e(v)}</td></tr>' for k, v in d.info)
    parts.append(
        f'<div class="head"><div class="address">{sender}<div>{recipient}</div></div>'
        f'<table class="info">{info}</table></div>'
    )
    if d.title or d.number:
        parts.append(f"<h1>{_e(d.title)} {_e(d.number)}</h1>")
    if d.subject:
        parts.append(f'<p class="subject">{_e(d.subject)}</p>')
    parts.append(_text(d.intro))
    if d.letter_only:
        pass
    elif d.lines:
        parts.append(_lines_table(d))
    else:
        parts.append(_positions_table(d))
    parts.append(_text(d.payment_note))
    if d.letter_only:
        pass
    elif d.transfer_reference is not None:
        parts.append(_transfer_block(d))
    elif d.debit is not None:
        parts.append(_debit_block(d))
    if d.closing:
        parts.append(f'<div class="closing">{_text(d.closing)}</div>')
    css = _css(d.layout, with_letterhead)
    return (
        '<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">'
        f"<title>{_e(d.title)} {_e(d.number)}</title><style>{css}</style></head>"
        f"<body>{''.join(parts)}</body></html>"
    )


def format_quantity(q: Decimal) -> str:
    text = f"{q.normalize():f}"
    if "." in text:
        whole, frac = text.split(".")
    else:
        whole, frac = text, ""
    groups = f"{int(whole):,}".replace(",", ".")
    return f"{groups},{frac}" if frac else groups


def _lines_table(d: DocumentData) -> str:
    with_tax = any(t.tax.endswith("USt.") for t in d.lines)
    rows = []
    for x in d.lines:
        calc = f"{format_quantity(x.quantity)}{(' ' + x.unit) if x.unit else ''} × {format_euro(x.unit_price)}"
        detail = "".join(f'<div class="detail">{_e(t)}</div>' for t in (x.detail, calc) if t)
        rows.append(
            f'<tr><td class="pos">{x.position}</td><td>{_e(x.label)}{detail}</td>'
            f'<td class="num">{_e(x.tax)}</td><td class="num">{_e(format_euro(x.amount))}</td></tr>'
        )
    foot = "".join(
        f'<tr class="{"grand" if i == len(d.totals) - 1 else "sub"}"><td></td><td colspan="2">{_e(label)}</td>'
        f'<td class="num">{_e(format_euro(amount))}</td></tr>'
        for i, (label, amount) in enumerate(d.totals)
    )
    notes = "".join(f'<p class="tax-note">{_e(n)}</p>' for n in d.notes)
    amount_head = "Betrag netto" if with_tax else "Betrag"
    return (
        '<table class="positions lines"><thead><tr><th class="pos">Pos.</th><th>Bezeichnung</th>'
        f'<th class="num">Steuer</th><th class="num">{amount_head}</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody><tfoot>{foot}</tfoot></table>{notes}"
    )


def _positions_table(d: DocumentData) -> str:
    rows = "".join(
        f"<tr><td>{_e(p.label)}"
        + (f'<div class="detail">{_e(p.detail)}</div>' if p.detail else "")
        + f'</td><td class="num">{_e(format_euro(p.amount))}</td></tr>'
        for p in d.positions
    )
    return (
        '<table class="positions"><thead><tr><th>Bezeichnung</th><th class="num">Betrag</th></tr></thead>'
        f"<tbody>{rows}</tbody>"
        f'<tfoot><tr><td>{_e(d.total_label)}</td><td class="num">{_e(format_euro(d.total))}</td></tr></tfoot>'
        "</table>"
    )


def _transfer_block(d: DocumentData) -> str:
    issuer = d.issuer
    reference = d.transfer_reference or ""
    rows = [
        ("Kontoinhaber", issuer.get("bank_account_holder") or issuer.get("name")),
        ("IBAN", sepa.format_iban(issuer["iban"]) if issuer.get("iban") else ""),
        ("BIC", issuer.get("bic")),
        ("Kreditinstitut", issuer.get("bank_name")),
        ("Betrag", format_euro(d.total)),
        ("Verwendungszweck", reference),
    ]
    table = "".join(f"<tr><td>{_e(k)}</td><td>{_e(v)}</td></tr>" for k, v in rows if v)
    heading = "Zahlung per Überweisung" + (f" bis zum {format_date(d.due_date)}" if d.due_date else "")
    qr = girocode_svg(issuer, d.total, reference)
    qr_cell = (
        f'<div class="pay-qr"><img src="{qr}" alt="GiroCode"><br>GiroCode – mit der Banking-App scannen</div>'
        if qr
        else ""
    )
    return f'<div class="pay"><div class="pay-text"><h2>{_e(heading)}</h2><table>{table}</table></div>{qr_cell}</div>'


def _debit_block(d: DocumentData) -> str:
    """Vorabinformation zur SEPA-Basislastschrift (F-3): Betrag, Einzugstag, Mandat, Gläubiger-ID, Konto."""
    debit = d.debit or {}
    rows = [
        ("Betrag", format_euro(d.total)),
        ("Einzug am", format_date(d.due_date) if d.due_date else ""),
        ("Ihr Konto", debit.get("debit_iban_masked")),
        ("Mandatsreferenz", debit.get("mandate_reference")),
        ("Gläubiger-ID", debit.get("creditor_id")),
    ]
    table = "".join(f"<tr><td>{_e(k)}</td><td>{_e(v)}</td></tr>" for k, v in rows if v)
    hint = "Bitte sorgen Sie für ausreichende Deckung. Fällt der Tag nicht auf einen Bankarbeitstag, erfolgt der Einzug am folgenden Bankarbeitstag."  # noqa: E501
    return (
        f'<div class="pay"><div class="pay-text"><h2>Zahlung per SEPA-Lastschrift</h2><table>{table}</table>'
        f"<p>{_e(hint)}</p></div></div>"
    )


# ------------------------------------------------------------------------------------------------- Satz


def _no_external_fetch() -> URLFetcher:
    """Nur eingebettete Inhalte (GiroCode als ``data:``); keine Datei- oder Netzzugriffe."""
    return URLFetcher(allowed_protocols=["data"], fail_on_errors=True)


def _merge(content: bytes, letterhead: bytes | None, layout: DocumentLayout, title: str, author: str) -> bytes:
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    first = follow = None
    if letterhead is not None:
        lh = PdfReader(io.BytesIO(letterhead))
        first = lh.pages[0]
        follow = lh.pages[1] if len(lh.pages) > 1 else (first if layout.repeat_on_follow_pages else None)
    for i, page in enumerate(reader.pages):
        added = writer.add_page(page)
        background = first if i == 0 else follow
        if background is not None:
            added.merge_page(background, over=False)
    writer.add_metadata({"/Title": title, "/Author": author, "/Creator": "VAMIREO.verein"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def render(d: DocumentData, letterhead: bytes | None) -> bytes:
    content = HTML(string=build_html(d, letterhead is not None), url_fetcher=_no_external_fetch()).write_pdf()
    assert content is not None
    return _merge(content, letterhead, d.layout, f"{d.title} {d.number}", str(d.issuer.get("name") or ""))


# ------------------------------------------------------------------------------------- Rechnung und Storno


def _layout_of(snapshot: dict[str, Any] | None) -> tuple[DocumentLayout, uuid.UUID | None]:
    data = dict(snapshot or {})
    letterhead_id = data.pop("letterhead_id", None)
    known = {k: v for k, v in data.items() if k in DocumentLayout.model_fields}
    return DocumentLayout.model_validate(known), uuid.UUID(letterhead_id) if letterhead_id else None


def _letterhead_bytes(db: Session, letterhead_id: uuid.UUID | None) -> bytes | None:
    if letterhead_id is None:
        return None
    row = db.get(Letterhead, letterhead_id)
    return row.content if row is not None else None


def _positions(inv: Invoice, line_label: str) -> list[Position]:
    share = (
        dom.Share(inv.share_numerator, inv.share_denominator, inv.share_unit or "month").label
        if inv.share_numerator is not None and inv.share_denominator
        else None
    )
    positions = [Position(line_label, inv.base_amount, share)]
    if inv.additional_amount:
        positions.append(Position("zzgl. persönlicher Beitrag", inv.additional_amount))
    return positions


def tax_groups(inv: Invoice) -> list[revdom.TaxGroup]:
    return [
        revdom.TaxGroup(g["category"], Decimal(g["rate"]), Decimal(g["net"]), Decimal(g["tax"]), g.get("note"))
        for g in inv.tax_summary or []
    ]


def _revenue_parts(
    inv: Invoice, sign: int, total_label: str
) -> tuple[list[LineRow], list[tuple[str, Decimal]], list[str]]:
    """Positionen, Summenzeilen und Steuerhinweise einer Rechnung über Erlöse (``sign`` = -1 für das Storno)."""
    s = Decimal(sign)
    lines = [
        LineRow(
            x.position,
            x.label,
            x.detail,
            x.quantity,
            x.unit,
            x.unit_price,
            revdom.tax_label(x.tax_category, x.tax_rate),
            s * x.net_amount,
        )
        for x in inv.lines
    ]
    groups = tax_groups(inv)
    totals: list[tuple[str, Decimal]] = []
    taxed = [g for g in groups if g.category == "S"]
    if taxed:
        totals.append(("Summe netto", s * inv.base_amount))
        totals += [(f"zzgl. {g.label} auf {format_euro(s * g.net)}", s * g.tax) for g in taxed]
    totals.append((total_label, s * inv.total))
    notes = list(dict.fromkeys(g.note for g in groups if g.category != "S" and g.note))
    return lines, totals, notes


def _tax_info(issuer: dict[str, Any]) -> list[tuple[str, str]]:
    info = []
    if issuer.get("vat_id"):
        info.append(("USt-IdNr.", str(issuer["vat_id"])))
    if issuer.get("tax_number"):
        info.append(("Steuernummer", str(issuer["tax_number"])))
    return info


def invoice_data(inv: Invoice) -> tuple[DocumentData, uuid.UUID | None]:
    if inv.number is None or inv.issue_date is None:
        raise ValueError("Nur festgeschriebene Rechnungen haben ein PDF.")
    issuer = dict(inv.issuer_snapshot or {})
    texts = dict(inv.text_snapshot or {})
    recipient = dict(inv.recipient_snapshot or {})
    layout, letterhead_id = _layout_of(issuer.get("layout"))
    info = [("Rechnungsnummer", inv.number), ("Rechnungsdatum", format_date(inv.issue_date))]
    member = recipient.get("member")
    if member:
        info.append(("Mitglied", " ".join(p for p in (member.get("number"), member.get("name")) if p)))
    elif recipient.get("number"):
        info.append(("Mitgliedsnummer", recipient["number"]))
    if not inv.is_revenue:
        info.append(("Zeitraum", f"{format_date(inv.period_start)} – {format_date(inv.period_end)}"))
    elif inv.period_start == inv.period_end:
        info.append(("Leistungsdatum", format_date(inv.period_start)))
    else:
        info.append(("Leistungszeitraum", f"{format_date(inv.period_start)} – {format_date(inv.period_end)}"))
    if inv.due_date:
        info.append(("Fällig am", format_date(inv.due_date)))
    if inv.is_revenue:
        info += _tax_info(issuer)
    transfer = texts.get("payment_method") == "transfer"
    lines, totals, notes = _revenue_parts(inv, 1, "Gesamtbetrag") if inv.is_revenue else ([], [], [])
    return (
        DocumentData(
            title=texts.get("document_title") or "Rechnung",
            number=inv.number,
            issue_date=inv.issue_date,
            recipient=recipient,
            issuer=issuer,
            layout=layout,
            info=info,
            subject=texts.get("title", ""),
            intro=texts.get("intro", ""),
            positions=_positions(inv, texts.get("line_label", "")),
            total=inv.total,
            payment_note=texts.get("payment_note", ""),
            transfer_reference=(inv.payment_reference or inv.number) if transfer else None,
            debit=_debit_of(texts),
            due_date=inv.due_date,
            closing=texts.get("closing", ""),
            lines=lines,
            totals=totals,
            notes=notes,
        ),
        letterhead_id,
    )


def _debit_of(texts: dict[str, Any]) -> dict[str, str] | None:
    if texts.get("payment_method") != "direct_debit":
        return None
    return {k: str(texts.get(k) or "") for k in ("mandate_reference", "creditor_id", "debit_iban_masked")}


def cancellation_data(inv: Invoice, c: InvoiceCancellation) -> tuple[DocumentData, uuid.UUID | None]:
    if inv.number is None or inv.issue_date is None:
        raise ValueError("Nur festgeschriebene Rechnungen lassen sich stornieren.")
    snap = dict(c.layout_snapshot or {})
    issuer = dict(snap.get("issuer") or inv.issuer_snapshot or {})
    layout, letterhead_id = _layout_of(snap.get("layout"))
    recipient = dict(inv.recipient_snapshot or {})
    info = [
        ("Stornonummer", c.number),
        ("Datum", format_date(c.issue_date)),
        ("zur Rechnung", inv.number),
        ("vom", format_date(inv.issue_date)),
    ]
    if inv.is_revenue:
        info += _tax_info(issuer)
    lines, totals, notes = _revenue_parts(inv, -1, "Stornobetrag") if inv.is_revenue else ([], [], [])
    original_title = (inv.text_snapshot or {}).get("document_title") or "Rechnung"
    return (
        DocumentData(
            title=snap.get("title") or "Storno",
            number=c.number,
            issue_date=c.issue_date,
            recipient=recipient,
            issuer=issuer,
            layout=layout,
            info=info,
            subject=f"Storno der {original_title} {inv.number} vom {format_date(inv.issue_date)}",
            intro=f"Die {original_title} {inv.number} wird storniert.\n\nGrund: {c.reason}",
            positions=[Position(f"{original_title} {inv.number}", -c.total)],
            total_label="Stornobetrag",
            total=-c.total,
            lines=lines,
            totals=totals,
            notes=notes,
        ),
        letterhead_id,
    )


def _archived(db: Session, invoice_id: uuid.UUID, kind: str) -> RenderedDocument | None:
    return db.execute(
        select(RenderedDocument).where(RenderedDocument.invoice_id == invoice_id, RenderedDocument.kind == kind)
    ).scalar_one_or_none()


def archived_pdf(db: Session, inv: Invoice, kind: str) -> RenderedDocument:
    """PDF aus dem Archiv; beim ersten Abruf erzeugt und unveränderlich gespeichert.

    Gleichzeitige Erstabrufe erzeugen das PDF ggf. doppelt, gespeichert wird aber nur das erste."""
    existing = _archived(db, inv.id, kind)
    if existing is not None:
        return existing
    if kind == "invoice":
        data, letterhead_id = invoice_data(inv)
    else:
        c = db.execute(select(InvoiceCancellation).where(InvoiceCancellation.invoice_id == inv.id)).scalar_one()
        data, letterhead_id = cancellation_data(inv, c)
    content = render(data, _letterhead_bytes(db, letterhead_id))
    # ZUGFeRD (0.3.8): das geprüfte XML wird in das PDF eingebettet (Profil EN 16931)
    e = db.execute(
        select(EInvoiceDocument).where(EInvoiceDocument.invoice_id == inv.id, EInvoiceDocument.kind == kind)
    ).scalar_one_or_none()
    if e is not None and e.format == "zugferd":
        content = embed_zugferd(content, e.xml, data.number, (inv.issuer_snapshot or {}).get("name") or "")
    db.execute(
        pg_insert(RenderedDocument)
        .values(
            id=uuid.uuid4(),
            invoice_id=inv.id,
            kind=kind,
            number=data.number,
            content=content,
            sha256=hashlib.sha256(content).hexdigest(),
        )
        .on_conflict_do_nothing(index_elements=["invoice_id", "kind"])
    )
    db.flush()
    row = _archived(db, inv.id, kind)
    assert row is not None
    return row


def embed_zugferd(pdf: bytes, xml: bytes, number: str, issuer: str) -> bytes:
    """Hybrid-PDF nach ZUGFeRD/Factur-X: XML als Anhang ``factur-x.xml`` mit den vorgeschriebenen XMP-Metadaten.

    Die PDF/A-3-Konformität des Gesamtdokuments wird nicht geprüft (kein Prüfwerkzeug für PDF/A im Stack); das
    eingebettete XML ist vom Prüfwerkzeug der KoSIT geprüft (ADR 0003)."""
    return bytes(
        attach_xml(
            pdf,
            xml,
            level="EN 16931",
            metadata={
                "author": issuer,
                "keywords": "Rechnung, ZUGFeRD, Factur-X",
                "title": f"Rechnung {number}",
                "subject": f"Rechnung {number}",
                "creator": "VAMIREO.verein",
                "producer": "VAMIREO.verein",
            },
            lang="de-DE",
        )
    )
