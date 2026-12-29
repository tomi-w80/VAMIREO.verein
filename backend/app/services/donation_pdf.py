"""PDF der Zuwendungsbestätigung nach dem amtlichen Muster (Phase 0.7.3, V-S-01).

Einzelbestätigung: „Bestätigung über Geldzuwendungen/Mitgliedsbeitrag“; Sammelbestätigung: „Sammelbestätigung über
Geldzuwendungen/Mitgliedsbeiträge“ mit Anlage der einzelnen Zuwendungen. Gedruckt auf dem Briefpapier des Vereins
(Satzspiegel wie Rechnungen), sonst mit eigenem Briefkopf. Entwürfe tragen deutlich „ENTWURF“.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session
from weasyprint import HTML

from app.domain import donations as dom
from app.models import DonationReceiptItem
from app.services import document_pdf
from app.services.document_pdf import _e, _text, address_lines
from app.services.documents import format_date, format_euro


@dataclass
class ReceiptData:
    collective: bool
    number: str
    receipt_date: date
    year: int
    issuer: dict[str, Any]
    recipient: dict[str, Any]
    items: list[DonationReceiptItem]
    total: Decimal
    members_deductible: bool
    signature_mode: str
    draft: bool


_EXTRA_CSS = """
.muster { font-size: 9pt; line-height: 1.3; }
.muster p { margin: 0 0 2mm 0; }
.muster h1 { font-size: 11.5pt; margin: 0 0 0.5mm 0; }
.muster .sub { font-size: 7.5pt; margin: 0 0 2.5mm 0; }
.muster .box { border: 0.5pt solid #000; padding: 1.2mm 2.5mm; margin: 0 0 2mm 0; }
.muster .label { font-size: 7pt; color: #333; }
.muster table.amount { width: 100%; border-collapse: collapse; margin: 0 0 2mm 0; }
.muster table.amount td { border: 0.5pt solid #000; padding: 1.2mm 2.5mm; vertical-align: top; }
.muster .check { font-family: "DejaVu Sans", sans-serif; }
.muster .sign { margin-top: 5mm; page-break-inside: avoid; }
.muster .sign .line { border-top: 0.5pt solid #000; width: 110mm; padding-top: 0.8mm; font-size: 7.5pt; }
.muster .note { font-size: 6.8pt; line-height: 1.25; margin-top: 4mm; page-break-inside: avoid; }
.muster .note p { margin: 0 0 1mm 0; }
.draft { color: #a00; font-weight: bold; font-size: 10pt; border: 1pt solid #a00; padding: 1mm 3mm;
         margin-bottom: 2mm; }
table.annex { width: 100%; border-collapse: collapse; margin-top: 3mm; font-size: 9pt; }
table.annex th { border-bottom: 0.6pt solid #000; text-align: left; padding: 1mm 1mm; font-size: 8.5pt; }
table.annex td { border-bottom: 0.3pt solid #999; padding: 1.2mm 1mm; vertical-align: top; }
table.annex .num { text-align: right; white-space: nowrap; }
table.annex tfoot td { font-weight: bold; border-top: 0.6pt solid #000; border-bottom: none; }
.annex-page { page-break-before: always; }
"""


def _issuer_block(issuer: dict[str, Any]) -> str:
    place = " ".join(p for p in (issuer.get("postal_code"), issuer.get("city")) if p)
    lines = [issuer.get("name"), issuer.get("street"), place]
    return "<br>".join(_e(x) for x in lines if x)


def _head(d: ReceiptData) -> str:
    info = [("Nr.", d.number), ("Datum", format_date(d.receipt_date))]
    if d.recipient.get("number"):
        info.append(("Mitgliedsnummer", str(d.recipient["number"])))
    rows = "".join(f'<tr><td>{_e(k)}</td><td class="value">{_e(v)}</td></tr>' for k, v in info)
    recipient = "<br>".join(_e(x) for x in address_lines(d.recipient))
    sender = document_pdf._sender_line(d.issuer)
    return (
        f'<div class="head"><div class="address"><div class="sender">{_e(sender)}</div><div>{recipient}</div></div>'
        f'<table class="info">{rows}</table></div>'
    )


def _donor_line(recipient: dict[str, Any]) -> str:
    lines = address_lines(recipient)
    if recipient.get("kind") == "person" and recipient.get("salutation") and lines:
        lines = lines[1:]  # Anrede gehört nicht zu Name und Anschrift
    return ", ".join(lines)


def _signature(d: ReceiptData) -> str:
    issuer = d.issuer
    place_date = ", ".join(p for p in (issuer.get("place"), format_date(d.receipt_date)) if p)
    signer = ", ".join(p for p in (issuer.get("signatory_name"), issuer.get("signatory_function")) if p)
    if d.signature_mode == "machine":
        return (
            f'<div class="sign"><p>{_e(place_date)}</p><p>{_e(issuer.get("name"))}'
            + (f"<br>{_e(signer)}" if signer else "")
            + f"</p><p>{_e(dom.MACHINE_NOTE)}</p></div>"
        )
    return (
        f'<div class="sign"><p>{_e(place_date)}</p><div style="height: 11mm"></div>'
        f'<div class="line">{_e(dom.SIGNATURE_CAPTION)}' + (f"<br>{_e(signer)}" if signer else "") + "</div></div>"
    )


def _annex(d: ReceiptData) -> str:
    rows = "".join(
        f"<tr><td>{_e(format_date(i.donation_date))}</td><td>{_e(dom.KIND_LABELS[i.kind])}</td><td>nein</td>"
        f'<td class="num">{_e(format_euro(i.amount))}</td></tr>'
        for i in d.items
    )
    return (
        '<div class="annex-page muster">'
        f"<h1>Anlage zur Sammelbestätigung Nr. {_e(d.number)} vom {_e(format_date(d.receipt_date))}</h1>"
        f'<p class="sub">Zuwendender: {_e(_donor_line(d.recipient))}</p>'
        '<table class="annex"><thead><tr><th>Datum der Zuwendung</th>'
        "<th>Art der Zuwendung (Geldzuwendung/Mitgliedsbeitrag)</th>"
        '<th>Verzicht auf die Erstattung von Aufwendungen (ja/nein)</th><th class="num">Betrag</th></tr></thead>'
        f"<tbody>{rows}</tbody>"
        f'<tfoot><tr><td colspan="3">Gesamtsumme</td><td class="num">{_e(format_euro(d.total))}</td></tr></tfoot>'
        "</table></div>"
    )


def build_html(d: ReceiptData, with_letterhead: bool) -> str:
    issuer = d.issuer
    parts: list[str] = []
    if not with_letterhead:
        parts.append(f'<div class="issuer">{_e(issuer.get("name"))}</div>')
    parts.append(_head(d))
    if d.draft:
        parts.append('<div class="draft">ENTWURF – keine gültige Zuwendungsbestätigung</div>')
    title = dom.TITLE_COLLECTIVE if d.collective else dom.TITLE_SINGLE
    parts.append('<div class="muster">')
    parts.append(
        f'<div class="box"><div class="label">Aussteller (Bezeichnung und Anschrift der steuerbegünstigten '
        f"Einrichtung)</div>{_issuer_block(issuer)}</div>"
    )
    parts.append(f'<h1>{_e(title)}</h1><p class="sub">{_e(dom.SUBTITLE)}</p>')
    parts.append(
        f'<div class="box"><div class="label">Name und Anschrift des Zuwendenden</div>'
        f"{_e(_donor_line(d.recipient))}</div>"
    )
    words = dom.amount_in_words(d.total)
    if d.collective:
        amount_label, when_label = "Gesamtbetrag der Zuwendung – in Ziffern –", "Zeitraum der Sammelbestätigung"
        when = f"{format_date(date(d.year, 1, 1))} – {format_date(date(d.year, 12, 31))}"
    else:
        amount_label, when_label = "Betrag der Zuwendung – in Ziffern –", "Tag der Zuwendung"
        when = format_date(d.items[0].donation_date) if d.items else ""
    parts.append(
        '<table class="amount"><tr>'
        f'<td><div class="label">{_e(amount_label)}</div>{_e(format_euro(d.total))}</td>'
        f'<td><div class="label">– in Buchstaben –</div>{_e(words)}</td>'
        f'<td><div class="label">{_e(when_label)}</div>{_e(when)}</td>'
        "</tr></table>"
    )
    if d.collective:
        parts.append(f"<p>{_e(dom.WAIVER_SEE_ANNEX)}</p>")
    else:
        parts.append(
            '<p>Es handelt sich um den Verzicht auf Erstattung von Aufwendungen: <span class="check">'
            "Ja ☐ &nbsp; Nein ☒</span></p>"
        )
    parts.append(f"<p>{_e(dom.exemption_text(issuer))}</p>")
    parts.append(f"<p>{_e(dom.usage_text(issuer, d.collective))}</p>")
    if not d.members_deductible:
        parts.append(f"<p>{_e(dom.membership_text(d.collective))}</p>")
    if d.collective:
        parts.append(f"<p>{_e(dom.NO_FURTHER_RECEIPTS)}</p>")
    parts.append(_signature(d))
    parts.append(f'<div class="note">{_text(dom.LIABILITY_NOTE)}{_text(dom.VALIDITY_NOTE)}</div>')
    parts.append("</div>")
    if d.collective:
        parts.append(_annex(d))
    layout, _ = document_pdf._layout_of(issuer.get("layout"))
    css = document_pdf._css(layout, with_letterhead) + _EXTRA_CSS
    return (
        '<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">'
        f"<title>{_e(title)} {_e(d.number)}</title><style>{css}</style></head>"
        f"<body>{''.join(parts)}</body></html>"
    )


def render(db: Session, d: ReceiptData) -> bytes:
    layout, letterhead_id = document_pdf._layout_of(d.issuer.get("layout"))
    letterhead = document_pdf._letterhead_bytes(db, letterhead_id)
    content = HTML(
        string=build_html(d, letterhead is not None), url_fetcher=document_pdf._no_external_fetch()
    ).write_pdf()
    assert content is not None
    title = dom.TITLE_COLLECTIVE if d.collective else dom.TITLE_SINGLE
    return document_pdf._merge(content, letterhead, layout, f"{title} {d.number}", str(d.issuer.get("name") or ""))
