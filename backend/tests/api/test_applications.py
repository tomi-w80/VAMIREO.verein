"""Aufnahmeanträge im Mitgliederportal (0.6.1, V-P-02, W-2 bis W-16).

Ausschließlich erfundene Personen, Anschriften und Test-IBANs (V-X-04). Die Virenprüfung wird durch einen Ersatz
ersetzt, der „sauber“ meldet (ClamAV läuft in der CI-Umgebung des Backends nicht).
"""

import json
import re
import time
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.core.time import berlin_today, utcnow
from app.domain.contributions import add_months
from app.models import (
    ApplicationEvent,
    AuditEntry,
    Contact,
    EmailMessage,
    MemberBankAccount,
    MemberContribution,
    MembershipApplication,
    Notification,
    SepaMandate,
)
from app.services import applications, clamav, members
from app.services import portal as portal_svc
from tests.api.test_portal import _put, _ready
from tests.conftest import PDF_BYTES, login, make_role, make_user

PUBLIC = "/api/public/v1/portal"
API = "/api/internal/v1/applications"
CONTRIB = "/api/internal/v1/contributions"
IBAN = "DE89370400440532013000"  # Beispiel-IBAN aus Dokumentationen, kein echtes Konto
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(autouse=True)
def clean_scan(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(True))


@pytest.fixture
def staff(db, client_factory):  # noqa: ANN001, ANN201
    """Mitgliederverwaltung (enthält portal.applications, W-11) und Beitragsverwaltung."""
    make_user(db, "mv.antrag", roles=["member_management", "contribution_management"], first_name="Mia")
    return login(client_factory(), "mv.antrag")


@pytest.fixture
def portal(db, admin, staff):  # noqa: ANN001, ANN201
    """Eingeschaltetes Portal mit drei Beiträgen: Normal (angeboten), ermäßigt (mit Nachweis), intern (nicht)."""
    _ready(db, admin)
    assert _put(admin, enabled=True, notification_address="antraege@beispielverein.example").status_code == 200
    types = {}
    for name, amount, extra in (
        ("Normaltarif", "40.00", {"portal_offered": True}),
        ("Ermäßigt", "20.00", {"portal_offered": True, "portal_proof": True}),
        ("Ehrenamt intern", "0.00", {}),
    ):
        body = {"name": name, "amount": amount, "valid_from": "2020-01-01", "default_interval": "yearly", **extra}
        r = staff.client.post(f"{CONTRIB}/types", json=body)
        assert r.status_code == 201, r.text
        types[name] = r.json()
    members.save_number_range(db, members.NumberRange(auto=True, next=10_001), None)
    db.commit()
    return types


def _form(client):  # noqa: ANN001, ANN202
    r = client.get(f"{PUBLIC}/application/form")
    assert r.status_code == 200, r.text
    return r.json()


def _body(client, type_id: str, **extra):  # noqa: ANN001, ANN003, ANN202
    form = _form(client)
    today = berlin_today()
    body = {
        "kind": "person",
        "salutation": "Frau",
        "first_name": "Erika",
        "last_name": "Musterfrau",
        "birth_date": "1985-04-12",
        "street": "Beispielweg 7",
        "postal_code": "01234",
        "city": "Beispielstadt",
        "district": "OT Musterdorf",
        "email": "erika.musterfrau@beispiel.example",
        "phone": "0123 456789",
        "contribution_type_id": type_id,
        "additional_amount": 5,
        "payment_method": "transfer",
        "desired_entry": add_months(today.replace(day=1), 1).isoformat(),
        "accepted_documents": [d["id"] for d in form["documents"]],
        # Formular-Token mit überschrittener Mindestausfüllzeit (Voreinstellung 5 Sekunden)
        "form_token": portal_svc.issue_form_token(time.time() - 10),
        "website": "",
    }
    body.update(extra)
    return body


def _submit(client, body, proof=None):  # noqa: ANN001, ANN202
    files = {"proof": proof} if proof else None
    return client.post(f"{PUBLIC}/application", data={"data": json.dumps(body)}, files=files)


def _mails(db, key: str) -> list[EmailMessage]:  # noqa: ANN001
    return list(
        db.execute(
            select(EmailMessage).where(EmailMessage.template_key == key).order_by(EmailMessage.created_at)
        ).scalars()
    )


def _token(mail: EmailMessage) -> str:
    m = re.search(r"#t=([A-Za-z0-9_\-]+)", mail.body_text)
    assert m, mail.body_text
    return m.group(1)


def _confirmed(db, client, type_id: str, **extra):  # noqa: ANN001, ANN003, ANN202
    r = _submit(client, _body(client, type_id, **extra))
    assert r.status_code == 202, r.text
    db.expire_all()
    mail = _mails(db, "portal_antrag_bestaetigen")[-1]
    r = client.post(f"{PUBLIC}/application/confirm", json={"token": _token(mail)})
    assert r.status_code == 200, r.text
    db.expire_all()
    return db.execute(
        select(MembershipApplication).where(MembershipApplication.reference == r.json()["reference"])
    ).scalar_one()


# ------------------------------------------------------------------------------------------- Formular


def test_form_requires_enabled_portal_and_lists_only_offered_contributions(db, client, portal, admin):  # noqa: ANN001
    form = _form(client)
    assert [(o["name"], o["amount"], o["interval_label"], o["proof"]) for o in form["offers"]] == [
        ("Ermäßigt", "20.00", "jährlich", True),
        ("Normaltarif", "40.00", "jährlich", False),
    ]
    assert [d["kind"] for d in form["documents"]] == ["satzung", "beitragsordnung", "datenschutz"]
    today = berlin_today()
    assert form["entry"] == {
        "earliest": today.isoformat(),
        "latest": add_months(today, 6).isoformat(),
        "default": add_months(today.replace(day=1), 1).isoformat(),
    }
    assert form["form_token"] and form["adult_age"] == 18 and form["max_proof_mb"] == 10
    # Ausgeschaltet: alle Antragsendpunkte 503
    assert _put(admin, enabled=False).status_code == 200
    for method, path, kw in (
        ("get", "/application/form", {}),
        ("post", "/application", {"data": {"data": "{}"}}),
        ("post", "/application/confirm", {"json": {"token": "x"}}),
        ("post", "/application/question", {"json": {"token": "x"}}),
        ("post", "/application/answer", {"json": {"token": "x", "text": "y"}}),
    ):
        r = getattr(client, method)(PUBLIC + path, **kw)
        assert r.status_code == 503 and r.json()["code"] == "portal_disabled", path


def test_pool_flags_are_validated(staff, portal):  # noqa: ANN001
    t = portal["Ehrenamt intern"]
    body = {k: t[k] for k in ("name", "kind", "description", "default_interval", "billing_basis", "proration")}
    r = staff.client.put(f"{CONTRIB}/types/{t['id']}", json={**body, "portal_proof": True, "version": t["version"]})
    assert r.status_code == 400 and "portal_proof" in r.json()["field_errors"]
    r = staff.client.post(
        f"{CONTRIB}/types",
        json={"name": "Spende frei", "kind": "donation", "amount": "10", "valid_from": "2020-01-01",
              "portal_offered": True},
    )  # fmt: skip
    assert r.status_code == 400 and "portal_offered" in r.json()["field_errors"]


# ------------------------------------------------------------------------------------------- Prüfung


def test_validation_errors_are_reported_per_field(db, client, portal):  # noqa: ANN001
    normal, reduced = portal["Normaltarif"]["id"], portal["Ermäßigt"]["id"]
    today = berlin_today()
    cases = [
        ({"first_name": "", "birth_date": None, "email": "keine-adresse"}, {"first_name", "birth_date", "email"}),
        ({"payment_method": "direct_debit"}, {"iban"}),
        ({"payment_method": "direct_debit", "iban": "DE00123456780000000000"}, {"iban"}),
        ({"desired_entry": (today - timedelta(days=1)).isoformat()}, {"desired_entry"}),
        ({"desired_entry": add_months(today, 7).isoformat()}, {"desired_entry"}),
        ({"contribution_type_id": portal["Ehrenamt intern"]["id"]}, {"contribution_type_id"}),
        ({"accepted_documents": []}, {"accepted_documents"}),
        ({"birth_date": date(today.year - 12, 1, 1).isoformat()}, {"guardian_name", "guardian_email"}),
        ({"kind": "organization", "contact_person": ""}, {"contact_person"}),
    ]
    for extra, fields in cases:
        r = _submit(client, _body(client, normal, **extra))
        assert r.status_code == 400, (extra, r.text)
        assert set(r.json()["field_errors"]) == fields, (extra, r.json()["field_errors"])
    # Nachweis nur bei Beiträgen mit Nachweis, nur PDF/JPEG/PNG
    r = _submit(client, _body(client, normal), ("nachweis.pdf", PDF_BYTES, "application/pdf"))
    assert r.status_code == 400 and "proof" in r.json()["field_errors"]
    r = _submit(client, _body(client, reduced), ("nachweis.txt", b"einfacher Text", "text/plain"))
    assert r.status_code == 400 and r.json()["code"] == "proof_rejected"
    # Ungültiges JSON bzw. unbekannte Felder
    r = client.post(f"{PUBLIC}/application", data={"data": "{kein json"})
    assert r.status_code == 400
    r = _submit(client, {**_body(client, normal), "is_member": True})
    assert r.status_code == 400
    assert db.scalar(select(func.count()).select_from(MembershipApplication)) == 0


def test_scanner_outage_rejects_proof(client, portal, monkeypatch):  # noqa: ANN001
    def _down(data: bytes) -> clamav.ScanResult:
        raise clamav.ScannerUnavailable("aus")

    monkeypatch.setattr(clamav, "scan_bytes", _down)
    r = _submit(client, _body(client, portal["Ermäßigt"]["id"]), ("n.pdf", PDF_BYTES, "application/pdf"))
    assert r.status_code == 400 and r.json()["code"] == "scanner_unavailable"


def test_spam_is_dropped_silently_and_ip_limit_applies(db, client, portal):  # noqa: ANN001
    normal = portal["Normaltarif"]["id"]
    # Verstecktes Feld ausgefüllt, zu schnell ausgefüllt: gleiche Antwort, aber kein Antrag, keine E-Mail
    for extra in ({"website": "https://spam.example"}, {"form_token": portal_svc.issue_form_token()}):
        r = _submit(client, _body(client, normal, **extra))
        assert r.status_code == 202 and "Bestätigungslink" in r.json()["message"]
    assert db.scalar(select(func.count()).select_from(MembershipApplication)) == 0
    assert _mails(db, "portal_antrag_bestaetigen") == []
    # Höchstens 3 Bestätigungsmails je Adresse und Tag: der vierte Antrag wird still verworfen
    for _ in range(3):
        assert _submit(client, _body(client, normal)).status_code == 202
    assert _submit(client, _body(client, normal)).status_code == 202
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(MembershipApplication)) == 3
    # 5 Formularversände je IP und Stunde; Spam-Versuche scheitern vorher und zählen nicht, der vierte Antrag schon
    assert _submit(client, _body(client, normal, email="zweite.person@beispiel.example")).status_code == 202
    r = _submit(client, _body(client, normal, email="dritte.person@beispiel.example"))
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"


# ------------------------------------------------------------------------------- Ablauf und Annahme


def test_full_flow_with_direct_debit_question_and_accept(db, client, portal, staff, admin):  # noqa: ANN001
    normal = portal["Normaltarif"]["id"]
    r = _submit(client, _body(client, normal, payment_method="direct_debit", iban=IBAN.lower(), remark="Hallo!"))
    assert r.status_code == 202, r.text
    db.expire_all()
    app = db.execute(select(MembershipApplication)).scalar_one()
    assert app.status == "unconfirmed" and app.reference.startswith("A-") and app.iban_masked.endswith("3000")
    assert IBAN not in app.iban_encrypted.hex() and app.additional_amount == 5
    assert [a["kind"] for a in app.acknowledgements] == ["satzung", "beitragsordnung", "datenschutz"]
    # Unbestätigt: intern nicht sichtbar
    assert staff.client.get(API).json()["items"] == []
    assert staff.client.get(f"{API}/{app.id}").status_code == 404
    mail = _mails(db, "portal_antrag_bestaetigen")[0]
    assert mail.to_address == app.email and app.reference in mail.body_text
    assert "/portal/?seite=bestaetigen#t=" in mail.body_text and "DE89" not in mail.body_text
    # Bestätigen: eingegangen, Eingangsbestätigung, interne Benachrichtigung und Sammelpostfach
    token = _token(mail)
    r = client.post(f"{PUBLIC}/application/confirm", json={"token": token})
    assert r.status_code == 200 and app.reference in r.json()["message"]
    assert client.post(f"{PUBLIC}/application/confirm", json={"token": token}).json()["code"] == "link_invalid"
    db.expire_all()
    assert app.status == "received" and app.confirmed_at is not None
    assert _mails(db, "portal_antrag_eingang")[0].to_address == app.email
    box = _mails(db, "portal_antrag_intern")[0]
    assert box.to_address == "antraege@beispielverein.example" and "Musterfrau" not in box.body_text
    assert f"/app/mitglieder/antraege/{app.id}" in box.body_text
    note = db.execute(select(Notification).where(Notification.type == "portal_antrag")).scalars().all()
    assert len(note) == 1  # nur die Person mit portal.applications, nicht die Administration
    # Liste und Details
    listing = staff.client.get(f"{API}?status=open").json()
    assert listing["open_count"] == 1 and listing["items"][0]["status_label"] == "eingegangen"
    detail = staff.client.get(f"{API}/{app.id}").json()
    assert detail["iban_masked"].endswith("3000") and "iban" not in detail
    assert detail["suggested_number"] == "10.001" and detail["remark"] == "Hallo!"
    assert [e["kind"] for e in detail["events"]] == ["submitted", "confirmed"]
    # Rückfrage per E-Mail, Antwort über den Link
    r = staff.client.post(f"{API}/{app.id}/question", json={"version": detail["version"], "text": "Seit wann?"})
    assert r.status_code == 200 and r.json()["status"] == "question"
    q_mail = _mails(db, "portal_antrag_rueckfrage")[0]
    assert "Seit wann?" in q_mail.body_text and "seite=rueckfrage#t=" in q_mail.body_text
    q_token = _token(q_mail)
    shown = client.post(f"{PUBLIC}/application/question", json={"token": q_token}).json()
    assert shown == {"reference": app.reference, "question": "Seit wann?"}
    assert client.post(f"{PUBLIC}/application/answer", json={"token": q_token, "text": " "}).status_code == 400
    r = client.post(f"{PUBLIC}/application/answer", json={"token": q_token, "text": "Seit Januar."})
    assert r.status_code == 200
    assert client.post(f"{PUBLIC}/application/answer", json={"token": q_token, "text": "x"}).status_code == 400
    detail = staff.client.get(f"{API}/{app.id}").json()
    assert detail["status"] == "in_review" and detail["events"][-1]["text"] == "Seit Januar."
    # Annahme: Mitglied, Beitrag ab Eintritt, Bankverbindung, kein Mandat
    entry = add_months(berlin_today().replace(day=1), 1)
    accept = {
        k: detail[k]
        for k in ("salutation", "title", "first_name", "last_name", "contact_person", "birth_date", "street",
                  "postal_code", "city", "district", "email", "phone", "contribution_type_id", "additional_amount")
    }  # fmt: skip
    accept.update(version=detail["version"], entry_date=entry.isoformat())
    r = staff.client.post(f"{API}/{app.id}/accept", json=accept)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "accepted" and out["contact_number"] == "10.001" and out["decided_by"]
    contact = db.get(Contact, out["contact_id"])
    assert contact.is_member and contact.entry_date == entry and contact.district == "OT Musterdorf"
    assert "A-" in (contact.notes or "") and "Hallo!" in (contact.notes or "")
    assignment = db.execute(select(MemberContribution).where(MemberContribution.contact_id == contact.id))
    a = assignment.scalar_one()
    assert str(a.contribution_type_id) == normal and a.valid_from == entry and a.additional_amount == 5
    bank = db.execute(select(MemberBankAccount).where(MemberBankAccount.contact_id == contact.id)).scalar_one()
    assert bank.iban_masked == app.iban_masked and bank.valid_from == entry
    assert db.scalar(select(func.count()).select_from(SepaMandate)) == 0
    welcome = _mails(db, "portal_antrag_annahme")[0]
    assert (
        "10.001" in welcome.body_text and "Lastschriftmandat" in welcome.body_text and "DE89" not in welcome.body_text
    )
    # Danach keine weiteren Änderungen
    r = staff.client.post(f"{API}/{app.id}/reject", json={"version": out["version"], "reason": "x"})
    assert r.status_code == 400 and r.json()["code"] == "application_state"
    actions = set(db.execute(select(AuditEntry.action).where(AuditEntry.action.like("portal.application.%"))).scalars())
    assert actions >= {"portal.application.submitted", "portal.application.confirmed", "portal.application.question",
                       "portal.application.answered", "portal.application.accepted"}  # fmt: skip


def test_accept_with_manual_number_and_conflicts(db, client, portal, staff):  # noqa: ANN001
    members.save_number_range(db, members.NumberRange(auto=False), None)
    db.commit()
    app = _confirmed(db, client, portal["Normaltarif"]["id"])
    detail = staff.client.get(f"{API}/{app.id}").json()
    assert detail["suggested_number"] is None
    body = {
        "version": detail["version"],
        "last_name": "Musterfrau",
        "first_name": "Erika",
        "entry_date": berlin_today().isoformat(),
        "contribution_type_id": portal["Normaltarif"]["id"],
    }
    r = staff.client.post(f"{API}/{app.id}/accept", json=body)
    assert r.status_code == 400 and "number" in r.json()["field_errors"]
    r = staff.client.post(f"{API}/{app.id}/accept", json={**body, "version": body["version"] + 1, "number": "77"})
    assert r.status_code == 409
    r = staff.client.post(f"{API}/{app.id}/accept", json={**body, "number": "77"})
    assert r.status_code == 200 and r.json()["contact_number"] == "77"


def test_minor_needs_guardian_who_confirms(db, client, portal, staff):  # noqa: ANN001
    today = berlin_today()
    body = _body(
        client,
        portal["Ermäßigt"]["id"],
        first_name="Max",
        birth_date=date(today.year - 15, 3, 1).isoformat(),
        email="max@beispiel.example",
        guardian_name="Erika Musterfrau",
        guardian_email="erika.musterfrau@beispiel.example",
    )
    r = _submit(client, body, ("ausweis.png", PNG_BYTES, "image/png"))
    assert r.status_code == 202, r.text
    db.expire_all()
    assert _mails(db, "portal_antrag_bestaetigen") == []
    mail = _mails(db, "portal_antrag_zustimmung")[0]
    assert mail.to_address == "erika.musterfrau@beispiel.example" and "Max Musterfrau" in mail.body_text
    app = db.execute(select(MembershipApplication)).scalar_one()
    assert app.proof_kind == "png" and app.proof_file_name == "ausweis.png" and app.proof_storage_key
    assert client.post(f"{PUBLIC}/application/confirm", json={"token": _token(mail)}).status_code == 200
    db.expire_all()
    assert {m.to_address for m in _mails(db, "portal_antrag_eingang")} == {
        "max@beispiel.example",
        "erika.musterfrau@beispiel.example",
    }
    # Nachweis nur mit Protokoll
    r = staff.client.get(f"{API}/{app.id}/proof")
    assert r.status_code == 200 and r.content == PNG_BYTES and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store"
    detail = staff.client.get(f"{API}/{app.id}").json()
    assert detail["minor"] is True and detail["events"][-1]["kind"] == "proof_viewed"
    # 0.7.5 (I-4): Die Annahme legt die Vertretung an; Zustimmung am Tag der Bestätigung
    accept = {
        k: detail[k]
        for k in ("salutation", "title", "first_name", "last_name", "contact_person", "birth_date", "street",
                  "postal_code", "city", "district", "email", "phone", "contribution_type_id", "additional_amount")
    }  # fmt: skip
    accept.update(version=detail["version"], entry_date=add_months(today.replace(day=1), 1).isoformat())
    r = staff.client.post(f"{API}/{app.id}/accept", json=accept)
    assert r.status_code == 200, r.text
    g = staff.client.get(f"/api/internal/v1/members/{r.json()['contact_id']}/guardians").json()
    assert g["minor"] is True and g["missing"] is False and g["consent_on"] == today.isoformat()
    assert [(x["name"], x["email"]) for x in g["guardians"]] == [
        ("Erika Musterfrau", "erika.musterfrau@beispiel.example")
    ]


def test_reject_withdraw_and_rights(db, client, client_factory, portal, staff, admin):  # noqa: ANN001
    normal = portal["Normaltarif"]["id"]
    first = _confirmed(db, client, normal)
    second = _confirmed(db, client, normal, email="zweite@beispiel.example", last_name="Beispiel")
    # Ohne portal.applications kein Zugriff: Administration, neue Konten, reine Beitragsverwaltung
    make_user(db, "ohne.recht")
    make_user(db, "nur.beitrag", roles=["contribution_management"])
    make_role(db, "nur_lesen", ["members.read"])
    make_user(db, "nur.lesen", roles=["nur_lesen"])
    for s in (admin, login(client_factory(), "ohne.recht"), login(client_factory(), "nur.beitrag"),
              login(client_factory(), "nur.lesen")):  # fmt: skip
        assert s.client.get(API).status_code == 403
        assert s.client.get(f"{API}/{first.id}").status_code == 403
        assert s.client.post(f"{API}/{first.id}/reject", json={"version": 1, "reason": "x"}).status_code == 403
    # Ablehnung mit Mitteilung; interne Begründung nicht in der E-Mail
    v = staff.client.get(f"{API}/{first.id}").json()["version"]
    r = staff.client.post(f"{API}/{first.id}/reject", json={"version": v, "reason": " "})
    assert r.status_code == 400
    r = staff.client.post(
        f"{API}/{first.id}/reject", json={"version": v, "reason": "Doppelt", "message": "Sie sind bereits Mitglied."}
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["decision_note"] == "Doppelt"
    mail = _mails(db, "portal_antrag_ablehnung")[0]
    assert "bereits Mitglied" in mail.body_text and "Doppelt" not in mail.body_text
    # Rückzug über den Antwortlink
    v = staff.client.get(f"{API}/{second.id}").json()["version"]
    staff.client.post(f"{API}/{second.id}/review", json={"version": v})
    v = staff.client.get(f"{API}/{second.id}").json()["version"]
    staff.client.post(f"{API}/{second.id}/question", json={"version": v, "text": "Noch Interesse?"})
    token = _token(_mails(db, "portal_antrag_rueckfrage")[0])
    r = client.post(f"{PUBLIC}/application/answer", json={"token": token, "withdraw": True})
    assert r.status_code == 200 and "zurückgezogen" in r.json()["message"]
    listing = staff.client.get(API).json()
    assert {i["status"] for i in listing["items"]} == {"rejected", "withdrawn"} and listing["open_count"] == 0


def test_mark_withdrawn_and_duplicate_hints(db, client, portal, staff):  # noqa: ANN001
    existing = staff.client.post(
        "/api/internal/v1/members",
        json={"kind": "person", "is_member": True, "last_name": "Musterfrau", "first_name": "Erika",
              "email": "Erika.Musterfrau@beispiel.example"},
    )  # fmt: skip
    assert existing.status_code == 201
    app = _confirmed(db, client, portal["Normaltarif"]["id"])
    detail = staff.client.get(f"{API}/{app.id}").json()
    assert detail["duplicates"][0]["reasons"] == ["gleiche E-Mail-Adresse"]
    r = staff.client.post(f"{API}/{app.id}/withdrawn", json={"version": detail["version"], "note": "Telefonisch"})
    assert r.status_code == 200 and r.json()["status"] == "withdrawn" and r.json()["duplicates"] == []


def test_unconfirmed_applications_are_deleted_after_seven_days(db, client, portal, documents_dir):  # noqa: ANN001
    r = _submit(client, _body(client, portal["Ermäßigt"]["id"]), ("n.pdf", PDF_BYTES, "application/pdf"))
    assert r.status_code == 202
    db.expire_all()
    app = db.execute(select(MembershipApplication)).scalar_one()
    stored = applications._proof_path(app.proof_storage_key)
    assert stored.exists() and PDF_BYTES not in stored.read_bytes()  # verschlüsselt abgelegt
    assert applications.cleanup_unconfirmed(db, utcnow() + timedelta(days=6)) == 0
    assert applications.cleanup_unconfirmed(db, utcnow() + timedelta(days=8)) == 1
    db.commit()
    assert not stored.exists()
    assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 0
