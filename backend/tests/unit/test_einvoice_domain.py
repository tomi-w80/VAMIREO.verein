"""E-Rechnung: Pflichtangaben, Ländercode, Mengeneinheiten und Besonderheiten der Steuerkategorien (0.3.8).
Erfundene Daten (V-X-04)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from xml.etree import ElementTree as ET

from app.domain import einvoice as ei
from app.services.einvoice import country_code
from app.services.einvoice_validator import parse_report

NS = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}


def _parse(data: bytes) -> ET.Element:
    return ET.fromstring(data)  # noqa: S314 – selbst erzeugte Testdaten


SELLER = ei.Seller(
    name="Testverein e. V.",
    street="Vereinsweg 1",
    postal_code="01234",
    city="Teststadt",
    country="DE",
    email="kasse@example.org",
    phone="0123 456789",
    tax_number="000/000/00000",
    iban="DE89370400440532013000",
)
BUYER = ei.Party("Beispiel GmbH", "Industriestraße 5", "03333", "Teststadt", "DE", "rechnung@example.org")
SPONSORING = ei.EInvoice(
    format="xrechnung",
    type_code=ei.INVOICE,
    number="RE-2027-00002",
    issue_date=date(2027, 2, 1),
    seller=SELLER,
    buyer=BUYER,
    buyer_reference="K-1",
    period_start=date(2027, 1, 1),
    period_end=date(2027, 12, 31),
    lines=[ei.EInvoiceLine(1, "Bande", None, D("1"), "Jahr", D("300.00"), D("300.00"), "O", D("0"))],
    taxes=[ei.EInvoiceTax("O", D("0"), D("300.00"), D("0.00"), "Nicht steuerbar")],
    net_total=D("300.00"),
    tax_total=D("0.00"),
    grand_total=D("300.00"),
)


def test_missing_lists_required_data_per_format() -> None:
    bare = replace(SPONSORING, seller=replace(SELLER, phone=None, email=None), buyer_reference=None)
    assert set(ei.missing(bare)) == {"seller.phone", "seller.email", "buyer_reference"}
    # ZUGFeRD verlangt Telefon, E-Mail und Käuferreferenz nicht
    assert ei.missing(replace(bare, format="zugferd")) == {}
    no_tax = replace(SPONSORING, seller=replace(SELLER, tax_number=None))
    assert "seller.tax" in ei.missing(no_tax)
    mixed = replace(SPONSORING, taxes=[*SPONSORING.taxes, ei.EInvoiceTax("S", D("19"), D("1"), D("0.19"), None)])
    assert "BR-O-11" in ei.missing(mixed)["taxes"]


def test_outside_scope_has_no_line_rate_and_seller_id() -> None:
    root = _parse(ei.build_cii(SPONSORING))
    line_tax = root.find(".//ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax", NS)
    assert line_tax is not None and line_tax.find("ram:RateApplicablePercent", NS) is None
    # BR-CO-26: ohne USt-IdNr. und Registereintrag wird die Steuernummer zur Verkäuferkennung
    assert root.findtext(".//ram:SellerTradeParty/ram:ID", namespaces=NS) == "000/000/00000"
    assert root.findtext(".//ram:BilledQuantity", namespaces=NS) == "1"
    assert root.find(".//ram:BilledQuantity", NS).get("unitCode") == "ANN"  # type: ignore[union-attr]


def test_unit_and_country_codes() -> None:
    assert ei.unit_code("Stunde") == "HUR" and ei.unit_code(" std. ") == "HUR" and ei.unit_code("Kiste") == "C62"
    assert ei.unit_code(None) == "C62"
    assert country_code(None) == "DE" and country_code("Deutschland") == "DE" and country_code("at") == "AT"
    assert country_code("Österreich") is None


def test_parse_report() -> None:
    report = (
        b'<rep:report xmlns:rep="http://www.xoev.de/de/validator/varl/1"><rep:engine><rep:name>KoSIT Validator 1.6.3'
        b'</rep:name></rep:engine><rep:message level="error" code="BR-DE-15">  Leitweg-ID\n fehlt </rep:message>'
        b"</rep:report>"
    )
    engine, messages = parse_report(report)
    assert engine == "KoSIT Validator 1.6.3"
    assert [(m.level, m.code, m.text) for m in messages] == [("error", "BR-DE-15", "Leitweg-ID fehlt")]
    assert parse_report(b"kein xml") == ("", [])
