"""E-Rechnung zu Rechnungen über Erlöse (Phase 0.3.8, Festlegung S-5 vom 22.12.2026, ADR 0003, AT-04).

Vorgabe am Kontakt, Übernahme in den Entwurf, Erzeugung und Prüfung beim Festschreiben, Archiv mit Prüfbericht,
Versand (XRechnung als XML-Anhang, ZUGFeRD im PDF) und Gutschrift zum Storno. Geprüft wird mit dem echten
Prüfwerkzeug der KoSIT (Daemon); ohne erreichbares Prüfwerkzeug werden diese Tests übersprungen bzw. – mit
``VEREIN_TEST_REQUIRE_EINVOICE_VALIDATOR=1`` wie in der CI – als Fehler gewertet.
Ausschließlich erfundene Kontakte, Steuernummern und Leitweg-IDs sowie die Beispiel-IBAN aus Bankdokumentationen
(V-X-04).
"""

import io
import os
import uuid
from decimal import Decimal
from email import message_from_bytes
from xml.etree import ElementTree as ET

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditEntry, EInvoiceDocument, Invoice
from app.services import einvoice_validator
from app.services.outbox import dispatch_due
from tests.api.test_billing import API, MEMBERS
from tests.api.test_invoice_delivery import mail_server  # noqa: F401 – Fixture
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    _approved,
    _finalize,
    _org,
    fixed_today,
    staff,
)
from tests.api.test_revenue_invoices import TAX_NUMBER, _approve, _customer, _draft, _item

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
}
LEITWEG_ID = "991-00000-00"  # erfundene Leitweg-ID


def _parse(data: bytes) -> ET.Element:
    return ET.fromstring(data)  # noqa: S314 – selbst erzeugte Testdaten


@pytest.fixture
def validator():  # noqa: ANN201
    if not einvoice_validator.ping():
        if os.environ.get("VEREIN_TEST_REQUIRE_EINVOICE_VALIDATOR") == "1":
            pytest.fail("Das Prüfwerkzeug ist nicht erreichbar, wird aber verlangt.")
        pytest.skip("Prüfwerkzeug der KoSIT nicht erreichbar (VEREIN_TEST_EINVOICE_VALIDATOR_URL)")


def _club(db, **extra) -> None:  # noqa: ANN001, ANN003
    _org(
        db,
        name="Beispielverein e. V.",
        tax_number=TAX_NUMBER,
        email="kasse@example.org",
        phone="01234 567890",
        register_court="Amtsgericht Beispielstadt",
        register_number="VR 0000",
        **extra,
    )


def _company(s, fmt: str = "xrechnung", **extra):  # noqa: ANN001, ANN003, ANN202
    values = {
        "einvoice_format": fmt,
        "einvoice_buyer_reference": LEITWEG_ID,
        "einvoice_email": "e-rechnung@example.org",
        **extra,
    }
    return _customer(s, **values)


def _revenue_invoice(s, customer, **extra):  # noqa: ANN001, ANN003, ANN202
    tag = uuid.uuid4().hex[:6]  # Erlöse sind je Bezeichnung eindeutig
    room = _item(s, f"Raummiete {customer['last_name']} {tag}", "40.00", unit="Stunde")
    course = _item(s, f"Kurs {customer['last_name']} {tag}", "50.00", "E", "0", "Steuerfrei nach § 4 Nr. 22 UStG")
    return _draft(
        s,
        customer,
        [{"revenue_item_id": room["id"], "quantity": "2"}, {"revenue_item_id": course["id"]}],
        subject="Raummiete und Kurs Januar",
        **extra,
    )


def _amount(root: ET.Element, path: str) -> Decimal:
    el = root.find(path, NS)
    assert el is not None and el.text, path
    return Decimal(el.text)


# ------------------------------------------------------------------------------------------ Vorgabe und Entwurf


def test_contact_default_taken_into_draft_and_editable(staff):  # noqa: ANN001, F811
    customer = _company(staff)
    detail = staff.client.get(f"{MEMBERS}/{customer['id']}").json()
    assert detail["einvoice_format"] == "xrechnung" and detail["einvoice_buyer_reference"] == LEITWEG_ID
    inv = _revenue_invoice(staff, customer)
    assert inv["einvoice_format"] == "xrechnung"
    assert inv["buyer_reference"] == LEITWEG_ID and inv["einvoice_email"] == "e-rechnung@example.org"
    # Im Entwurf änderbar, auch abwählbar
    lines = [{"revenue_item_id": x["revenue_item_id"], "quantity": x["quantity"]} for x in inv["lines"]]
    body = {
        "recipient_contact_id": customer["id"],
        "service_start": "2027-01-15",
        "lines": lines,
        "einvoice_format": None,
        "version": inv["version"],
    }
    r = staff.client.put(f"{API}/invoices/{inv['id']}", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["einvoice_format"] is None and r.json()["buyer_reference"] is None
    r = staff.client.put(
        f"{API}/invoices/{inv['id']}",
        json={**body, "einvoice_format": "zugferd", "einvoice_email": "kein-mail", "version": r.json()["version"]},
    )
    assert r.status_code == 400 and "einvoice_email" in r.json()["field_errors"]
    # Ungültige Vorgaben am Kontakt werden abgewiesen
    r = staff.client.post(MEMBERS, json={"kind": "organization", "last_name": "X GmbH", "einvoice_format": "pdf"})
    assert r.status_code == 422


def test_contribution_invoices_never_get_einvoice(db, staff, fixed_today):  # noqa: ANN001, F811
    inv = _approved(staff)
    assert inv["einvoice_format"] is None
    with pytest.raises(DBAPIError, match="einvoice_revenue_only"):
        db.execute(text("UPDATE invoices SET einvoice_format = 'xrechnung' WHERE id = :id"), {"id": inv["id"]})
    db.rollback()


# ---------------------------------------------------------------------------- Festschreiben ohne Prüfwerkzeug


def test_missing_data_blocks_finalize_and_keeps_number(db, staff, fixed_today, monkeypatch):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", tax_number=TAX_NUMBER)  # ohne Telefon und E-Mail
    called = []
    monkeypatch.setattr(einvoice_validator, "validate", lambda xml: called.append(xml))
    customer = _company(staff, einvoice_buyer_reference="")
    inv = _approve(staff, _revenue_invoice(staff, customer))
    r = _finalize(staff, inv)
    assert r.status_code == 400 and r.json()["code"] == "einvoice_incomplete"
    message = r.json()["message"]
    assert "Telefonnummer" in message and "E-Mail-Adresse" in message and "Käuferreferenz" in message
    assert called == []
    row = db.get(Invoice, inv["id"])
    db.refresh(row)
    assert row.number is None and row.status == "approved"


def test_unreachable_or_rejecting_validator_blocks_finalize(db, staff, fixed_today, monkeypatch):  # noqa: ANN001, F811
    _club(db)
    inv = _approve(staff, _revenue_invoice(staff, _company(staff)))

    def unreachable(xml: bytes) -> einvoice_validator.Result:
        raise einvoice_validator.ValidatorUnavailable("Das Prüfwerkzeug für E-Rechnungen ist nicht erreichbar.")

    monkeypatch.setattr(einvoice_validator, "validate", unreachable)
    r = _finalize(staff, inv)
    assert r.status_code == 400 and r.json()["code"] == "einvoice_validator_unavailable"
    assert "später erneut" in r.json()["message"]

    report = (
        b'<rep:report xmlns:rep="http://www.xoev.de/de/validator/varl/1" valid="false"><rep:engine><rep:name>'
        b'KoSIT Validator 1.6.3</rep:name></rep:engine><rep:message level="error" code="BR-DE-15">'
        b"Das Element Buyer reference muss uebermittelt werden.</rep:message></rep:report>"
    )
    monkeypatch.setattr(
        einvoice_validator,
        "validate",
        lambda xml: einvoice_validator.Result(False, report, *einvoice_validator.parse_report(report)),
    )
    r = _finalize(staff, inv)
    assert r.status_code == 400 and r.json()["code"] == "einvoice_rejected"
    assert "[BR-DE-15]" in r.json()["message"]
    row = db.get(Invoice, inv["id"])
    db.refresh(row)
    assert row.number is None
    assert db.execute(select(EInvoiceDocument)).first() is None


def test_unreachable_validator_url(monkeypatch):  # noqa: ANN001
    monkeypatch.setenv("VEREIN_EINVOICE_VALIDATOR_URL", "http://127.0.0.1:1/")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        assert einvoice_validator.ping() is False
        with pytest.raises(einvoice_validator.ValidatorUnavailable):
            einvoice_validator.validate(b"<x/>")
    finally:
        get_settings.cache_clear()


# --------------------------------------------------------------------------------- mit dem Prüfwerkzeug (KoSIT)


def test_xrechnung_finalize_archive_download_and_send(db, staff, fixed_today, validator, mail_server):  # noqa: ANN001, F811
    _club(db)
    inv = _approve(staff, _revenue_invoice(staff, _company(staff)))
    r = _finalize(staff, inv)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["number"] == "RE-2027-00001"
    detail = staff.client.get(f"{API}/invoices/{out['id']}").json()
    [e] = detail["einvoices"]
    assert e["kind"] == "invoice" and e["format"] == "xrechnung" and "KoSIT" in e["validator"]

    xml = staff.client.get(f"{API}/invoices/{out['id']}/einvoice.xml")
    assert xml.status_code == 200 and xml.headers["content-type"].startswith("application/xml")
    assert 'filename="RE-2027-00001.xml"' in xml.headers["content-disposition"]
    root = _parse(xml.content)
    guideline = root.find(".//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", NS)
    assert guideline is not None and guideline.text and guideline.text.endswith("xrechnung_3.0")
    assert root.findtext(".//ram:BuyerReference", namespaces=NS) == LEITWEG_ID
    # AT-04: Beträge im XML = Beträge der Rechnung (und damit des PDF)
    summation = ".//ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:"
    assert _amount(root, summation + "LineTotalAmount") == Decimal(out["base_amount"]) == Decimal("130.00")
    assert _amount(root, summation + "TaxTotalAmount") == Decimal(out["tax_total"]) == Decimal("15.20")
    assert _amount(root, summation + "GrandTotalAmount") == Decimal(out["total"]) == Decimal("145.20")
    exemption = root.findtext(".//ram:ApplicableTradeTax/ram:ExemptionReason", namespaces=NS)
    assert exemption == "Steuerfrei nach § 4 Nr. 22 UStG"

    report = staff.client.get(f"{API}/invoices/{out['id']}/einvoice-report.xml")
    assert report.status_code == 200 and b'valid="true"' in report.content
    # Unveränderlich
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE einvoice_documents SET xml = 'x' WHERE invoice_id = :id"), {"id": out["id"]})
    db.rollback()
    audit = db.execute(select(AuditEntry).where(AuditEntry.action == "invoice.finalized")).scalar_one()
    assert audit.details["einvoice"] == "xrechnung"

    # Versand an die E-Rechnungsadresse: PDF als lesbare Fassung und das geprüfte XML
    r = staff.client.post(f"{API}/invoices/{out['id']}/send", json={})
    assert r.status_code == 200, r.text
    assert r.json()["deliveries"][0]["to_address"] == "e-rechnung@example.org"
    assert dispatch_due(db)["sent"] == 1
    mime = message_from_bytes(mail_server.messages[0].content)
    parts = {p.get_filename(): p for p in mime.walk() if p.get_filename()}
    assert set(parts) == {"RE-2027-00001.pdf", "RE-2027-00001.xml"}
    assert parts["RE-2027-00001.xml"].get_payload(decode=True) == xml.content


def test_zugferd_pdf_embeds_xml_and_cancel_creates_credit_note(db, staff, fixed_today, validator):  # noqa: ANN001, F811
    _club(db)
    customer = _company(staff, "zugferd", einvoice_buyer_reference="", einvoice_email="")
    inv = _approve(staff, _revenue_invoice(staff, customer))
    out = _finalize(staff, inv)
    assert out.status_code == 200, out.text
    out = out.json()
    xml = staff.client.get(f"{API}/invoices/{out['id']}/einvoice.xml").content
    root = _parse(xml)
    guideline = root.find(".//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", NS)
    assert guideline is not None and guideline.text == "urn:cen.eu:en16931:2017"

    pdf = staff.client.get(f"{API}/invoices/{out['id']}/pdf").content
    reader = PdfReader(io.BytesIO(pdf))
    assert reader.attachments == {"factur-x.xml": [xml]}
    assert "RE-2027-00001" in "".join(p.extract_text() or "" for p in reader.pages)

    r = staff.client.post(f"{API}/invoices/{out['id']}/cancel", json={"version": out["version"], "reason": "Doppelt"})
    assert r.status_code == 200, r.text
    note = staff.client.get(f"{API}/invoices/{out['id']}/einvoice.xml", params={"kind": "cancellation"})
    assert note.status_code == 200
    root = _parse(note.content)
    assert root.findtext(".//rsm:ExchangedDocument/ram:TypeCode", namespaces=NS) == "381"
    assert root.findtext(".//ram:InvoiceReferencedDocument/ram:IssuerAssignedID", namespaces=NS) == "RE-2027-00001"
    storno = staff.client.get(f"{API}/invoices/{out['id']}/cancellation.pdf").content
    assert PdfReader(io.BytesIO(storno)).attachments == {"factur-x.xml": [note.content]}


def test_invoice_without_einvoice_is_unchanged(db, staff, fixed_today):  # noqa: ANN001, F811
    _club(db)
    inv = _approve(staff, _revenue_invoice(staff, _customer(staff, "Ohne E-Rechnung GmbH")))
    out = _finalize(staff, inv)
    assert out.status_code == 200, out.text
    out = out.json()
    assert out["einvoice_format"] is None
    assert staff.client.get(f"{API}/invoices/{out['id']}/einvoice.xml").status_code == 400
    pdf = staff.client.get(f"{API}/invoices/{out['id']}/pdf").content
    assert not PdfReader(io.BytesIO(pdf)).attachments


# ------------------------------------------------------------------- Vorgabe des Vereins (0.3.9, OE-22)


def test_club_default_format_applies_to_contacts_with_club_default(db, staff, client_factory):  # noqa: ANN001, F811
    from tests.api.test_billing import SYSTEM, billing

    # Voreinstellung ohne gespeicherte Einstellung: ZUGFeRD
    assert billing.get_settings(db).einvoice_default_format == "zugferd"
    club = _customer(staff, "Vorgabe GmbH", einvoice_format="default")
    assert staff.client.get(f"{MEMBERS}/{club['id']}").json()["einvoice_format"] == "default"
    assert _revenue_invoice(staff, club)["einvoice_format"] == "zugferd"

    # Kontakte ohne Angabe (z. B. bestehende oder importierte) bleiben ohne E-Rechnung
    plain = _customer(staff, "Ohne Angabe GmbH")
    assert _revenue_invoice(staff, plain)["einvoice_format"] is None

    # Umstellen auf XRechnung bzw. keine E-Rechnung wirkt auf neue Entwürfe, nicht auf bestehende
    first = _revenue_invoice(staff, club)
    billing.save_settings(
        db,
        billing.BillingSettingsIn(einvoice_default_format="xrechnung", version=billing.settings_version(db)),
        SYSTEM,
    )
    db.commit()
    assert _revenue_invoice(staff, club)["einvoice_format"] == "xrechnung"
    assert staff.client.get(f"{API}/invoices/{first['id']}").json()["einvoice_format"] == "zugferd"
    billing.save_settings(
        db, billing.BillingSettingsIn(einvoice_default_format=None, version=billing.settings_version(db)), SYSTEM
    )
    db.commit()
    assert _revenue_invoice(staff, club)["einvoice_format"] is None
    audit = db.execute(select(AuditEntry).where(AuditEntry.action == "billing.settings_changed")).scalars().all()
    assert [a.details["einvoice_default_format"] for a in audit] == ["xrechnung", None]


def test_club_default_format_setting_via_api(db, staff, client_factory):  # noqa: ANN001, F811
    from tests.conftest import login, make_role, make_user

    out = staff.client.get(f"{API}/settings").json()
    assert out["einvoice_default_format"] == "zugferd"
    make_role(db, "abrechnungseinstellungen", ["billing.settings"])
    make_user(db, "einstellung.test", roles=["abrechnungseinstellungen"])
    board = login(client_factory(), "einstellung.test")
    body = {
        "four_eyes": False,
        "billing_start": None,
        "einvoice_default_format": "pdf",
        "version": out["version"],
    }
    assert board.client.put(f"{API}/settings", json=body).status_code == 422
    r = board.client.put(f"{API}/settings", json={**body, "einvoice_default_format": "xrechnung"})
    assert r.status_code == 200, r.text
    assert r.json()["einvoice_default_format"] == "xrechnung"
    # Ohne Recht billing.settings: keine Änderung
    assert staff.client.put(f"{API}/settings", json={**body, "version": r.json()["version"]}).status_code == 403
