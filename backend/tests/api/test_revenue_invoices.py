"""Erlöse und Rechnungen über Erlöse (Phase 0.3.5; Festlegungen S-1, S-2, S-3 vom 21.12.2026).

Erlöse mit Nettopreis und steuerlicher Behandlung, Rechnung von Hand an einen Kontakt, Steuerausweis je Satz,
Festschreibung mit Steuernummer, PDF, Storno mit Korrekturentwurf und Unveränderlichkeit der Positionen.
Ausschließlich erfundene Kontakte und Steuernummern sowie die Beispiel-IBAN aus Bankdokumentationen (V-X-04).
"""

import io

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditEntry, Invoice, InvoiceLine
from app.services import billing
from app.services.audit import SYSTEM
from tests.api.test_billing import API, MEMBERS
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    _finalize,
    _org,
    _term_id,
    fixed_today,
    staff,
)
from tests.conftest import login, make_role, make_user

ITEMS = "/api/internal/v1/revenues/items"
TAX_NUMBER = "000/000/00000"  # erfundene Steuernummer


def _item(s, name: str, price: str, category: str = "S", rate: str = "19", note: str | None = None, **extra):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(
        ITEMS,
        json={"name": name, "unit_price": price, "tax_category": category, "tax_rate": rate, "tax_note": note, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _customer(s, name: str = "Beispiel GmbH", **extra):  # noqa: ANN001, ANN003, ANN202
    body = {
        "kind": "organization",
        "is_member": False,
        "last_name": name,
        "street": "Erfundene Straße 5",
        "postal_code": "09999",
        "city": "Musterhausen",
        "email": "rechnung@example.org",
        **extra,
    }
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _body(s, customer, lines, **extra):  # noqa: ANN001, ANN003, ANN202
    return {
        "recipient_contact_id": customer["id"],
        "service_start": "2027-01-15",
        "payment_term_id": _term_id(s),
        "lines": lines,
        **extra,
    }


def _draft(s, customer, lines, **extra):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(f"{API}/invoices", json=_body(s, customer, lines, **extra))
    assert r.status_code == 201, r.text
    return r.json()


def _standard(s):  # noqa: ANN001, ANN202
    """Raummiete 19 % (2 × 40,00), Kurs steuerfrei (1 × 50,00)."""
    room = _item(s, "Raummiete", "40.00", unit="Stunde", description="Vereinsheim, großer Saal")
    course = _item(s, "Kursgebühr", "50.00", "E", "0", "Steuerfrei nach § 4 Nr. 22 UStG")
    customer = _customer(s)
    inv = _draft(
        s,
        customer,
        [{"revenue_item_id": room["id"], "quantity": "2"}, {"revenue_item_id": course["id"]}],
        subject="Raummiete und Kurs Januar",
    )
    return inv, room, course, customer


def _text(pdf: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


# ------------------------------------------------------------------------------------------------ Erlöse


def test_revenue_items_crud_and_validation(staff):  # noqa: ANN001, F811
    room = _item(staff, "Raummiete", "40.00", unit="Stunde")
    assert room["tax_label"] == "19 % USt." and room["gross_price"] == "47.60" and room["used"] is False
    # Befreiung braucht den Hinweis; Satz bei Befreiung 0
    r = staff.client.post(ITEMS, json={"name": "Kurs", "unit_price": "10", "tax_category": "E", "tax_rate": "0"})
    assert r.status_code == 400 and "tax_note" in r.json()["field_errors"]
    r = staff.client.post(ITEMS, json={"name": "Kurs", "unit_price": "10", "tax_category": "S", "tax_rate": "0"})
    assert r.status_code == 400 and "tax_rate" in r.json()["field_errors"]
    # Bezeichnung eindeutig (ohne Groß-/Kleinschreibung), Preise mit höchstens zwei Nachkommastellen
    r = staff.client.post(ITEMS, json={"name": "raummiete", "unit_price": "1", "tax_category": "S", "tax_rate": "7"})
    assert r.status_code == 400
    r = staff.client.post(ITEMS, json={"name": "X", "unit_price": "1.234", "tax_category": "S", "tax_rate": "7"})
    assert r.status_code == 422
    # Ändern: Hinweis bei Regelsteuersatz wird verworfen, Versionskonflikt erkannt
    body = {"name": "Raummiete", "unit_price": "45.00", "tax_category": "S", "tax_rate": "19", "tax_note": "egal"}
    r = staff.client.put(f"{ITEMS}/{room['id']}", json={**body, "version": room["version"]})
    assert r.status_code == 200 and r.json()["tax_note"] is None and r.json()["unit_price"] == "45.00"
    assert staff.client.put(f"{ITEMS}/{room['id']}", json={**body, "version": room["version"]}).status_code == 409
    # Löschen nur, solange unbenutzt
    other = _item(staff, "Sponsoring", "100.00")
    assert staff.client.delete(f"{ITEMS}/{other['id']}", params={"version": other["version"]}).status_code == 204
    names = [i["name"] for i in staff.client.get(ITEMS).json()]
    assert names == ["Raummiete"]


def test_used_item_can_only_be_deactivated(staff):  # noqa: ANN001, F811
    inv, room, _, _ = _standard(staff)
    item = next(i for i in staff.client.get(ITEMS).json() if i["id"] == room["id"])
    assert item["used"] is True
    r = staff.client.delete(f"{ITEMS}/{room['id']}", params={"version": item["version"]})
    assert r.status_code == 400 and "deaktivieren" in r.json()["message"]
    body = {k: item[k] for k in ("name", "unit_price", "tax_category", "tax_rate", "tax_note")}
    r = staff.client.put(f"{ITEMS}/{room['id']}", json={**body, "active": False, "version": item["version"]})
    assert r.status_code == 200 and r.json()["active"] is False
    # Deaktiviert: nicht mehr neu wählbar, bestehender Entwurf bleibt bearbeitbar
    active = staff.client.get(ITEMS, params={"include_inactive": False}).json()
    assert room["id"] not in [i["id"] for i in active]
    customer = _customer(staff, "Andere GmbH")
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, [{"revenue_item_id": room["id"]}]))
    assert r.status_code == 400 and "deaktiviert" in r.json()["message"]
    lines = [{"revenue_item_id": x["revenue_item_id"], "quantity": x["quantity"]} for x in inv["lines"]]
    upd = {**_body(staff, {"id": inv["recipient_contact_id"]}, lines), "version": inv["version"]}
    assert staff.client.put(f"{API}/invoices/{inv['id']}", json=upd).status_code == 200


def test_revenue_rights(db, client_factory, staff):  # noqa: ANN001, F811
    make_user(db, "mv.nur", roles=["member_management"])
    mv = login(client_factory(), "mv.nur")
    assert mv.client.get(ITEMS).status_code == 403
    assert mv.client.post(f"{API}/invoices", json={}).status_code == 403
    make_role(db, "vorbereiten", ["billing.prepare", "members.read"])
    make_user(db, "vorb", roles=["vorbereiten"])
    prep = login(client_factory(), "vorb")
    assert prep.client.get(ITEMS).status_code == 200  # ansehen, um Rechnungen anzulegen
    r = prep.client.post(ITEMS, json={"name": "X", "unit_price": "1", "tax_category": "S", "tax_rate": "19"})
    assert r.status_code == 403


# --------------------------------------------------------------------------------------- Entwurf bearbeiten


def test_draft_totals_lines_and_edit(db, staff, fixed_today):  # noqa: ANN001, F811
    inv, room, course, customer = _standard(staff)
    assert inv["document_type"] == "invoice" and inv["status"] == "draft" and inv["origin"] == "manual"
    assert inv["contact_id"] == inv["recipient_contact_id"] == customer["id"]
    assert inv["member_contribution_id"] is None and inv["interval"] is None
    assert (inv["base_amount"], inv["tax_total"], inv["total"]) == ("130.00", "15.20", "145.20")
    assert [(x["label"], x["detail"], x["unit"], x["net_amount"]) for x in inv["lines"]] == [
        ("Raummiete", "Vereinsheim, großer Saal", "Stunde", "80.00"),
        ("Kursgebühr", None, None, "50.00"),
    ]
    assert [(g["label"], g["net"], g["tax"]) for g in inv["tax_groups"]] == [
        ("19 % USt.", "80.00", "15.20"),
        ("steuerfrei (0 %)", "50.00", "0.00"),
    ]
    assert inv["period_start"] == inv["period_end"] == "2027-01-15"
    assert inv["contribution_type_name"] == "Raummiete (+1)"
    # Bearbeiten: eigene Bezeichnung und Preis, Leistungszeitraum, Positionen neu nummeriert
    body = _body(
        staff,
        customer,
        [{"revenue_item_id": room["id"], "quantity": "1.5", "label": "Raummiete Sonderpreis", "unit_price": "30.00"}],
        service_end="2027-01-31",
    )
    r = staff.client.put(f"{API}/invoices/{inv['id']}", json={**body, "version": inv["version"]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["base_amount"], out["tax_total"], out["total"]) == ("45.00", "8.55", "53.55")
    assert out["lines"][0]["detail"] is None and out["lines"][0]["position"] == 1
    assert out["period_end"] == "2027-01-31"
    assert db.query(InvoiceLine).filter(InvoiceLine.invoice_id == inv["id"]).count() == 1
    # Beitragsrechnungen-Funktionen gelten nicht
    r = staff.client.post(f"{API}/invoices/{inv['id']}/recalculate", json={"version": out["version"]})
    assert r.status_code == 400
    r = staff.client.post(
        f"{API}/invoices/{inv['id']}/discard", json={"version": out["version"], "reason": "x", "rebill": True}
    )
    assert r.status_code == 400
    # Filter nach Dokumenttyp
    listed = staff.client.get(f"{API}/invoices", params={"status": "all", "document_type": "invoice"}).json()
    assert [i["id"] for i in listed["items"]] == [inv["id"]]
    assert staff.client.get(f"{API}/invoices", params={"document_type": "contribution_invoice"}).json()["items"] == []


def test_draft_validation(staff):  # noqa: ANN001, F811
    room = _item(staff, "Raummiete", "40.00")
    customer = _customer(staff)
    line = [{"revenue_item_id": room["id"]}]
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, line, intro="Ihr Tarif {tarif}"))
    assert r.status_code == 400 and "nicht verfügbar" in r.json()["field_errors"]["intro"]
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, line, closing="{unbekannt}"))
    assert r.status_code == 400 and "closing" in r.json()["field_errors"]
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, []))
    assert r.status_code == 422
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, line, service_end="2027-01-01"))
    assert r.status_code == 422
    r = staff.client.post(f"{API}/invoices", json=_body(staff, customer, [{**line[0], "quantity": "0"}]))
    assert r.status_code == 422


def test_four_eyes_applies_to_revenue_drafts(db, staff, fixed_today):  # noqa: ANN001, F811
    """B-11: Wer den Entwurf angelegt oder bearbeitet hat, darf ihn bei eingeschalteter Regel nicht freigeben."""
    billing.save_settings(db, billing.BillingSettingsIn(four_eyes=True, version=billing.settings_version(db)), SYSTEM)
    db.commit()
    inv, *_ = _standard(staff)
    assert inv["approval_blocked"] is True
    r = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 400 and r.json()["code"] == "four_eyes"


# ---------------------------------------------------------------------------------- Festschreiben, PDF, Storno


def _approve(s, inv):  # noqa: ANN001, ANN202
    r = s.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200, r.text
    return r.json()


def test_finalize_requires_tax_number_and_recipient_address(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.")
    inv = _approve(staff, _standard(staff)[0])
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "Steuernummer" in r.json()["message"]
    _org(db, tax_number=TAX_NUMBER)
    customer = _customer(staff, "Ohne Anschrift GmbH", street=None, postal_code=None, city=None)
    room = staff.client.get(ITEMS).json()[0]
    other = _approve(staff, _draft(staff, customer, [{"revenue_item_id": room["id"]}]))
    r = _finalize(staff, other)
    assert r.status_code == 400 and "Anschrift des Empfängers" in r.json()["message"]
    assert _finalize(staff, inv).status_code == 200


def test_finalize_number_snapshot_pdf_and_immutability(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", tax_number=TAX_NUMBER, vat_id="DE000000000")
    inv = _approve(staff, _standard(staff)[0])
    r = _finalize(staff, inv)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["number"] == "RE-2027-00001" and out["document_title"] == "Rechnung"
    assert out["payment_reference"] == "RE-2027-00001"  # Kontakt ohne Mitgliedsnummer
    row = db.get(Invoice, out["id"])
    db.refresh(row)
    assert row.issuer_snapshot["tax_number"] == TAX_NUMBER
    assert row.text_snapshot["title"] == "Raummiete und Kurs Januar"
    assert row.text_snapshot["closing"] == "Mit freundlichen Grüßen\nBeispielverein e. V."

    pdf = staff.client.get(f"{API}/invoices/{out['id']}/pdf")
    assert pdf.status_code == 200
    content = _text(pdf.content)
    for expected in (
        "RE-2027-00001",
        "Leistungsdatum",
        "15.01.2027",
        f"Steuernummer {TAX_NUMBER}",
        "USt-IdNr. DE000000000",
        "Raummiete",
        "2 Stunde × 40,00 €",
        "Summe netto",
        "zzgl. 19 % USt. auf 80,00 €",
        "15,20 €",
        "145,20 €",
        "Steuerfrei nach § 4 Nr. 22 UStG",
    ):
        assert expected in content, expected

    # Unveränderlich: Positionen und Steuerangaben lassen sich auch per SQL nicht ändern
    for statement in (
        "UPDATE invoice_lines SET unit_price = 1 WHERE invoice_id = :id",
        "DELETE FROM invoice_lines WHERE invoice_id = :id",
        "UPDATE invoices SET tax_total = 0, total = base_amount WHERE id = :id",
    ):
        with pytest.raises(DBAPIError, match="unveränderlich"):
            db.execute(text(statement), {"id": out["id"]})
        db.rollback()
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(
            text(
                "INSERT INTO invoice_lines (id, invoice_id, position, revenue_item_id, label, quantity, unit_price, "
                "net_amount, tax_category, tax_rate) SELECT gen_random_uuid(), :id, 9, revenue_item_id, 'x', 1, 0, 0, "
                "'S', 19 FROM invoice_lines WHERE invoice_id = :id LIMIT 1"
            ),
            {"id": out["id"]},
        )
    db.rollback()
    put = _body(staff, {"id": out["recipient_contact_id"]}, [{"revenue_item_id": out["lines"][0]["revenue_item_id"]}])
    assert staff.client.put(f"{API}/invoices/{out['id']}", json={**put, "version": out["version"]}).status_code == 400


def test_cancel_with_correction_draft(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", tax_number=TAX_NUMBER)
    inv = _approve(staff, _standard(staff)[0])
    out = _finalize(staff, inv).json()
    r = staff.client.post(
        f"{API}/invoices/{out['id']}/cancel",
        json={"version": out["version"], "reason": "Falscher Preis", "rebill": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled" and r.json()["cancellation"]["number"] == "ST-2027-00001"
    drafts = staff.client.get(f"{API}/invoices", params={"document_type": "invoice"}).json()["items"]
    assert len(drafts) == 1
    copy = drafts[0]
    assert (
        copy["id"] != out["id"]
        and copy["total"] == "145.20"
        and copy["texts"]["subject"] == ("Raummiete und Kurs Januar")
    )
    assert [x["label"] for x in copy["lines"]] == ["Raummiete", "Kursgebühr"]
    storno = staff.client.get(f"{API}/invoices/{out['id']}/cancellation.pdf")
    content = _text(storno.content)
    for expected in ("ST-2027-00001", "-80,00 €", "-15,20 €", "-145,20 €", "Steuerfrei nach § 4 Nr. 22 UStG"):
        assert expected in content, expected
    audit = db.execute(select(AuditEntry).where(AuditEntry.action == "invoice.cancelled")).scalar_one()
    assert audit.details["copy"] == copy["id"]


def test_member_tab_lists_revenue_invoices(staff):  # noqa: ANN001, F811
    inv, _, _, customer = _standard(staff)
    r = staff.client.get(f"{API}/members/{customer['id']}")
    assert r.status_code == 200 and [i["id"] for i in r.json()] == [inv["id"]]


def test_club_without_vat_invoice_with_zero_percent_only(db, staff, fixed_today):  # noqa: ANN001, F811
    """Verein nicht umsatzsteuerpflichtig (Vorgabe vom 22.12.2026): nur Positionen mit 0 %, kein Steuerbetrag."""
    _org(db, name="Beispielverein e. V.", tax_number=TAX_NUMBER)
    note = "Gemäß § 19 UStG wird keine Umsatzsteuer berechnet."
    room = _item(staff, "Raummiete", "40.00", "E", "0", note, unit="Stunde")
    assert room["tax_label"] == "steuerfrei (0 %)" and room["gross_price"] == "40.00"
    inv = _draft(staff, _customer(staff), [{"revenue_item_id": room["id"], "quantity": "3"}])
    assert (inv["base_amount"], inv["tax_total"], inv["total"]) == ("120.00", "0.00", "120.00")
    out = _finalize(staff, _approve(staff, inv)).json()
    content = _text(staff.client.get(f"{API}/invoices/{out['id']}/pdf").content)
    assert "120,00 €" in content and note in content
    assert "Summe netto" not in content and "USt. auf" not in content
