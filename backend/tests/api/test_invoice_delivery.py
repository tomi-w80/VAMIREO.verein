"""Versand festgeschriebener Rechnungen und Stornos (Phase 0.3.4; Festlegung B-13 vom 21.12.2026).

E-Mail mit PDF, ohne gültige Adresse Druckliste. Der Mailserver ist der lokale Testserver (aiosmtpd) mit eigener
Test-CA – eine **Simulation** (TA-M09). Alle Personen und Adressen sind erfunden (V-X-04).
"""

import io
from email import message_from_bytes
from email.message import Message

import pytest
from pypdf import PdfReader
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditEntry, Contact, EmailAttachment, EmailMessage, InvoiceDelivery
from app.services import delivery as dlv
from app.services.outbox import dispatch_due
from tests.api.test_billing import API
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    _approved,
    _finalize,
    _org,
    fixed_today,
    staff,
)
from tests.api.test_mail import configure
from tests.conftest import login, make_role, make_user
from tests.smtp_server import SmtpTestServer


def _finalized(s, last_name: str = "Probe", **extra):  # noqa: ANN001, ANN003, ANN202
    r = _finalize(s, _approved(s, last_name, **extra))
    assert r.status_code == 200, r.text
    return r.json()


def _set_email(db, contact_id: str, email: str | None) -> None:  # noqa: ANN001
    contact = db.get(Contact, contact_id)
    contact.email = email
    db.commit()


def _send(s, inv, **body):  # noqa: ANN001, ANN003, ANN202
    return s.client.post(f"{API}/invoices/{inv['id']}/send", json=body)


def _deliveries(db) -> list[InvoiceDelivery]:  # noqa: ANN001
    db.expire_all()
    return list(db.execute(select(InvoiceDelivery).order_by(InvoiceDelivery.requested_at)).scalars())


@pytest.fixture
def mail_server(db, tmp_path):  # noqa: ANN001, ANN201
    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        yield server


def _pdf_part(msg: Message) -> Message:
    parts = [p for p in msg.walk() if p.get_content_type() == "application/pdf"]
    assert len(parts) == 1
    return parts[0]


# ------------------------------------------------------------------------------------------------ E-Mail


def test_email_with_pdf_attachment(db, staff, fixed_today, mail_server):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.")
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], " erika.probe@example.invalid ")

    r = _send(staff, inv)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["unsent"] is False
    [d] = out["deliveries"]
    assert d["channel"] == "email" and d["to_address"] == "erika.probe@example.invalid"
    assert d["state"] == "email_waiting" and d["sequence"] == 1

    msg = db.execute(select(EmailMessage)).scalar_one()
    assert msg.related_type == "invoice" and msg.related_id == inv["id"]
    assert msg.template_key == "rechnung_versand"
    assert msg.subject == "Beispielverein e. V.: Beitragsrechnung BR-2027-00001"
    assert "Guten Tag Erika Probe," in msg.body_text
    assert "über 50,00 €" not in msg.body_text and "über 40,00 €" in msg.body_text
    assert "IBAN DE89 3704 0044 0532 0130 00" in msg.body_text
    assert "Verwendungszweck: BR-2027-00001" in msg.body_text

    assert dispatch_due(db)["sent"] == 1
    [received] = mail_server.messages
    mime = message_from_bytes(received.content)
    part = _pdf_part(mime)
    assert part.get_filename() == "BR-2027-00001.pdf"
    pdf = part.get_payload(decode=True)
    assert isinstance(pdf, bytes) and pdf.startswith(b"%PDF-")
    # Anhang = archiviertes PDF (dieselben Bytes wie der Abruf in der Anwendung)
    assert pdf == staff.client.get(f"{API}/invoices/{inv['id']}/pdf").content
    assert "BR-2027-00001" in "".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)

    out = staff.client.get(f"{API}/invoices", params={"status": "finalized"}).json()["items"][0]
    assert out["deliveries"][0]["state"] == "email_sent"
    audit = db.execute(select(AuditEntry).where(AuditEntry.action == "invoice.delivery.requested")).scalar_one()
    assert audit.details == {"kind": "invoice", "channel": "email", "sequence": 1, "number": "BR-2027-00001"}
    assert "erika" not in str(audit.details)  # keine Adresse im Audit-Protokoll


def test_send_twice_needs_resend(db, staff, fixed_today, mail_server):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], "erika.probe@example.invalid")
    assert _send(staff, inv).status_code == 200
    again = _send(staff, inv)
    assert again.status_code == 409 and "Erneut versenden" in again.json()["message"]
    r = _send(staff, inv, resend=True)
    assert r.status_code == 200, r.text
    assert [d["sequence"] for d in r.json()["deliveries"]] == [1, 2]
    # Getrennte Outbox-Aufträge, je mit eigenem Anhang
    assert db.execute(select(func.count()).select_from(EmailMessage)).scalar_one() == 2
    assert db.execute(select(func.count()).select_from(EmailAttachment)).scalar_one() == 2


def test_processing_is_idempotent(db, staff, fixed_today, mail_server):  # noqa: ANN001, F811
    """Ein wiederholter Lauf (z. B. nach Neustart des Workers) erzeugt keine zweite E-Mail."""
    _org(db)
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], "erika.probe@example.invalid")
    r = staff.client.post(f"{API}/delivery/send", json={})
    assert r.status_code == 200, r.text
    assert r.json()["requested"] == 1
    assert dlv.process_pending(db) == {"queued": 1, "print": 0, "withdrawn": 0, "failed": 0}
    assert dlv.process_pending(db) == {"queued": 0, "print": 0, "withdrawn": 0, "failed": 0}
    assert db.execute(select(func.count()).select_from(EmailMessage)).scalar_one() == 1
    # Ein zweiter Sammelversand findet nichts mehr
    assert staff.client.post(f"{API}/delivery/send", json={}).json()["message"] == "Es gibt nichts zu versenden."


def test_smtp_not_configured_blocks_email_but_not_post(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], "erika.probe@example.invalid")
    r = _send(staff, inv)
    assert r.status_code == 400 and r.json()["code"] == "smtp_not_ready"
    bulk = staff.client.post(f"{API}/delivery/send", json={})
    assert bulk.status_code == 400 and "nicht eingerichtet" in bulk.json()["message"]
    # Postweg geht trotzdem
    r = _send(staff, inv, channel="print")
    assert r.status_code == 200, r.text
    assert r.json()["deliveries"][0]["state"] == "print_open"
    assert r.json()["deliveries"][0]["reason"] == "Post ausdrücklich gewählt"


# -------------------------------------------------------------------------------------------- Druckliste


@pytest.mark.parametrize(
    ("email", "reason"),
    [
        (None, "keine E-Mail-Adresse"),
        ("erika.probe(at)example", "E-Mail-Adresse ungültig"),
        ("a@example.invalid; b@example.invalid", "E-Mail-Adresse ungültig"),
    ],
)
def test_without_valid_email_goes_to_print_list(db, staff, fixed_today, email, reason):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], email)
    preview = staff.client.post(f"{API}/delivery/preview", json={}).json()
    assert preview["total"] == 1 and preview["print"] == 1 and preview["email"] == 0
    assert preview["smtp_ready"] is False
    r = staff.client.post(f"{API}/delivery/send", json={})
    assert r.status_code == 200, r.text  # ohne E-Mail-Empfänger braucht es kein SMTP
    assert dlv.process_pending(db)["print"] == 1
    items = staff.client.get(f"{API}/print-list").json()["items"]
    assert len(items) == 1
    assert items[0]["reason"] == reason and items[0]["number"] == "BR-2027-00001"
    assert items[0]["address"][0] == "Erika Probe"
    assert db.execute(select(func.count()).select_from(EmailMessage)).scalar_one() == 0


def test_print_list_pdf_mark_printed_and_withdraw(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    first = _finalized(staff, "Probe")
    second = _finalized(staff, "Beispiel")
    assert staff.client.post(f"{API}/delivery/send", json={}).json()["requested"] == 2
    dlv.process_pending(db)
    meta = staff.client.get(f"{API}/meta").json()
    assert meta["print_open"] == 2 and meta["can_send"] is True
    items = staff.client.get(f"{API}/print-list").json()["items"]
    assert [i["number"] for i in items] == ["BR-2027-00001", "BR-2027-00002"]

    pdf = staff.client.get(f"{API}/print-list.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(pdf.content))
    content = "".join(p.extract_text() or "" for p in reader.pages)
    assert content.index("BR-2027-00001") < content.index("BR-2027-00002")

    r = staff.client.post(f"{API}/print-list/printed", json={"ids": [items[0]["delivery_id"]]})
    assert r.json() == {"printed": 1, "skipped": 0}
    assert staff.client.post(f"{API}/print-list/printed", json={"ids": [items[0]["delivery_id"]]}).json() == {
        "printed": 0,
        "skipped": 1,
    }
    # Nachdruck eines bereits gedruckten Eintrags bleibt möglich
    again = staff.client.get(f"{API}/print-list.pdf", params={"ids": [items[0]["delivery_id"]]})
    assert again.status_code == 200

    # Herausnehmen: Dokument gilt wieder als „noch zu versenden“
    w = staff.client.post(f"{API}/print-list/{items[1]['delivery_id']}/withdraw")
    assert w.status_code == 204
    assert staff.client.post(f"{API}/print-list/{items[1]['delivery_id']}/withdraw").status_code == 409
    assert staff.client.get(f"{API}/print-list").json()["items"] == []
    assert staff.client.get(f"{API}/print-list.pdf").status_code == 400
    unsent = staff.client.get(f"{API}/invoices", params={"status": "all", "unsent": True}).json()["items"]
    assert [i["id"] for i in unsent] == [second["id"]]
    states = {
        i["id"]: i["deliveries"][-1]["state"]
        for i in staff.client.get(f"{API}/invoices", params={"status": "finalized"}).json()["items"]
    }
    assert states == {first["id"]: "printed", second["id"]: "withdrawn"}
    # nach dem Herausnehmen ist ein neuer Versand ohne „erneut“ möglich
    assert _send(staff, second, channel="print").status_code == 200


# ---------------------------------------------------------------------------------------------- Storno


def test_cancellation_withdraws_open_print_entry(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    assert _send(staff, inv).json()["deliveries"][0]["state"] == "print_open"
    r = staff.client.post(f"{API}/invoices/{inv['id']}/cancel", json={"version": inv["version"], "reason": "Fehler"})
    assert r.status_code == 200, r.text
    assert r.json()["deliveries"][0]["state"] == "withdrawn"
    assert r.json()["unsent"] is False  # nichts ging hinaus, also auch kein Storno zu versenden
    assert staff.client.get(f"{API}/print-list").json()["items"] == []
    s = _send(staff, inv, kind="cancellation")
    assert s.status_code == 400 and "nur versendet, wenn die Rechnung selbst" in s.json()["message"]


def test_pending_invoice_delivery_is_withdrawn_when_cancelled(db, staff, fixed_today):  # noqa: ANN001, F811
    """Storno zwischen Anstoßen und Vorbereitung im Hintergrund: kein Versand mehr."""
    _org(db)
    inv = _finalized(staff)
    assert staff.client.post(f"{API}/delivery/send", json={}).json()["requested"] == 1
    r = staff.client.post(f"{API}/invoices/{inv['id']}/cancel", json={"version": inv["version"], "reason": "Fehler"})
    assert r.status_code == 200
    assert dlv.process_pending(db) == {"queued": 0, "print": 0, "withdrawn": 0, "failed": 0}
    [d] = _deliveries(db)
    assert d.status == "withdrawn" and d.error == "Rechnung storniert"


def test_cancellation_of_sent_invoice_is_sent(db, staff, fixed_today, mail_server):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.")
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], "erika.probe@example.invalid")
    sent = _send(staff, inv).json()
    r = staff.client.post(f"{API}/invoices/{inv['id']}/cancel", json={"version": sent["version"], "reason": "Doppelt"})
    assert r.status_code == 200, r.text
    assert r.json()["unsent"] is True
    preview = staff.client.post(f"{API}/delivery/preview", json={}).json()
    assert preview["cancellations"] == 1 and preview["email"] == 1
    assert staff.client.post(f"{API}/delivery/send", json={}).json()["requested"] == 1
    dlv.process_pending(db)
    msg = db.execute(select(EmailMessage).where(EmailMessage.template_key == "storno_versand")).scalar_one()
    assert msg.subject == "Beispielverein e. V.: Storno ST-2027-00001 zur Beitragsrechnung BR-2027-00001"
    att = db.execute(select(EmailAttachment).where(EmailAttachment.message_id == msg.id)).scalar_one()
    assert att.filename == "ST-2027-00001.pdf"
    assert "Storno" in "".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(att.content)).pages)
    out = staff.client.get(f"{API}/invoices", params={"status": "cancelled"}).json()["items"][0]
    assert out["unsent"] is False
    assert [(d["kind"], d["sequence"]) for d in out["deliveries"]] == [("invoice", 1), ("cancellation", 1)]


# ------------------------------------------------------------------------------------- Regeln und Schutz


def test_only_finalized_documents_are_sent(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    approved = _approved(staff)
    r = _send(staff, approved)
    assert r.status_code == 400 and r.json()["code"] == "not_sendable"
    assert staff.client.post(f"{API}/delivery/send", json={}).status_code == 400


def test_send_requires_right(db, staff, client_factory, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    make_role(db, "nur_vorbereiten", ["billing.prepare", "members.read"])
    make_user(db, "nur.vorbereiten", roles=["nur_vorbereiten"], first_name="Paul")
    viewer = login(client_factory(), "nur.vorbereiten")
    assert viewer.client.get(f"{API}/invoices", params={"status": "finalized"}).status_code == 200
    assert viewer.client.get(f"{API}/meta").json()["can_send"] is False
    assert _send(viewer, inv).status_code == 403
    assert viewer.client.post(f"{API}/delivery/send", json={}).status_code == 403
    assert viewer.client.get(f"{API}/print-list").status_code == 403
    assert viewer.client.get(f"{API}/print-list.pdf").status_code == 403


def test_delivery_history_is_protected(db, staff, fixed_today):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    _send(staff, inv)
    [d] = _deliveries(db)
    for statement in (
        "DELETE FROM invoice_deliveries",
        "UPDATE invoice_deliveries SET to_address = 'x@example.invalid'",
        "UPDATE invoice_deliveries SET channel = 'email', to_address = 'x@example.invalid'",
    ):
        with pytest.raises(DBAPIError, match="unveränderlich"):
            db.execute(text(statement))
        db.rollback()
    assert d.status == "print_open"


def test_email_attachments_are_immutable(db, staff, fixed_today, mail_server):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)
    _set_email(db, inv["recipient_contact_id"], "erika.probe@example.invalid")
    _send(staff, inv)
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE email_attachments SET content = 'x'"))
    db.rollback()


def test_failed_preparation_is_reported_and_retryable(db, staff, fixed_today, monkeypatch):  # noqa: ANN001, F811
    _org(db)
    inv = _finalized(staff)

    def broken(*_a, **_k):  # noqa: ANN002, ANN003, ANN202
        raise RuntimeError("Testfehler")

    with monkeypatch.context() as m:
        m.setattr(dlv.document_pdf, "archived_pdf", broken)
        r = _send(staff, inv)
    assert r.status_code == 200
    [d] = r.json()["deliveries"]
    assert d["state"] == "failed" and "PDF" in d["error"]
    assert "Testfehler" not in d["error"]  # keine technischen Details in der Oberfläche
    assert r.json()["unsent"] is True
    retry = _send(staff, inv)
    assert retry.status_code == 200, retry.text
    assert [x["state"] for x in retry.json()["deliveries"]] == ["failed", "print_open"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("erika@example.invalid", "erika@example.invalid"),
        ("  erika@example.invalid ", "erika@example.invalid"),
        ("erika@example", None),
        ("Erika <erika@example.invalid>", None),
        ("a@example.invalid,b@example.invalid", None),
        ("", None),
        (None, None),
    ],
)
def test_valid_email(value, expected):  # noqa: ANN001
    assert dlv.valid_email(value) == expected
