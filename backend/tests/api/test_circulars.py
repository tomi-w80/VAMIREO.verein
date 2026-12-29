"""Rundschreiben, Verteiler und Kommunikationsangaben (Phase 0.7.4, V-M-05, G-1 bis G-8).

Ausschließlich erfundene Personen, Anschriften und Adressen (V-X-04).
"""

import io
import uuid
from datetime import UTC, date, datetime
from email import message_from_bytes

import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select

from app.domain import circulars as dom
from app.models import (
    AuditEntry,
    Circular,
    CircularAttachment,
    CircularRecipient,
    Contact,
    EmailAttachment,
    EmailMessage,
    MemberStatusHistory,
)
from app.services import clamav
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1"
CIRC = f"{API}/circulars"


def _pdf(pages: int = 1) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=595, height=842)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def _text(content: bytes) -> str:
    return " ".join(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(content)).pages).split())


def _c(db, last: str, **values) -> Contact:  # noqa: ANN001, ANN003
    c = Contact(kind=values.pop("kind", "person"), is_member=values.pop("is_member", True), last_name=last, **values)
    db.add(c)
    db.flush()
    return c


ADDR = {"street": "Musterweg 1", "postal_code": "01234", "city": "Teststadt"}


@pytest.fixture
def people(db):  # noqa: ANN001, ANN201
    out = {
        "erika": _c(db, "Beispiel", first_name="Erika", salutation="Frau", number="10.001",
                    email="erika@example.invalid", entry_date=date(2000, 1, 1), **ADDR),
        "max": _c(db, "Mustermann", first_name="Max", salutation="Herr", title="Dr.", number="10.002", **ADDR),
        "post": _c(db, "Postweg", first_name="Paula", salutation="Frau", number="10.003",
                   email="paula@example.invalid", circular_preference="post", **ADDR),
        "nein": _c(db, "Widerspruch", first_name="Nina", number="10.004", email="nina@example.invalid",
                   circular_preference="none", **ADDR),
        "ohne": _c(db, "Ohneanschrift", first_name="Otto", number="10.005"),
        "org": _c(db, "Beispielverein Sport", kind="organization", number="10.006",
                  email="sport@example.invalid", newsletter_consent_on=date(2026, 1, 5),
                  newsletter_consent_source="Formular Sommerfest", **ADDR),
        "spender": _c(db, "Spender", first_name="Sven", salutation="Herr", is_member=False,
                      email="sven@example.invalid", newsletter_consent_on=date(2026, 2, 1),
                      newsletter_consent_source="E-Mail vom 01.02.2026", **ADDR),
        "widerruf": _c(db, "Zurueck", first_name="Zora", is_member=False, email="zora@example.invalid",
                       newsletter_consent_on=date(2025, 1, 1), newsletter_consent_source="Brief",
                       newsletter_withdrawn_on=date(2026, 3, 1), **ADDR),
    }  # fmt: skip
    db.commit()
    return out


@pytest.fixture
def writer(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "rs.schreiben", roles=["member_management"], first_name="Rita")
    return login(client_factory(), "rs.schreiben")


@pytest.fixture
def clean_scan(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(True))


def _draft(s, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "notice", "subject": "Einladung {vereinsname}", "body": "{briefanrede},\nwir laden ein.", **extra}
    r = s.client.post(CIRC, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _actions(db, prefix: str) -> list[str]:  # noqa: ANN001
    return list(db.scalars(select(AuditEntry.action).where(AuditEntry.action.like(f"{prefix}%"))))


# ---------------------------------------------------------------------------------------------- Domäne


def test_greeting_placeholders_and_channel_rules() -> None:
    assert dom.greeting("person", "Frau", None, "Erika", "Beispiel", "formal") == "Sehr geehrte Frau Beispiel"
    assert dom.greeting("person", "Herr", "Dr.", "Max", "Muster", "formal") == "Sehr geehrter Herr Dr. Muster"
    assert dom.greeting("person", "Frau", None, "Erika", "Beispiel", "personal") == "Liebe Frau Beispiel"
    assert dom.greeting("person", "Herr", None, "Max", "Muster", "personal") == "Lieber Herr Muster"
    assert dom.greeting("person", None, None, "Kim", "Probe", "formal") == "Guten Tag Kim Probe"
    assert dom.greeting("organization", None, None, None, "Sportverein", "personal") == "Sehr geehrte Damen und Herren"
    assert dom.check("Hallo {vorname} {beitragsbetrag}") == []
    assert [p.message for p in dom.check("{iban}")] == ["Unbekannter Platzhalter {iban}"]
    assert dom.check("offen { ohne Ende")
    assert dom.render("{vorname} {nachname}", {"vorname": "Erika", "nachname": "Beispiel"}) == "Erika Beispiel"

    base = {"is_member": True, "exited": False, "archived": False, "consent": False, "postal_complete": True}
    assert dom.choose(kind="notice", preference="auto", email="a@example.invalid", **base).channel == "email"
    assert dom.choose(kind="notice", preference="auto", email=None, **base).channel == "post"
    assert dom.choose(kind="notice", preference="post", email="a@example.invalid", **base).channel == "post"
    assert dom.choose(kind="notice", preference="none", email="a@example.invalid", **base).reason == dom.SKIP_OBJECTION
    assert dom.choose(kind="newsletter", preference="auto", email="a@example.invalid", **base).reason == (
        dom.SKIP_NO_CONSENT
    )
    no_member = base | {"is_member": False, "consent": True}
    assert dom.choose(kind="notice", preference="auto", email=None, **no_member).reason == dom.SKIP_NO_MEMBER
    assert dom.choose(kind="newsletter", preference="auto", email=None, **no_member).channel == "post"
    exited = base | {"exited": True}
    assert dom.choose(kind="notice", preference="auto", email=None, **exited).reason == dom.SKIP_EXITED
    nothing = base | {"postal_complete": False}
    assert dom.choose(kind="notice", preference="auto", email=None, **nothing).reason == dom.SKIP_NO_ADDRESS
    assert dom.choose(kind="notice", preference="post", email="a@example.invalid", **nothing).reason == (
        dom.SKIP_NO_POSTAL
    )


# -------------------------------------------------------------------------------------- Kommunikationsangaben


def test_communication_settings_validation_history_and_rights(db, people, writer, client_factory):  # noqa: ANN001
    cid = people["max"].id
    url = f"{API}/members/{cid}/communication"
    cur = writer.client.get(url).json()
    assert cur["circular_preference"] == "auto" and cur["newsletter_consent_valid"] is False
    bad = writer.client.put(url, json={"version": cur["version"], "circular_preference": "auto",
                                       "newsletter_consent_on": "2026-03-01"})  # fmt: skip
    assert bad.status_code == 400 and "newsletter_consent_source" in bad.json()["field_errors"]
    bad = writer.client.put(url, json={"version": cur["version"], "circular_preference": "auto",
                                       "newsletter_withdrawn_on": "2026-03-01"})  # fmt: skip
    assert bad.status_code == 400 and "newsletter_withdrawn_on" in bad.json()["field_errors"]
    future = {"newsletter_consent_on": "2099-01-01", "newsletter_consent_source": "x"}
    bad = writer.client.put(url, json={"version": cur["version"], "circular_preference": "auto", **future})
    assert bad.status_code == 400 and "newsletter_consent_on" in bad.json()["field_errors"]
    ok = writer.client.put(url, json={"version": cur["version"], "circular_preference": "post",
                                      "newsletter_consent_on": "2026-03-01",
                                      "newsletter_consent_source": "  Anmeldebogen  "})  # fmt: skip
    assert ok.status_code == 200, ok.text
    assert ok.json()["newsletter_consent_valid"] and ok.json()["newsletter_consent_source"] == "Anmeldebogen"
    stale = writer.client.put(url, json={"version": cur["version"], "circular_preference": "none"})
    assert stale.status_code == 409
    fields = set(db.scalars(select(MemberStatusHistory.field).where(MemberStatusHistory.contact_id == cid)))
    assert {"circular_preference", "newsletter_consent_on", "newsletter_consent_source"} <= fields
    assert "contact.communication.updated" in _actions(db, "contact.communication")
    detail = writer.client.get(f"{API}/members/{cid}").json()
    assert detail["circular_preference"] == "post" and detail["newsletter_consent_on"] == "2026-03-01"

    make_role(db, "rs_lesen", ["members.read"])
    make_user(db, "rs.lesen", roles=["rs_lesen"])
    reader = login(client_factory(), "rs.lesen")
    assert reader.client.get(url).status_code == 200
    assert reader.client.get(url).json()["circulars"] == []
    assert (
        reader.client.put(url, json={"version": ok.json()["version"], "circular_preference": "auto"}).status_code == 403
    )
    assert reader.client.get(CIRC).status_code == 403
    assert reader.client.get(f"{CIRC}/lists").status_code == 403
    assert reader.client.post(CIRC, json={"kind": "notice", "subject": "x"}).status_code == 403


# ------------------------------------------------------------------------------------------------ Verteiler


def test_distribution_lists(db, people, writer):  # noqa: ANN001
    r = writer.client.post(f"{CIRC}/lists", json={"name": "Vorstand", "filter": {"q": "Beispiel"}})
    assert r.status_code == 201, r.text
    dl = r.json()
    assert dl["filter"] == {"q": ["Beispiel"]} and dl["count"] == 2  # Erika und die Organisation
    dup = writer.client.post(f"{CIRC}/lists", json={"name": "vorstand"})
    assert dup.status_code == 400 and "name" in dup.json()["field_errors"]
    bad = writer.client.post(f"{CIRC}/lists", json={"name": "Falsch", "filter": {"iban": "x"}})
    assert bad.status_code == 400
    bad = writer.client.post(f"{CIRC}/lists", json={"name": "Falsch", "filter": {"status": ["gibtsnicht"]}})
    assert bad.status_code == 400
    upd = writer.client.put(f"{CIRC}/lists/{dl['id']}", json={"name": "Vorstand", "version": dl["version"],
                                                              "filter": {"q": "Mustermann"}})  # fmt: skip
    assert upd.status_code == 200 and upd.json()["count"] == 1
    circ = _draft(writer, distribution_list_id=dl["id"])
    assert circ["distribution_list_name"] == "Vorstand"
    assert [p["name"] for p in writer.client.get(f"{CIRC}/{circ['id']}/preview").json()["recipients"]] == [
        "Mustermann, Max"
    ]
    assert writer.client.delete(f"{CIRC}/lists/{dl['id']}").status_code == 204
    after = writer.client.get(f"{CIRC}/{circ['id']}").json()
    assert after["distribution_list_id"] is None and after["filter"] == {"q": ["Mustermann"]}
    assert writer.client.get(f"{CIRC}/lists").json() == []


# ------------------------------------------------------------------------------------------------ Rundschreiben


def test_preview_channels_notice_and_newsletter(db, people, writer):  # noqa: ANN001
    circ = _draft(writer, filter={"scope": "all"})
    pv = writer.client.get(f"{CIRC}/{circ['id']}/preview").json()
    by = {p["name"]: p for p in pv["recipients"]}
    assert by["Beispiel, Erika"]["channel"] == "email"
    assert by["Mustermann, Max"]["channel"] == "post"
    assert by["Postweg, Paula"]["channel"] == "post"
    assert by["Widerspruch, Nina"]["reason"] == dom.SKIP_OBJECTION
    assert by["Ohneanschrift, Otto"]["reason"] == dom.SKIP_NO_ADDRESS
    assert by["Spender, Sven"]["reason"] == dom.SKIP_NO_MEMBER
    assert (pv["email_count"], pv["post_count"]) == (2, 2)  # Erika, Organisation; Max, Paula
    assert pv["sample_name"] == "Beispiel, Erika" and pv["body"].startswith("Sehr geehrte Frau Beispiel,")
    assert pv["problems"] == []
    empty = writer.client.post(CIRC, json={"kind": "notice"})
    assert empty.status_code == 201 and empty.json()["subject"] == ""
    pv_empty = writer.client.get(f"{CIRC}/{empty.json()['id']}/preview").json()
    assert pv_empty["problems"] == ["Der Betreff ist leer.", "Der Text ist leer."]

    news = _draft(writer, kind="newsletter", filter={"scope": "all"}, greeting="personal")
    pv = writer.client.get(f"{CIRC}/{news['id']}/preview").json()
    reached = {p["name"]: p["channel"] for p in pv["recipients"] if p["channel"] != "skipped"}
    assert reached == {"Beispielverein Sport": "email", "Spender, Sven": "email"}
    skipped = {p["name"]: p["reason"] for p in pv["recipients"] if p["channel"] == "skipped"}
    assert skipped["Zurueck, Zora"] == dom.SKIP_NO_CONSENT and skipped["Beispiel, Erika"] == dom.SKIP_NO_CONSENT
    assert "widerrufen" in pv["body"]

    upd = writer.client.put(f"{CIRC}/{circ['id']}", json={
        "kind": "notice", "subject": "Hallo", "body": "{iban}", "version": circ["version"], "filter": {},
        "added_ids": [str(people["spender"].id)], "removed_ids": [str(people["erika"].id)],
    })  # fmt: skip
    assert upd.status_code == 200, upd.text
    pv = writer.client.get(f"{CIRC}/{circ['id']}/preview").json()
    names = [p["name"] for p in pv["recipients"]]
    assert "Beispiel, Erika" not in names and "Spender, Sven" in names
    assert pv["problems"] == ["Text: Unbekannter Platzhalter {iban}"]
    send = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": upd.json()["version"], "confirm_count": 3})
    assert send.status_code == 400 and send.json()["code"] == "not_ready"


def test_attachments_only_pdf_limits_and_virus(db, people, writer, monkeypatch):  # noqa: ANN001
    circ = _draft(writer)
    url = f"{CIRC}/{circ['id']}/attachments"
    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(True))
    r = writer.client.post(url, files={"file": ("bild.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50, "image/png")})
    assert r.status_code == 400 and r.json()["code"] == "attachment_rejected"
    r = writer.client.post(url, files={"file": ("../Einladung<1>.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 201, r.text
    att = r.json()["attachments"][0]
    assert att["filename"] == "Einladung_1_.pdf"
    assert writer.client.get(f"{url}/{att['id']}").content == _pdf()
    for _ in range(4):
        assert writer.client.post(url, files={"file": ("x.pdf", _pdf(), "application/pdf")}).status_code == 201
    r = writer.client.post(url, files={"file": ("x.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 400 and "Höchstens 5" in r.json()["message"]
    r = writer.client.delete(f"{url}/{att['id']}")
    assert r.status_code == 200 and len(r.json()["attachments"]) == 4

    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(False, "Eicar-Test-Signature"))
    r = writer.client.post(url, files={"file": ("v.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 400 and r.json()["message"] == "Die Datei wurde nicht angenommen."
    assert "circular.attachment.rejected" in _actions(db, "circular.attachment")

    def _down(data: bytes) -> clamav.ScanResult:
        raise clamav.ScannerUnavailable("aus")

    monkeypatch.setattr(clamav, "scan_bytes", _down)
    r = writer.client.post(url, files={"file": ("v.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 400 and r.json()["code"] == "scanner_unavailable"


def test_send_flow_email_letters_history_and_archive(db, people, writer, clean_scan, tmp_path):  # noqa: ANN001
    from app.services.outbox import dispatch_due
    from tests.api.test_mail import configure
    from tests.smtp_server import SmtpTestServer

    circ = _draft(writer, subject="Einladung {vereinsname}",
                  body="{briefanrede},\nIhre Nummer: {mitgliedsnummer}.\nEintritt {eintritt}.")  # fmt: skip
    writer.client.post(f"{CIRC}/{circ['id']}/attachments", files={"file": ("tagesordnung.pdf", _pdf(), "x")})
    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        test = writer.client.post(f"{CIRC}/{circ['id']}/test")
        assert test.status_code == 200 and test.json()["to_address"] == "rs.schreiben@example.invalid"
        cur = writer.client.get(f"{CIRC}/{circ['id']}").json()
        assert cur["test_sent_at"] is not None
        wrong = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": cur["version"], "confirm_count": 9})
        assert wrong.status_code == 400 and wrong.json()["code"] == "count_changed"
        sent = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": cur["version"], "confirm_count": 4})
        assert sent.status_code == 200, sent.text
        out = sent.json()
        assert out["status"] == "sent" and out["number"] == f"RS-{date.today().year}-0001"
        assert (out["email_count"], out["post_count"], out["skipped_count"]) == (2, 2, 2)
        again = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": out["version"], "confirm_count": 4})
        assert again.status_code == 400 and again.json()["code"] == "not_draft"

        msgs = list(db.scalars(select(EmailMessage).where(EmailMessage.related_id == circ["id"])))
        extern = sorted(m.to_address for m in msgs if m.audience == "extern")
        assert extern == ["erika@example.invalid", "sport@example.invalid"]
        erika = next(m for m in msgs if m.to_address == "erika@example.invalid")
        assert erika.body_text.startswith("Sehr geehrte Frau Beispiel,\nIhre Nummer: 10.001.\nEintritt 01.01.2000.")
        org = next(m for m in msgs if m.to_address == "sport@example.invalid")
        assert org.body_text.startswith("Sehr geehrte Damen und Herren,")
        # ein gemeinsamer Anhang, nicht je Empfänger kopiert
        assert db.scalar(select(EmailAttachment.content).where(EmailAttachment.message_id == erika.id)) is None
        assert len(list(db.scalars(select(CircularAttachment)))) == 1
        assert dispatch_due(db)["sent"] == 3
        received = {m.rcpt_tos[0]: m for m in server.messages}
    mail = message_from_bytes(received["erika@example.invalid"].content)
    pdf = next(p for p in mail.walk() if p.get_content_type() == "application/pdf")
    assert pdf.get_payload(decode=True) == _pdf() and pdf.get_filename() == "tagesordnung.pdf"
    assert mail["Subject"].startswith("Einladung ")

    rec = writer.client.get(f"{CIRC}/{circ['id']}/recipients").json()
    states = {r["name"]: r["state"] for r in rec}
    assert states["Beispiel, Erika"] == "versendet" and states["Mustermann, Max"] == "Brief zu drucken"
    assert states["Widerspruch, Nina"].startswith("nicht versendet")
    letters = writer.client.get(f"{CIRC}/{circ['id']}/letters.pdf")
    assert letters.status_code == 200 and letters.headers["cache-control"] == "no-store"
    reader = PdfReader(io.BytesIO(letters.content))
    assert len(reader.pages) % 2 == 0 and len(reader.pages) >= 4  # je Brief Brief + Anhang, auf neuem Blatt
    text = _text(letters.content)
    assert "Sehr geehrter Herr Dr. Mustermann" in text and "Sehr geehrte Frau Postweg" in text
    assert "Musterweg 1" in text and "Beispiel, Erika" not in text
    pr = writer.client.post(f"{CIRC}/{circ['id']}/printed")
    assert pr.status_code == 200 and pr.json()["printed_at"] is not None
    states = {r["name"]: r["state"] for r in writer.client.get(f"{CIRC}/{circ['id']}/recipients").json()}
    assert states["Mustermann, Max"] == "Brief gedruckt"

    hist = db.scalar(
        select(MemberStatusHistory.new_value).where(
            MemberStatusHistory.contact_id == people["max"].id, MemberStatusHistory.field == "circular"
        )
    )
    assert hist == f"{out['number']} Einladung {{vereinsname}}"
    comm = writer.client.get(f"{API}/members/{people['max'].id}/communication").json()
    assert comm["circulars"][0]["number"] == out["number"] and comm["circulars"][0]["channel"] == "post"
    assert writer.client.get(CIRC, params={"status": "sent"}).json()[0]["id"] == circ["id"]
    assert {"circular.created", "circular.test_sent", "circular.sent", "circular.printed"} <= set(
        _actions(db, "circular.")
    )
    locked = writer.client.put(f"{CIRC}/{circ['id']}", json={"kind": "notice", "subject": "x",
                                                             "version": out["version"]})  # fmt: skip
    assert locked.status_code == 400 and locked.json()["code"] == "not_draft"


def test_send_without_smtp_and_without_recipients(db, people, writer):  # noqa: ANN001
    circ = _draft(writer, filter={"q": "Mustermann"})
    assert writer.client.post(f"{CIRC}/{circ['id']}/test").json()["code"] == "smtp_not_ready"
    # nur Brief: Versand ohne eingerichtete E-Mail möglich
    r = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": circ["version"], "confirm_count": 1})
    assert r.status_code == 200 and r.json()["post_count"] == 1
    mail = _draft(writer, filter={"q": "Beispiel"})
    r = writer.client.post(f"{CIRC}/{mail['id']}/send", json={"version": mail["version"], "confirm_count": 2})
    assert r.json()["code"] == "smtp_not_ready"
    empty = _draft(writer, filter={"q": "Widerspruch"})
    r = writer.client.post(f"{CIRC}/{empty['id']}/send", json={"version": empty["version"], "confirm_count": 0})
    assert r.json()["code"] == "no_recipients"
    d = writer.client.post(f"{CIRC}/{empty['id']}/discard", json={"version": empty["version"], "reason": " "})
    assert d.status_code == 400
    d = writer.client.post(f"{CIRC}/{empty['id']}/discard", json={"version": empty["version"], "reason": "Doppelt"})
    assert d.status_code == 200 and d.json()["status"] == "discarded"


def test_deletion_list_purges_circular_and_anonymize_clears_recipients(  # noqa: ANN001
    db, people, writer, client_factory, monkeypatch
):
    circ = _draft(writer, filter={"q": "Mustermann"})
    sent = writer.client.post(f"{CIRC}/{circ['id']}/send", json={"version": circ["version"], "confirm_count": 1}).json()
    year = datetime.now(UTC).year
    make_role(db, "rs_loeschen", ["privacy.deletions"])
    make_user(db, "rs.ds1", roles=["rs_loeschen"])
    make_user(db, "rs.ds2", roles=["rs_loeschen"])
    one, two = login(client_factory(), "rs.ds1"), login(client_factory(), "rs.ds2")
    deletions = f"{API}/privacy/deletions"

    def found() -> list[dict]:
        return [c for c in one.client.get(deletions).json()["candidates"] if c["kind"] == "circular"]

    assert found() == []
    later = date(year + 4, 1, 1)
    monkeypatch.setattr("app.services.privacy.berlin_today", lambda: later)
    monkeypatch.setattr("app.api.internal.privacy.berlin_today", lambda: later)
    [cand] = found()
    assert cand["reference"] == sent["number"] and cand["due_on"] == later.isoformat()
    req = one.client.post(deletions, json={"kind": "circular", "circular_id": circ["id"]})
    assert req.status_code == 201, req.text
    ok = two.client.post(f"{deletions}/{req.json()['id']}/approve", json={"version": req.json()["version"]})
    assert ok.status_code == 200, ok.text
    db.expire_all()
    c = db.get(Circular, uuid.UUID(circ["id"]))
    assert c.purged_at is not None and c.body == "" and c.number == sent["number"] and c.post_count == 1
    assert not list(db.scalars(select(CircularRecipient).where(CircularRecipient.circular_id == c.id)))
    assert not list(db.scalars(select(MemberStatusHistory).where(MemberStatusHistory.field == "circular")))
    assert found() == []
    assert writer.client.get(f"{CIRC}/{circ['id']}/letters.pdf").status_code == 400

    # Anonymisieren leert die Empfängerzeile und die Einwilligung
    from app.services import privacy
    from app.services.audit import Actor

    other = _draft(writer, filter={"q": "Mustermann"})
    r = writer.client.post(f"{CIRC}/{other['id']}/send", json={"version": other["version"], "confirm_count": 1})
    assert r.status_code == 200, r.text
    privacy.anonymize_contact(db, db.get(Contact, people["max"].id), Actor(None), date.today())
    privacy.anonymize_contact(db, db.get(Contact, people["spender"].id), Actor(None), date.today())
    db.commit()
    db.expire_all()
    row = db.scalar(select(CircularRecipient).where(CircularRecipient.circular_id == uuid.UUID(other["id"])))
    assert row.contact_id is None and row.name == "Anonymisiert" and row.address == {} and row.values == {}
    sven = db.get(Contact, people["spender"].id)
    assert sven.newsletter_consent_on is None and sven.newsletter_consent_source is None
