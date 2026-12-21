"""Briefpapier, Rechnungs-PDF und GiroCode (Phase 0.3.3; Festlegungen S-4 und B-14 vom 21.12.2026, ADR 0003).

Das Briefpapier ist ein frei erfundenes, hier erzeugtes PDF; alle Personen sind erfunden, die IBAN ist die
Beispiel-IBAN aus Bankdokumentationen (V-X-04). Die Virenprüfung wird ersetzt, wo kein ClamAV läuft.
"""

import io
from decimal import Decimal

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from weasyprint import HTML

from app.models import AuditEntry, Letterhead, RenderedDocument
from app.services import clamav, document_pdf
from tests.api.test_billing import API, _assign, _contact, _drafts, _type
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    EXAMPLE_IBAN,
    _approved,
    _finalize,
    _org,
    fixed_today,
    staff,
)

LETTERHEAD = "/api/internal/v1/admin/letterhead"


def _letterhead_pdf(*page_texts: str, size: str = "A4") -> bytes:
    """Erfundenes Briefpapier: je Seite ein Briefkopf mit dem angegebenen Text."""
    pages = "".join(
        f'<section style="page-break-after: always"><p style="margin:0">{t}</p></section>' for t in page_texts
    )
    out = HTML(string=f"<style>@page {{ size: {size}; margin: 10mm }}</style>{pages}").write_pdf()
    assert out is not None
    reader = PdfReader(io.BytesIO(out))
    writer = PdfWriter()
    for page in list(reader.pages)[: len(page_texts)]:
        writer.add_page(page)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _text(pdf: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


@pytest.fixture
def clean_scan(monkeypatch):  # noqa: ANN001, ANN201
    """Ersatz für ClamAV (läuft in der CI-Umgebung des Backends nicht); meldet „sauber“."""
    calls: list[int] = []

    def scan(data: bytes) -> clamav.ScanResult:
        calls.append(len(data))
        return clamav.ScanResult(True)

    monkeypatch.setattr(clamav, "scan_bytes", scan)
    return calls


def _upload(s, data: bytes, name: str = "briefpapier.pdf"):  # noqa: ANN001, ANN202
    return s.client.put(LETTERHEAD, files={"file": (name, data, "application/pdf")})


# ------------------------------------------------------------------------------------------- Rechnungs-PDF


def test_invoice_pdf_from_snapshot_with_girocode(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", bic="COBADEFFXXX", bank_name="Beispielbank")
    inv = _finalize(staff, _approved(staff, additional_amount="10.00")).json()
    # Spätere Änderung der Stammdaten wirkt nicht auf die festgeschriebene Rechnung
    _org(db, name="Umbenannter Verein e. V.")

    r = staff.client.get(f"{API}/invoices/{inv['id']}/pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == 'attachment; filename="BR-2027-00001.pdf"'
    assert r.content.startswith(b"%PDF-")
    content = _text(r.content)
    for expected in (
        "Beitragsrechnung BR-2027-00001",
        "Erika Probe",
        "Beispielverein e. V.",
        "Normaltarif Probe",
        "zzgl. persönlicher Beitrag",
        "50,00 €",
        "DE89 3704 0044 0532 0130 00",
        "COBADEFFXXX",
        "Verwendungszweck",
        "Zahlung per Überweisung bis zum 03.03.2027",
        "GiroCode",
    ):
        assert expected in content, expected
    assert "Umbenannter" not in content

    # Archiv: zweiter Abruf liefert dieselben Bytes, gespeichert wird genau einmal
    again = staff.client.get(f"{API}/invoices/{inv['id']}/pdf")
    assert again.content == r.content
    assert db.execute(select(func.count()).select_from(RenderedDocument)).scalar_one() == 1


def test_girocode_contents(monkeypatch):  # noqa: ANN001
    """B-14: GiroCode mit Kontoinhaber, IBAN ohne Leerzeichen, Betrag und Verwendungszweck."""
    seen: dict = {}
    real = document_pdf.segno.helpers.make_epc_qr

    def capture(**kwargs):  # noqa: ANN003, ANN202
        seen.update(kwargs)
        return real(**kwargs)

    monkeypatch.setattr(document_pdf.segno.helpers, "make_epc_qr", capture)
    issuer = {
        "name": "Beispielverein e. V.",
        "bank_account_holder": "Förderkreis",
        "iban": "DE89 3704 0044 0532 0130 00",
    }
    uri = document_pdf.girocode_svg(issuer, Decimal("50.00"), "BR-2027-00001, 10.081")
    assert uri is not None and uri.startswith("data:image/svg+xml")
    assert seen == {
        "name": "Förderkreis",
        "iban": EXAMPLE_IBAN,
        "amount": Decimal("50.00"),
        "text": "BR-2027-00001, 10.081",
        "bic": None,
    }
    assert document_pdf.girocode_svg({"name": "X"}, Decimal("50.00"), "R") is None


def test_cash_invoice_has_no_transfer_block(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    term = staff.client.post(
        "/api/internal/v1/contributions/payment-terms", json={"name": "Bar", "due_days": 14, "method": "cash"}
    )
    assert term.status_code == 201, term.text
    c = _contact(staff, "Bar")
    t = _type(staff, "Normaltarif Bar", "40.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01", payment_term_id=term.json()["id"])
    staff.client.post(f"{API}/generate")
    draft = _drafts(staff)["items"][0]
    inv = staff.client.post(f"{API}/invoices/{draft['id']}/approve", json={"version": draft["version"]}).json()
    inv = _finalize(staff, inv).json()
    content = _text(staff.client.get(f"{API}/invoices/{inv['id']}/pdf").content)
    assert "40,00 €" in content
    assert "Verwendungszweck" not in content and "GiroCode" not in content


def test_pdf_only_for_finalized_invoices_and_with_rights(db, staff, admin, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _approved(staff)
    r = staff.client.get(f"{API}/invoices/{inv['id']}/pdf")
    assert r.status_code == 400 and "festgeschriebene" in r.json()["message"]
    inv = _finalize(staff, inv).json()
    assert staff.client.get(f"{API}/invoices/{inv['id']}/cancellation.pdf").status_code == 400
    # Administratoren haben keine fachlichen Rechte (CLAUDE.md, Regel 5)
    assert admin.client.get(f"{API}/invoices/{inv['id']}/pdf").status_code == 403


def test_cancellation_pdf(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalize(staff, _approved(staff)).json()
    r = staff.client.post(f"{API}/invoices/{inv['id']}/cancel", json={"version": inv["version"], "reason": "Doppelt"})
    assert r.status_code == 200, r.text
    pdf = staff.client.get(f"{API}/invoices/{inv['id']}/cancellation.pdf")
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-disposition"] == 'attachment; filename="ST-2027-00001.pdf"'
    content = _text(pdf.content)
    for expected in ("Storno ST-2027-00001", "Beitragsrechnung BR-2027-00001", "Grund: Doppelt", "-40,00 €"):
        assert expected in content, expected
    # Die stornierte Rechnung selbst bleibt abrufbar
    assert staff.client.get(f"{API}/invoices/{inv['id']}/pdf").status_code == 200


def test_archived_pdf_is_immutable(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalize(staff, _approved(staff)).json()
    staff.client.get(f"{API}/invoices/{inv['id']}/pdf")
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE rendered_documents SET content = 'x'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("DELETE FROM rendered_documents"))
    db.rollback()


# ------------------------------------------------------------------------------------------- Briefpapier


def test_letterhead_used_for_pdf_and_kept_per_invoice(db, admin, staff, fixed_today, clean_scan):  # noqa: ANN001, F811
    _org(db)
    r = _upload(admin, _letterhead_pdf("Briefkopf Alt Seite 1", "Briefkopf Alt Folgeseite"), "Alt.pdf")
    assert r.status_code == 200, r.text
    assert r.json()["letterhead"]["filename"] == "Alt.pdf" and r.json()["letterhead"]["page_count"] == 2
    assert clean_scan  # Virenprüfung wurde aufgerufen
    inv = _finalize(staff, _approved(staff)).json()

    # Neues Briefpapier vor dem ersten Abruf: die Rechnung nutzt trotzdem das bei der Festschreibung gültige
    assert _upload(admin, _letterhead_pdf("Briefkopf Neu")).status_code == 200
    content = _text(staff.client.get(f"{API}/invoices/{inv['id']}/pdf").content)
    assert "Briefkopf Alt Seite 1" in content and "Beitragsrechnung BR-2027-00001" in content
    assert "Briefkopf Neu" not in content

    rows = db.execute(select(Letterhead).order_by(Letterhead.created_at)).scalars().all()
    assert [row.active for row in rows] == [False, True]
    actions = db.execute(select(AuditEntry.action).where(AuditEntry.action.like("config.letterhead%"))).scalars()
    assert list(actions) == ["config.letterhead.updated", "config.letterhead.updated"]


def test_letterhead_remove_keeps_row(db, admin, clean_scan):  # noqa: ANN001
    assert _upload(admin, _letterhead_pdf("Briefkopf")).status_code == 200
    r = admin.client.delete(LETTERHEAD)
    assert r.status_code == 200
    assert admin.client.get(LETTERHEAD).json()["letterhead"] is None
    assert db.execute(select(func.count()).select_from(Letterhead)).scalar_one() == 1
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("DELETE FROM letterheads"))
    db.rollback()


def _with_open_action() -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(_letterhead_pdf("Briefkopf")))
    writer._root_object[NameObject("/OpenAction")] = DictionaryObject(
        {NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert('x');")}
    )
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _encrypted() -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(_letterhead_pdf("Briefkopf")))
    writer.encrypt("geheim-nur-fuer-den-test")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"\x89PNG\r\n\x1a\nkein pdf", "Bitte eine PDF-Datei hochladen."),
        (b"%PDF-1.4 kaputt", "beschädigt"),
        (lambda: _letterhead_pdf("1", "2", "3"), "eine oder zwei Seiten"),
        (lambda: _letterhead_pdf("A5", size="A5"), "DIN A4 hoch"),
        (lambda: _letterhead_pdf("quer", size="A4 landscape"), "DIN A4 hoch"),
        (_with_open_action, "aktive Inhalte"),
        (_encrypted, "Verschlüsselte"),
    ],
)
def test_letterhead_upload_rejected(db, admin, clean_scan, data, message):  # noqa: ANN001
    body = data() if callable(data) else data
    r = _upload(admin, body)
    assert r.status_code == 400, r.text
    assert message in r.json()["message"]
    assert not clean_scan  # ungültige Dateien erreichen die Virenprüfung gar nicht
    assert db.execute(select(func.count()).select_from(Letterhead)).scalar_one() == 0


def test_letterhead_scanner(db, admin, monkeypatch):  # noqa: ANN001
    def unavailable(data: bytes) -> clamav.ScanResult:
        raise clamav.ScannerUnavailable("Test")

    monkeypatch.setattr(clamav, "scan_bytes", unavailable)
    r = _upload(admin, _letterhead_pdf("Briefkopf"))
    assert r.status_code == 400 and r.json()["code"] == "scanner_unavailable"

    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(False, "Test.Signatur"))
    r = _upload(admin, _letterhead_pdf("Briefkopf"))
    assert r.status_code == 400 and r.json()["code"] == "virus_found"
    assert db.execute(select(func.count()).select_from(Letterhead)).scalar_one() == 0
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "config.letterhead.rejected")).scalar_one()
    assert entry.details == {"signature": "Test.Signatur"}


def test_layout_and_preview(db, admin):  # noqa: ANN001
    _org(db, name="Beispielverein e. V.")
    current = admin.client.get(LETTERHEAD).json()["layout"]
    assert current["address_top"] == 45 and current["margin_left"] == 25 and current["version"] == 0

    bad = admin.client.put(f"{LETTERHEAD}/layout", json={"version": 0, "values": {"body_top": 70}})
    assert bad.status_code == 400
    assert "40 mm" in bad.json()["message"]
    bad = admin.client.put(f"{LETTERHEAD}/layout", json={"version": 0, "values": {"margin_left": 5}})
    assert bad.status_code == 400 and "margin_left" in bad.json()["field_errors"]

    ok = admin.client.put(f"{LETTERHEAD}/layout", json={"version": 0, "values": {"margin_left": 20, "body_top": 105}})
    assert ok.status_code == 200, ok.text
    assert ok.json()["layout"]["margin_left"] == 20 and ok.json()["layout"]["version"] == 1
    stale = admin.client.put(f"{LETTERHEAD}/layout", json={"version": 0, "values": {"margin_left": 22}})
    assert stale.status_code == 409

    preview = admin.client.get(f"{LETTERHEAD}/preview")
    assert preview.status_code == 200 and preview.headers["content-type"] == "application/pdf"
    content = _text(preview.content)
    assert "Erika Musterfrau" in content and "erfundenen Angaben" in content and "Beispielverein e. V." in content


def test_letterhead_requires_org_right(staff):  # noqa: ANN001, F811
    assert staff.client.get(LETTERHEAD).status_code == 403
    assert staff.client.get(f"{LETTERHEAD}/preview").status_code == 403


def test_letterhead_with_real_scanner(db, admin):  # noqa: ANN001
    """Mit echtem ClamAV (in der CI Pflicht): sauberes Briefpapier wird angenommen, EICAR erkannt."""
    import os

    from tests.conftest import EICAR, clamav_available

    if not clamav_available():
        if os.environ.get("VEREIN_TEST_REQUIRE_CLAMAV") == "1":
            pytest.fail("ClamAV ist nicht erreichbar, wird aber verlangt (VEREIN_TEST_REQUIRE_CLAMAV=1).")
        pytest.skip("ClamAV nicht erreichbar")
    assert clamav.scan_bytes(EICAR).clean is False
    r = _upload(admin, _letterhead_pdf("Briefkopf"))
    assert r.status_code == 200, r.text
