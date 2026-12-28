# ruff: noqa: F811  (Fixtures aus test_applications werden als Parameter verwendet)
"""Beitragsänderung im Mitgliederportal (0.6.2, V-P-03, W-9, W-10) und Löschliste für Anträge (W-13).

Ausschließlich erfundene Personen und Adressen (V-X-04).
"""

import re
import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.time import berlin_today, utcnow
from app.domain.contributions import add_months
from app.models import (
    AuditEntry,
    ChangeRequestEvent,
    Contact,
    ContributionChangeRequest,
    EmailMessage,
    MemberContribution,
    MembershipApplication,
    Notification,
)
from app.services import contribution_changes as svc
from app.services import portal as portal_svc
from app.services import privacy
from tests.api.test_applications import _confirmed, clean_scan, portal, staff  # noqa: F401
from tests.conftest import login, make_role, make_user

PUBLIC = "/api/public/v1/portal"
API = "/api/internal/v1/change-requests"
MEMBERS = "/api/internal/v1/members"
CONTRIB = "/api/internal/v1/contributions"
EMAIL = "max.beispiel@beispiel.example"


def _member(staff, *, number: str = "10.081", email: str | None = EMAIL, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {
        "kind": "person",
        "is_member": True,
        "number": number,
        "first_name": "Max",
        "last_name": "Beispiel",
        "email": email,
        "entry_date": "2020-01-01",
        **extra,
    }
    r = staff.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _assign(staff, contact_id: str, type_id: str, valid_from: str, **extra):  # noqa: ANN001, ANN003, ANN202
    r = staff.client.post(
        f"{CONTRIB}/members/{contact_id}",
        json={"contribution_type_id": type_id, "valid_from": valid_from, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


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


def _identify(client, number: str = "10.081", email: str = EMAIL, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {
        "member_number": number,
        "email": email,
        "form_token": portal_svc.issue_form_token(time.time() - 10),
        "website": "",
        **extra,
    }
    return client.post(f"{PUBLIC}/change/link", json=body)


def _link(db, client, **kw) -> str:  # noqa: ANN001, ANN003
    before = len(_mails(db, "portal_aenderung_link"))
    r = _identify(client, **kw)
    assert r.status_code == 202, r.text
    db.expire_all()
    mails = _mails(db, "portal_aenderung_link")
    assert len(mails) == before + 1
    return _token(mails[-1])


@pytest.fixture
def member(db, staff, portal):  # noqa: ANN001, ANN201
    """Mitglied mit jährlichem Normaltarif ab 01.01. des laufenden Jahres (Rechnung des Jahres schon erstellt)."""
    c = _member(staff)
    year = berlin_today().year
    a = _assign(
        staff,
        c["id"],
        portal["Normaltarif"]["id"],
        f"{year}-01-01",
        next_invoice_date=f"{year + 1}-01-01",
    )
    return {"contact": c, "assignment": a, "types": portal}


# ---------------------------------------------------------------------------------- Identifizierung


def test_link_only_for_matching_member_and_same_answer(db, client, member) -> None:  # noqa: ANN001
    ok = _identify(client, number=" 10081 ", email="Max.Beispiel@Beispiel.example")
    wrong_mail = _identify(client, email="jemand@beispiel.example")
    unknown = _identify(client, number="99.999")
    assert ok.status_code == wrong_mail.status_code == unknown.status_code == 202
    assert ok.json() == wrong_mail.json() == unknown.json()
    db.expire_all()
    mails = _mails(db, "portal_aenderung_link")
    assert len(mails) == 1
    assert mails[0].to_address == EMAIL
    assert "30 Minuten" in mails[0].body_text
    assert "/portal/?seite=aenderung#t=" in mails[0].body_text


def test_link_not_for_former_or_archived_member_or_without_email(db, client, staff, portal) -> None:  # noqa: ANN001
    _member(staff, number="10.100", exit_date=(berlin_today() - timedelta(days=1)).isoformat())
    _member(staff, number="10.101", email=None)
    _member(staff, number="10.102", is_member=False)
    for number in ("10.100", "10.101", "10.102"):
        assert _identify(client, number=number).status_code == 202
    db.expire_all()
    assert _mails(db, "portal_aenderung_link") == []


def test_link_spam_and_disabled_portal(db, client, admin, member) -> None:  # noqa: ANN001
    assert _identify(client, website="https://spam.example").status_code == 202
    db.expire_all()
    assert _mails(db, "portal_aenderung_link") == []
    from tests.api.test_portal import _put

    assert _put(admin, enabled=False).status_code == 200
    assert _identify(client).status_code == 503
    assert client.get(f"{PUBLIC}/change/start").status_code == 503


# ------------------------------------------------------------------------------- Formular und Antrag


def test_form_shows_current_contribution_and_earliest(db, client, member) -> None:  # noqa: ANN001
    token = _link(db, client)
    r = client.post(f"{PUBLIC}/change/form", json={"token": token})
    assert r.status_code == 200, r.text
    f = r.json()
    year = berlin_today().year
    assert f["member_number"] == "10.081"
    assert f["current"]["name"] == "Normaltarif"
    assert f["current"]["amount"] == "40.00"
    # Bereits für das laufende Jahr abgerechnet: frühestens zum nächsten Jahr (W-10)
    assert f["earliest"] == f"{year + 1}-01-01"
    assert f["latest"] == f"{year + 2}-01-01"
    names = [o["name"] for o in f["offers"]]
    assert "Normaltarif" in names and "Ermäßigt" in names and "Ehrenamt intern" not in names
    # Ansehen verbraucht den Link nicht
    assert client.post(f"{PUBLIC}/change/form", json={"token": token}).status_code == 200
    assert client.post(f"{PUBLIC}/change/form", json={"token": "ungueltig"}).status_code == 400


def test_earliest_from_rules(db, staff, portal) -> None:  # noqa: ANN001
    today = date(2027, 3, 10)
    c = _member(staff)
    contact = db.get(Contact, c["id"])
    assert svc.earliest_from(db, None, today) == date(2027, 3, 11)
    _assign(
        staff, c["id"], portal["Normaltarif"]["id"], "2027-01-01", interval="monthly", next_invoice_date="2027-03-01"
    )
    db.expire_all()
    a = svc.current_assignment(db, contact.id, today)
    assert a is not None
    # Monatlich, März schon begonnen: frühestens 01.04.
    assert svc.earliest_from(db, a, today) == date(2027, 4, 1)
    # Nächste Rechnung liegt in der Zukunft: Beginn dieses Zeitraums
    a.next_invoice_date = date(2027, 6, 1)
    assert svc.earliest_from(db, a, today) == date(2027, 6, 1)


def test_submit_change_and_staff_notified(db, client, staff, member) -> None:  # noqa: ANN001
    token = _link(db, client)
    year = berlin_today().year
    body = {
        "token": token,
        "contribution_type_id": member["types"]["Ermäßigt"]["id"],
        "additional_amount": 3,
        "desired_from": f"{year + 1}-01-01",
        "remark": "Ich bin jetzt in Rente.",
    }
    r = client.post(f"{PUBLIC}/change", json=body)
    assert r.status_code == 200, r.text
    ref = r.json()["reference"]
    assert ref.startswith("B-") and len(ref) == 10
    db.expire_all()
    req = db.execute(select(ContributionChangeRequest).where(ContributionChangeRequest.reference == ref)).scalar_one()
    assert req.status == "received"
    assert req.additional_amount == Decimal("3.00")
    assert req.assignment_id is not None
    assert _mails(db, "portal_aenderung_eingang")[-1].to_address == EMAIL
    box = _mails(db, "portal_aenderung_intern")[-1]
    assert box.to_address == "antraege@beispielverein.example"
    assert "Rente" not in box.body_text and "Beispiel" not in box.body_text
    assert db.execute(
        select(Notification).where(Notification.link == f"/mitglieder/beitragsaenderungen/{req.id}")
    ).first()
    # Link verbraucht
    assert client.post(f"{PUBLIC}/change", json=body).status_code == 400
    # Zweiter Antrag, solange einer offen ist: abgelehnt mit Hinweis
    token2 = _link(db, client)
    r = client.post(f"{PUBLIC}/change", json={**body, "token": token2})
    assert r.status_code == 400 and r.json()["code"] == "change_open"
    assert client.post(f"{PUBLIC}/change/form", json={"token": token2}).json()["open_reference"] == ref


def test_submit_validation_keeps_link(db, client, member) -> None:  # noqa: ANN001
    token = _link(db, client)
    year = berlin_today().year
    base = {"token": token, "contribution_type_id": member["types"]["Ermäßigt"]["id"], "desired_from": f"{year}-12-31"}
    r = client.post(f"{PUBLIC}/change", json=base)
    assert r.status_code == 400 and "desired_from" in r.json()["field_errors"]
    r = client.post(f"{PUBLIC}/change", json={**base, "desired_from": f"{year + 3}-01-01"})
    assert r.status_code == 400 and "desired_from" in r.json()["field_errors"]
    # Keine Änderung
    same = {**base, "contribution_type_id": member["types"]["Normaltarif"]["id"], "desired_from": f"{year + 1}-01-01"}
    r = client.post(f"{PUBLIC}/change", json=same)
    assert r.status_code == 400 and "contribution_type_id" in r.json()["field_errors"]
    # Nicht angebotener Beitrag
    r = client.post(f"{PUBLIC}/change", json={**same, "contribution_type_id": member["types"]["Ehrenamt intern"]["id"]})
    assert r.status_code == 400 and "contribution_type_id" in r.json()["field_errors"]
    # Nach den Fehlern ist der Link noch gültig: nur zusätzlichen Betrag ändern geht
    r = client.post(f"{PUBLIC}/change", json={**same, "additional_amount": 10})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------------------ Interne Bearbeitung


def _submitted(db, client, member, **extra):  # noqa: ANN001, ANN003, ANN202
    token = _link(db, client)
    year = berlin_today().year
    body = {
        "token": token,
        "contribution_type_id": member["types"]["Ermäßigt"]["id"],
        "additional_amount": 2,
        "desired_from": f"{year + 1}-01-01",
        **extra,
    }
    r = client.post(f"{PUBLIC}/change", json=body)
    assert r.status_code == 200, r.text
    db.expire_all()
    return db.execute(
        select(ContributionChangeRequest).where(ContributionChangeRequest.reference == r.json()["reference"])
    ).scalar_one()


def test_approve_creates_successor_assignment(db, client, staff, member) -> None:  # noqa: ANN001
    req = _submitted(db, client, member)
    year = berlin_today().year
    r = staff.client.get(API, params={"status": "open"})
    assert r.status_code == 200 and r.json()["open_count"] == 1
    d = staff.client.get(f"{API}/{req.id}").json()
    assert d["current"]["name"] == "Normaltarif"
    assert d["requested"]["name"] == "Ermäßigt"
    assert d["proposed_from"] == f"{year + 1}-01-01"
    assert d["assignment_changed"] is False
    # Termin vor dem frühesten: abgelehnt
    r = staff.client.post(f"{API}/{req.id}/approve", json={"version": d["version"], "effective_from": f"{year}-06-01"})
    assert r.status_code == 400
    r = staff.client.post(f"{API}/{req.id}/approve", json={"version": d["version"]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "approved" and out["effective_from"] == f"{year + 1}-01-01"
    db.expire_all()
    old = db.get(MemberContribution, member["assignment"]["id"])
    new = db.get(MemberContribution, out["new_assignment_id"])
    assert old.valid_to == date(year, 12, 31)
    assert new.valid_from == date(year + 1, 1, 1)
    assert new.additional_amount == Decimal("2.00")
    assert new.previous_id == old.id
    mail = _mails(db, "portal_aenderung_genehmigt")[-1]
    assert "Ermäßigt (20,00 € jährlich) zuzüglich 2,00 €" in mail.body_text
    assert f"01.01.{year + 1}" in mail.body_text
    assert db.execute(select(AuditEntry).where(AuditEntry.action == "portal.change.approved")).first()
    # Nicht doppelt
    assert staff.client.post(f"{API}/{req.id}/approve", json={"version": out["version"]}).status_code == 400


def test_question_answer_and_withdraw(db, client, staff, member) -> None:  # noqa: ANN001
    req = _submitted(db, client, member)
    v = staff.client.post(f"{API}/{req.id}/review", json={"version": req.version}).json()["version"]
    r = staff.client.post(f"{API}/{req.id}/question", json={"version": v, "text": "Bitte Rentenbescheid zusenden."})
    assert r.status_code == 200 and r.json()["status"] == "question"
    db.expire_all()
    token = _token(_mails(db, "portal_aenderung_rueckfrage")[-1])
    q = client.post(f"{PUBLIC}/application/question", json={"token": token})
    assert q.status_code == 200 and q.json()["reference"] == req.reference
    r = client.post(f"{PUBLIC}/application/answer", json={"token": token, "text": "Schicke ich per Post."})
    assert r.status_code == 200, r.text
    db.expire_all()
    d = staff.client.get(f"{API}/{req.id}").json()
    assert d["status"] == "in_review"
    assert [e["kind"] for e in d["events"]] == ["submitted", "review", "question", "answer"]
    # Zweite Rückfrage, Rückzug durch das Mitglied
    staff.client.post(f"{API}/{req.id}/question", json={"version": d["version"], "text": "Noch etwas?"})
    db.expire_all()
    token = _token(_mails(db, "portal_aenderung_rueckfrage")[-1])
    r = client.post(f"{PUBLIC}/application/answer", json={"token": token, "withdraw": True})
    assert r.status_code == 200 and "zurückgezogen" in r.json()["message"]
    db.expire_all()
    assert db.get(ContributionChangeRequest, req.id).status == "withdrawn"


def test_reject_and_mark_withdrawn(db, client, staff, member) -> None:  # noqa: ANN001
    req = _submitted(db, client, member)
    r = staff.client.post(f"{API}/{req.id}/reject", json={"version": req.version, "reason": "", "message": None})
    assert r.status_code == 400
    r = staff.client.post(
        f"{API}/{req.id}/reject",
        json={"version": req.version, "reason": "Kein Nachweis", "message": "Bitte Nachweis beilegen."},
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    db.expire_all()
    assert "Bitte Nachweis beilegen." in _mails(db, "portal_aenderung_ablehnung")[-1].body_text
    # Nach der Entscheidung ist ein neuer Antrag möglich, Rückzug auf anderem Weg
    req2 = _submitted(db, client, member)
    r = staff.client.post(f"{API}/{req2.id}/withdrawn", json={"version": req2.version, "note": "Anruf am Telefon"})
    assert r.status_code == 200 and r.json()["status"] == "withdrawn"


def test_permission_required(db, client_factory, member) -> None:  # noqa: ANN001
    make_role(db, "nur_lesen", ["members.read"])
    make_user(db, "leser.aenderung", roles=["nur_lesen"])
    s = login(client_factory(), "leser.aenderung")
    assert s.client.get(API).status_code == 403


# ------------------------------------------------------------------------------- Löschliste (W-13)


def test_rejected_requests_in_deletion_list(db, client, staff, admin, client_factory, member) -> None:  # noqa: ANN001
    req = _submitted(db, client, member)
    req_id, req_ref, req_version = req.id, req.reference, req.version
    staff.client.post(f"{API}/{req_id}/reject", json={"version": req_version, "reason": "Doppelt"})
    application = _confirmed(db, client, member["types"]["Normaltarif"]["id"], email="erika.muster@beispiel.example")
    application.status, application.decided_at, application.decision_note = "rejected", utcnow(), "Kein Interesse"
    db.commit()
    app_id = application.id
    today = berlin_today()
    assert privacy.change_candidates(db, today) == []
    later = add_months(today, 6)
    changes = privacy.change_candidates(db, later)
    apps = privacy.application_candidates(db, later)
    assert [c.change_request.id for c in changes] == [req_id]
    assert [c.application.id for c in apps] == [app_id]

    make_role(db, "loeschung", ["privacy.deletions"])
    make_user(db, "ds.eins", roles=["loeschung"])
    make_user(db, "ds.zwei", roles=["loeschung"])
    one, two = login(client_factory(), "ds.eins"), login(client_factory(), "ds.zwei")
    from app.services import privacy as psvc

    # Fälligkeit liegt in der Zukunft: Antrag vorab in die Vergangenheit setzen
    past = utcnow() - timedelta(days=200)
    db.get(ContributionChangeRequest, req_id).decided_at = past
    db.get(MembershipApplication, app_id).decided_at = past
    db.commit()
    ov = one.client.get("/api/internal/v1/privacy/deletions").json()
    kinds = {c["kind"]: c for c in ov["candidates"]}
    assert kinds["change_request"]["reference"] == req_ref
    assert kinds["application"]["contact_id"] is None
    assert kinds["application"]["contact_name"]
    for cand in (kinds["change_request"], kinds["application"]):
        body = {"kind": cand["kind"], "application_id": cand["application_id"],
                "change_request_id": cand["change_request_id"], "contact_id": cand["contact_id"]}  # fmt: skip
        r = one.client.post("/api/internal/v1/privacy/deletions", json=body)
        assert r.status_code == 201, r.text
        r2 = two.client.post(
            f"/api/internal/v1/privacy/deletions/{r.json()['id']}/approve", json={"version": r.json()["version"]}
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["status"] == "executed"
        assert r2.json()["reference"] == cand["reference"]
    db.expire_all()
    assert db.get(ContributionChangeRequest, req_id) is None
    assert db.get(MembershipApplication, app_id) is None
    assert db.execute(select(ChangeRequestEvent).where(ChangeRequestEvent.change_request_id == req_id)).first() is None
    assert psvc.change_candidates(db, add_months(today, 12)) == []


def test_anonymize_contact_removes_portal_requests(db, client, staff, member) -> None:  # noqa: ANN001
    req = _submitted(db, client, member)
    req_id, req_version = req.id, req.version
    staff.client.post(f"{API}/{req_id}/reject", json={"version": req_version, "reason": "Doppelt"})
    db.expire_all()
    contact = db.get(Contact, member["contact"]["id"])
    result = privacy.anonymize_contact(db, contact, privacy.audit.SYSTEM, berlin_today())
    db.commit()
    assert result.get("change_requests") == 1
    assert db.get(ContributionChangeRequest, req_id) is None


def test_disclosure_lists_portal_requests(db, client, staff, member) -> None:  # noqa: ANN001
    from app.services import disclosure

    req = _submitted(db, client, member)
    db.expire_all()
    contact = db.get(Contact, member["contact"]["id"])
    secs = disclosure.sections(db, contact, berlin_today())
    sec = next(s for s in secs if s.heading == "Anträge aus dem Mitgliederportal")
    assert sec.table is not None
    assert sec.table.rows[0][2] == req.reference
    assert "Ermäßigt zuzüglich 2,00" in sec.table.rows[0][1]
