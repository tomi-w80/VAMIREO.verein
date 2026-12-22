"""E-Rechnung nach EN 16931 in der CII-Syntax (Phase 0.3.8, ADR 0003, Festlegung S-5 vom 22.12.2026).

Aus **einem** Datensatz entstehen zwei Formate:

* ``xrechnung`` – XRechnung 3.0 (CIUS der KoSIT) als reine XML-Datei,
* ``zugferd`` – ZUGFeRD/Factur-X im Profil EN 16931: dasselbe XML, eingebettet in das Rechnungs-PDF.

Die Werte kommen aus der festgeschriebenen Rechnung (Momentaufnahme von Verein, Empfänger und Positionen);
die Rechenregeln sind dieselben wie im Sichtdokument (``app.domain.revenue``). Dieses Modul rechnet nichts
neu und erfindet keine Angaben: Fehlt eine Pflichtangabe, meldet :func:`missing` sie in deutscher Sprache,
bevor überhaupt XML entsteht. Die Prüfung gegen Schema und Schematron übernimmt das Prüfwerkzeug der KoSIT
(``app.services.einvoice_validator``).

Geldbeträge sind ``Decimal`` (V-K-01).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from drafthorse.models.accounting import ApplicableTradeTax
from drafthorse.models.document import Document, IncludedNote
from drafthorse.models.party import TaxRegistration
from drafthorse.models.payment import PaymentMeans, PaymentTerms
from drafthorse.models.tradelines import LineItem

from app.domain.revenue import money

Format = Literal["xrechnung", "zugferd"]
FORMATS: tuple[str, ...] = ("xrechnung", "zugferd")
FORMAT_LABELS = {"xrechnung": "XRechnung (XML)", "zugferd": "ZUGFeRD (PDF mit XML)"}

#: Kennungen der Spezifikation (BT-24)
GUIDELINES = {
    "xrechnung": "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
    "zugferd": "urn:cen.eu:en16931:2017",
}
#: Geschäftsprozess (BT-23); für XRechnung empfohlen
BUSINESS_PROCESS = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"

INVOICE = "380"  # Handelsrechnung (UNTDID 1001)
CREDIT_NOTE = "381"  # Gutschrift – hier: Storno einer E-Rechnung
SEPA_TRANSFER = "58"  # Zahlungsart SEPA-Überweisung (UNTDID 4461)

#: Mengeneinheiten (UN/ECE Recommendation 20). Die Einheit eines Erlöses ist freier Text; bekannte Schreibweisen
#: werden zugeordnet, alles andere als „Einheit“ (C62). Der Text bleibt im Sichtdokument unverändert.
UNIT_CODES = {
    "stunde": "HUR",
    "stunden": "HUR",
    "std": "HUR",
    "std.": "HUR",
    "h": "HUR",
    "tag": "DAY",
    "tage": "DAY",
    "woche": "WEE",
    "wochen": "WEE",
    "monat": "MON",
    "monate": "MON",
    "jahr": "ANN",
    "jahre": "ANN",
    "stück": "H87",
    "stk": "H87",
    "stk.": "H87",
    "pauschale": "LS",
    "pauschal": "LS",
    "km": "KMT",
    "kilometer": "KMT",
    "m²": "MTK",
    "qm": "MTK",
    "person": "C62",
    "personen": "C62",
}


def unit_code(unit: str | None) -> str:
    return UNIT_CODES.get((unit or "").strip().casefold(), "C62")


@dataclass(frozen=True)
class Party:
    name: str
    street: str | None
    postal_code: str | None
    city: str | None
    country: str
    email: str | None
    line_two: str | None = None


@dataclass(frozen=True)
class Seller(Party):
    phone: str | None = None
    contact_name: str | None = None
    vat_id: str | None = None
    tax_number: str | None = None
    #: Vereinsregister, z. B. „VR 1234, Amtsgericht Teststadt“ (BT-30)
    register: str | None = None
    iban: str | None = None
    bic: str | None = None
    account_holder: str | None = None


@dataclass(frozen=True)
class EInvoiceLine:
    position: int
    name: str
    detail: str | None
    quantity: Decimal
    unit: str | None
    unit_price: Decimal
    net: Decimal
    tax_category: str
    tax_rate: Decimal


@dataclass(frozen=True)
class EInvoiceTax:
    category: str
    rate: Decimal
    net: Decimal
    tax: Decimal
    note: str | None


@dataclass(frozen=True)
class EInvoice:
    format: str
    type_code: str
    number: str
    issue_date: date
    seller: Seller
    buyer: Party
    buyer_reference: str | None
    period_start: date
    period_end: date
    lines: list[EInvoiceLine]
    taxes: list[EInvoiceTax]
    net_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    due_date: date | None = None
    payment_terms: str | None = None
    payment_reference: str | None = None
    notes: list[str] = field(default_factory=list)
    #: Storno (381): Nummer und Datum der stornierten Rechnung (BT-25, BT-26)
    preceding_number: str | None = None
    preceding_date: date | None = None


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


def missing(e: EInvoice) -> dict[str, str]:
    """Fehlende Pflichtangaben vor der Erzeugung, als Feld → Meldung (deutsch).

    Geprüft wird, was die Anwendung aus den Stammdaten beisteuern muss; Regeln, die sich aus der Berechnung
    ergeben, prüft das Prüfwerkzeug. Für XRechnung gelten zusätzlich die nationalen Regeln BR-DE-…"""
    out: dict[str, str] = {}
    s, b = e.seller, e.buyer
    for key, value, label in (
        ("seller.street", s.street, "Straße"),
        ("seller.postal_code", s.postal_code, "PLZ"),
        ("seller.city", s.city, "Ort"),
    ):
        if _blank(value):
            out[key] = f"Vereinsstammdaten: {label} fehlt (sys → Organisation)."
    if _blank(s.vat_id) and _blank(s.tax_number):
        out["seller.tax"] = "Vereinsstammdaten: Steuernummer oder USt-IdNr. fehlt (sys → Organisation)."
    for key, value, label in (
        ("buyer.street", b.street, "Straße"),
        ("buyer.postal_code", b.postal_code, "PLZ"),
        ("buyer.city", b.city, "Ort"),
    ):
        if _blank(value):
            out[key] = f"Empfänger: {label} fehlt."
    if e.format == "xrechnung":
        if _blank(s.email):
            out["seller.email"] = "Vereinsstammdaten: E-Mail-Adresse fehlt (Pflicht in der XRechnung)."
        if _blank(s.phone):
            out["seller.phone"] = "Vereinsstammdaten: Telefonnummer fehlt (Pflicht in der XRechnung)."
        if _blank(b.email):
            out["buyer.email"] = "Empfänger: E-Mail-Adresse fehlt (Pflicht in der XRechnung)."
        if _blank(e.buyer_reference):
            out["buyer_reference"] = "Käuferreferenz bzw. Leitweg-ID fehlt (Pflicht in der XRechnung)."
    if _blank(s.iban):
        out["seller.iban"] = "Vereinsstammdaten: IBAN fehlt (Zahlungsangaben der E-Rechnung)."
    categories = {t.category for t in e.taxes}
    if "O" in categories and len(categories) > 1:
        out["taxes"] = (
            "„Nicht steuerbar“ lässt sich in einer E-Rechnung nicht mit anderen steuerlichen Behandlungen mischen "
            "(EN 16931, BR-O-11). Bitte getrennte Rechnungen stellen."
        )
    for t in e.taxes:
        if t.category != "S" and _blank(t.note):
            out["taxes"] = "Für steuerfreie bzw. nicht steuerbare Positionen fehlt der Hinweis (Befreiungsgrund)."
    if not e.lines:
        out["lines"] = "Die Rechnung hat keine Positionen."
    return out


def _amount(value: Decimal) -> Decimal:
    return money(value)


def _set_party(party: object, p: Party) -> None:
    party.name = p.name  # type: ignore[attr-defined]
    addr = party.address  # type: ignore[attr-defined]
    if p.postal_code:
        addr.postcode = p.postal_code
    if p.street:
        addr.line_one = p.street
    if p.line_two:
        addr.line_two = p.line_two
    if p.city:
        addr.city_name = p.city
    addr.country_id = p.country or "DE"
    if p.email:
        party.electronic_address.uri_ID = ("EM", p.email)  # type: ignore[attr-defined]


_PHONE = re.compile(r"\s+")


def build_cii(e: EInvoice) -> bytes:
    """CII-XML (UN/CEFACT Cross Industry Invoice D16B) für XRechnung bzw. ZUGFeRD EN 16931."""
    if e.format not in FORMATS:
        raise ValueError(f"Unbekanntes Format {e.format!r}")
    only_outside_scope = {t.category for t in e.taxes} == {"O"}
    doc = Document()
    doc.context.business_parameter.id = BUSINESS_PROCESS
    doc.context.guideline_parameter.id = GUIDELINES[e.format]
    doc.header.id = e.number
    doc.header.type_code = e.type_code
    doc.header.issue_date_time = e.issue_date
    for text in e.notes:
        if text.strip():
            doc.header.notes.add(IncludedNote(content=text.strip()))

    agreement = doc.trade.agreement
    if e.buyer_reference:
        agreement.buyer_reference = e.buyer_reference.strip()
    s = e.seller
    _set_party(agreement.seller, s)
    # BR-CO-26: Verkäuferkennung (BT-29), Registernummer (BT-30) oder USt-IdNr. (BT-31) muss vorhanden sein.
    # Ein Verein ohne USt-IdNr. wird über das Vereinsregister bzw. – ohne Eintrag – über die Steuernummer erkannt.
    if s.register:
        agreement.seller.legal_organization.id = s.register.strip()
    elif not s.vat_id or only_outside_scope:
        agreement.seller.id = (s.tax_number or "").strip()
    if s.contact_name or s.phone or s.email:
        contact = agreement.seller.contact
        contact.person_name = s.contact_name or s.name
        if s.phone:
            contact.telephone.number = _PHONE.sub(" ", s.phone.strip())
        if s.email:
            contact.email.address = s.email
    # BR-O-02: bei „nicht steuerbar“ keine USt-IdNr.; die Steuernummer (FC) bleibt zulässig
    if s.vat_id and not only_outside_scope:
        agreement.seller.tax_registrations.add(TaxRegistration(id=("VA", s.vat_id.replace(" ", ""))))
    if s.tax_number:
        agreement.seller.tax_registrations.add(TaxRegistration(id=("FC", s.tax_number.strip())))
    _set_party(agreement.buyer, e.buyer)

    # Leistungsdatum (BT-72) bzw. Leistungszeitraum (BG-14)
    if e.period_start == e.period_end:
        doc.trade.delivery.event.occurrence = e.period_start

    settlement = doc.trade.settlement
    settlement.currency_code = "EUR"
    if e.payment_reference:
        settlement.payment_reference = e.payment_reference
    if e.period_start != e.period_end:
        settlement.period.start = e.period_start
        settlement.period.end = e.period_end
    if s.iban:
        means = PaymentMeans()
        means.type_code = SEPA_TRANSFER
        means.payee_account.iban = s.iban.replace(" ", "")
        if s.account_holder:
            means.payee_account.account_name = s.account_holder
        if s.bic:
            means.payee_institution.bic = s.bic.replace(" ", "")
        settlement.payment_means.add(means)
    for t in e.taxes:
        tax = ApplicableTradeTax()
        tax.calculated_amount = _amount(t.tax)
        tax.type_code = "VAT"
        if t.category != "S" and t.note:
            tax.exemption_reason = t.note
        tax.basis_amount = _amount(t.net)
        tax.category_code = t.category
        # BR-DE-14: Steuersatz der Aufschlüsselung immer angeben (bei „nicht steuerbar“ 0)
        tax.rate_applicable_percent = t.rate
        settlement.trade_tax.add(tax)
    if e.due_date or e.payment_terms:
        terms = PaymentTerms()
        if e.payment_terms:
            terms.description = e.payment_terms
        if e.due_date:
            terms.due = e.due_date
        settlement.terms.add(terms)
    if e.preceding_number:
        ref = settlement.invoice_referenced_document
        ref.issuer_assigned_id = e.preceding_number
        if e.preceding_date:
            ref.issue_date_time = e.preceding_date
    summ = settlement.monetary_summation
    summ.line_total = _amount(e.net_total)
    summ.charge_total = Decimal("0.00")
    summ.allowance_total = Decimal("0.00")
    summ.tax_basis_total = _amount(e.net_total)
    summ.tax_total = (_amount(e.tax_total), "EUR")
    summ.grand_total = _amount(e.grand_total)
    summ.prepaid_total = Decimal("0.00")
    summ.due_amount = _amount(e.grand_total)

    for ln in e.lines:
        li = LineItem()
        li.document.line_id = str(ln.position)
        li.product.name = ln.name
        if ln.detail:
            li.product.description = ln.detail
        li.agreement.net.amount = ln.unit_price
        li.delivery.billed_quantity = (ln.quantity, unit_code(ln.unit))
        li.settlement.trade_tax.type_code = "VAT"
        li.settlement.trade_tax.category_code = ln.tax_category
        if ln.tax_category != "O":  # BR-O-05
            li.settlement.trade_tax.rate_applicable_percent = ln.tax_rate
        li.settlement.monetary_summation.total_amount = _amount(ln.net)
        doc.trade.items.add(li)

    return bytes(doc.serialize(schema="FACTUR-X_EN16931"))
