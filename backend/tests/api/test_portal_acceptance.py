# ruff: noqa: F811  (Fixtures aus test_applications werden als Parameter verwendet)
"""Fachabnahme AT-12 und Missbrauchstests des Mitgliederportals (0.6.3, V-P-01 bis V-P-04).

AT-12: Portal-Antrag neu, Änderung in der Zukunft, unberechtigter Zugriff auf ein fremdes Mitglied – Aufnahme erst nach
Freigabe, historischer Tarif bleibt, fremder Zugriff verweigert. Ausschließlich erfundene Personen (V-X-04).
"""

import json
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.api.internal.admin.portal import _scope
from app.core.time import berlin_today
from app.models import Contact, Invoice, MemberContribution, PortalVerification
from app.services import audit, billing
from tests.api.test_applications import (  # noqa: F401
    _body,
    _confirmed,
    _submit,
    clean_scan,
    portal,
    staff,
)
from tests.api.test_applications import _mails as app_mails
from tests.api.test_applications import _token as app_token
from tests.api.test_change_requests import EMAIL, _assign, _identify, _link, _member, _token
from tests.api.test_change_requests import _mails as change_mails
from tests.conftest import login, make_user

PUBLIC = "/api/public/v1/portal"
APPLICATIONS = "/api/internal/v1/applications"
CHANGES = "/api/internal/v1/change-requests"


def _contacts(db, last_name: str) -> int:  # noqa: ANN001
    return db.scalar(select(func.count()).select_from(Contact).where(Contact.last_name == last_name)) or 0


# ------------------------------------------------------------------------------------------ AT-12 (1)


def test_at12_new_application_becomes_member_only_after_approval(db, client, portal, staff) -> None:  # noqa: ANN001
    # Eingereicht, aber nicht bestätigt: kein Antrag in der Bearbeitung, kein Kontakt
    r = _submit(client, _body(client, portal["Normaltarif"]["id"]))
    assert r.status_code == 202, r.text
    assert staff.client.get(APPLICATIONS).json()["items"] == []
    assert _contacts(db, "Musterfrau") == 0
    # Bestätigt, in Prüfung, mit Rückfrage: weiterhin kein Kontakt und kein Beitrag
    db.expire_all()
    token = app_token(app_mails(db, "portal_antrag_bestaetigen")[-1])
    assert client.post(f"{PUBLIC}/application/confirm", json={"token": token}).status_code == 200
    app = staff.client.get(APPLICATIONS).json()["items"][0]
    app = staff.client.get(f"{APPLICATIONS}/{app['id']}").json()
    d = staff.client.post(f"{APPLICATIONS}/{app['id']}/review", json={"version": app["version"]}).json()
    d = staff.client.post(f"{APPLICATIONS}/{app['id']}/question", json={"version": d["version"], "text": "Ab wann?"})
    assert d.status_code == 200
    db.expire_all()
    assert _contacts(db, "Musterfrau") == 0
    assert db.scalar(select(func.count()).select_from(MemberContribution)) == 0
    # Erst die Annahme durch eine berechtigte Person legt Mitglied und Beitrag an
    fields = ("salutation", "first_name", "last_name", "birth_date", "street", "postal_code", "city", "email",
              "contribution_type_id", "additional_amount")  # fmt: skip
    detail = staff.client.get(f"{APPLICATIONS}/{app['id']}").json()
    accept = {k: detail[k] for k in fields} | {"version": detail["version"], "entry_date": detail["desired_entry"]}
    r = staff.client.post(f"{APPLICATIONS}/{app['id']}/accept", json=accept)
    assert r.status_code == 400  # offene Rückfrage
    q = client.post(
        f"{PUBLIC}/application/answer",
        json={"token": app_token(app_mails(db, "portal_antrag_rueckfrage")[-1]), "text": "Ab sofort."},
    )
    assert q.status_code == 200
    detail = staff.client.get(f"{APPLICATIONS}/{app['id']}").json()
    accept = {k: detail[k] for k in fields} | {"version": detail["version"], "entry_date": detail["desired_entry"]}
    r = staff.client.post(f"{APPLICATIONS}/{app['id']}/accept", json=accept)
    assert r.status_code == 200, r.text
    db.expire_all()
    contact = db.get(Contact, r.json()["contact_id"])
    assert contact.is_member and contact.last_name == "Musterfrau"
    assert db.scalar(select(func.count()).select_from(MemberContribution)) == 1


# ------------------------------------------------------------------------------------------ AT-12 (2)


def test_at12_future_change_keeps_historic_tariff(db, client, staff, portal) -> None:  # noqa: ANN001
    year = berlin_today().year
    c = _member(staff)
    _assign(staff, c["id"], portal["Normaltarif"]["id"], f"{year}-01-01", additional_amount="3.00")
    # Rechnung des laufenden Jahres zum bisherigen Tarif (Entwurf)
    created = billing.generate(db, audit.SYSTEM, origin="manual", today=berlin_today())
    db.commit()
    assert created.created == 1
    old_invoice = db.execute(select(Invoice).where(Invoice.contact_id == c["id"])).scalar_one()
    before = (old_invoice.period_start, old_invoice.base_amount, old_invoice.additional_amount, old_invoice.total)
    assert before == (date(year, 1, 1), Decimal("40.00"), Decimal("3.00"), Decimal("43.00"))
    # Antrag auf Ermäßigung ab dem nächsten Jahr, genehmigt
    token = _link(db, client)
    body = {
        "token": token,
        "contribution_type_id": portal["Ermäßigt"]["id"],
        "additional_amount": 0,
        "desired_from": f"{year + 1}-01-01",
    }
    r = client.post(f"{PUBLIC}/change", json=body)
    assert r.status_code == 200, r.text
    req = staff.client.get(
        f"{CHANGES}/{staff.client.get(CHANGES, params={'status': 'open'}).json()['items'][0]['id']}"
    ).json()
    r = staff.client.post(f"{CHANGES}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 200, r.text
    db.expire_all()
    # Historischer Tarif bleibt: Rechnung und bisherige Zuordnung unverändert bis zum Vortag
    old_invoice = db.get(Invoice, old_invoice.id)
    assert (
        old_invoice.period_start,
        old_invoice.base_amount,
        old_invoice.additional_amount,
        old_invoice.total,
    ) == before
    old = db.get(MemberContribution, old_invoice.member_contribution_id)
    assert str(old.contribution_type_id) == portal["Normaltarif"]["id"]
    assert old.valid_to == date(year, 12, 31) and old.additional_amount == Decimal("3.00")
    # Die nächste Rechnung entsteht zum neuen Tarif
    created = billing.generate(db, audit.SYSTEM, origin="manual", today=date(year + 1, 1, 1))
    db.commit()
    assert created.created == 1
    new_invoice = db.execute(
        select(Invoice).where(Invoice.contact_id == c["id"], Invoice.period_start == date(year + 1, 1, 1))
    ).scalar_one()
    assert str(new_invoice.contribution_type_id) == portal["Ermäßigt"]["id"]
    assert new_invoice.total == Decimal("20.00") and new_invoice.member_contribution_id != old.id


# ------------------------------------------------------------------------------------------ AT-12 (3)


def test_at12_access_to_other_member_is_denied(db, client, client_factory, staff, portal) -> None:  # noqa: ANN001
    year = berlin_today().year
    a = _member(staff)
    b = _member(staff, number="10.082", email="erna.beispiel@beispiel.example", first_name="Erna")
    for m in (a, b):
        _assign(staff, m["id"], portal["Normaltarif"]["id"], f"{year}-01-01", next_invoice_date=f"{year + 1}-01-01")
    # Nummer von B mit Adresse von A: keine E-Mail (dieselbe Antwort wie bei Erfolg)
    sent = len(change_mails(db, "portal_aenderung_link"))
    r_cross = _identify(client, number="10.082", email=EMAIL)
    r_ok = _identify(client, number="10.081", email=EMAIL)
    assert r_cross.status_code == r_ok.status_code == 202 and r_cross.json() == r_ok.json()
    db.expire_all()
    mails = change_mails(db, "portal_aenderung_link")
    assert len(mails) == sent + 1 and mails[-1].to_address == EMAIL
    token = _token(mails[-1])
    # Der Link zeigt nur das eigene Mitglied und lässt sich nicht auf ein anderes lenken
    form = client.post(f"{PUBLIC}/change/form", json={"token": token}).json()
    assert form["member_number"] == "10.081" and "Erna" not in str(form)
    body = {
        "token": token,
        "contribution_type_id": portal["Ermäßigt"]["id"],
        "additional_amount": 0,
        "desired_from": f"{year + 1}-01-01",
    }
    r = client.post(f"{PUBLIC}/change", json={**body, "contact_id": b["id"]})
    assert r.status_code in (400, 422)
    r = client.post(f"{PUBLIC}/change", json=body)
    assert r.status_code == 200
    staff_items = staff.client.get(CHANGES, params={"status": "open"}).json()["items"]
    assert [i["contact_id"] for i in staff_items] == [a["id"]]
    # Verbrauchter, gefälschter oder abgelaufener Link: dieselbe Ablehnung
    for t in (token, token[:-2] + "xx", "A" * 43):
        r = client.post(f"{PUBLIC}/change/form", json={"token": t})
        assert r.status_code == 400 and r.json()["code"] == "link_invalid", r.text
    token2 = _link(db, client, number="10.082", email="erna.beispiel@beispiel.example")
    v = db.execute(select(PortalVerification).order_by(PortalVerification.created_at.desc())).scalars().first()
    v.expires_at = v.created_at - timedelta(seconds=1)
    db.commit()
    assert client.post(f"{PUBLIC}/change/form", json={"token": token2}).json()["code"] == "link_invalid"
    # Links sind an ihren Zweck gebunden: ein Bestätigungslink öffnet keine Beitragsänderung
    _submit(client, _body(client, portal["Normaltarif"]["id"]))
    db.expire_all()
    confirm_token = app_token(app_mails(db, "portal_antrag_bestaetigen")[-1])
    assert client.post(f"{PUBLIC}/change/form", json={"token": confirm_token}).status_code == 400
    assert client.post(f"{PUBLIC}/application/question", json={"token": confirm_token}).status_code == 400
    # Interne Schnittstellen ohne Anmeldung: nie erreichbar
    anon = client_factory()
    for path in (CHANGES, APPLICATIONS, "/api/internal/v1/members", f"/api/internal/v1/members/{b['id']}"):
        assert anon.get(path).status_code == 401, path


# ------------------------------------------------------------------------------------- Missbrauchstests


def test_public_responses_set_no_cookies_and_allow_no_foreign_origin(client, portal) -> None:  # noqa: ANN001
    for method, path in (("get", "/info"), ("get", "/application/form"), ("get", "/change/start")):
        r = getattr(client, method)(f"{PUBLIC}{path}", headers={"Origin": "https://fremd.example"})
        assert r.status_code == 200, path
        assert "set-cookie" not in r.headers, path
        assert "access-control-allow-origin" not in r.headers, path
    pre = client.options(
        f"{PUBLIC}/application",
        headers={"Origin": "https://fremd.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in pre.headers


def test_control_characters_are_rejected(db, client, staff, portal) -> None:  # noqa: ANN001
    # Aufnahmeantrag: Steuerzeichen in Namen und Anschrift abgelehnt, Zeilenumbruch in der Bemerkung erlaubt
    body = _body(client, portal["Normaltarif"]["id"], last_name="Muster\x00frau", city="Beispiel\u2028stadt")
    r = _submit(client, body)
    assert r.status_code == 400
    assert set(r.json()["field_errors"]) >= {"last_name", "city"}
    r = _submit(client, _body(client, portal["Normaltarif"]["id"], remark="Zeile 1\nZeile 2\tmit Tab"))
    assert r.status_code == 202, r.text
    # Beitragsänderung: Bemerkung mit Steuerzeichen abgelehnt, der Link bleibt gültig
    year = berlin_today().year
    m = _member(staff)
    _assign(staff, m["id"], portal["Normaltarif"]["id"], f"{year}-01-01", next_invoice_date=f"{year + 1}-01-01")
    token = _link(db, client)
    body = {
        "token": token,
        "contribution_type_id": portal["Ermäßigt"]["id"],
        "additional_amount": 0,
        "desired_from": f"{year + 1}-01-01",
        "remark": "Bitte \x1b[31m",
    }
    r = client.post(f"{PUBLIC}/change", json=body)
    assert r.status_code == 400 and "remark" in r.json()["field_errors"]
    assert client.post(f"{PUBLIC}/change", json={**body, "remark": "Danke"}).status_code == 200
    # Antwort auf eine Rückfrage
    req = staff.client.get(
        f"{CHANGES}/{staff.client.get(CHANGES, params={'status': 'open'}).json()['items'][0]['id']}"
    ).json()
    r = staff.client.post(f"{CHANGES}/{req['id']}/question", json={"version": req["version"], "text": "Nachweis?"})
    assert r.status_code == 200
    db.expire_all()
    q_token = _token(change_mails(db, "portal_aenderung_rueckfrage")[-1])
    r = client.post(f"{PUBLIC}/application/answer", json={"token": q_token, "text": "Kommt\x07"})
    assert r.status_code == 400 and r.json()["field_errors"] == {"text": "Enthält unzulässige Steuerzeichen"}
    assert (
        client.post(f"{PUBLIC}/application/answer", json={"token": q_token, "text": "Kommt per Post."}).status_code
        == 200
    )


def test_oversized_and_malformed_input_is_rejected(client, portal) -> None:  # noqa: ANN001
    body = _body(client, portal["Normaltarif"]["id"])
    # Formulardaten über der Grenze (20.000 Zeichen) und kaputtes JSON
    r = client.post(f"{PUBLIC}/application", data={"data": "x" * 20_001})
    assert r.status_code in (400, 422)
    r = client.post(f"{PUBLIC}/application", data={"data": "{kein json"})
    assert r.status_code == 400
    # Unbekannte Felder werden nicht still übernommen
    r = client.post(f"{PUBLIC}/application", data={"data": json.dumps({**body, "is_member": True})})
    assert r.status_code == 400
    # Nachweis über 10 MB
    big = ("nachweis.pdf", b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 10), "application/pdf")
    r = _submit(client, _body(client, portal["Ermäßigt"]["id"]), proof=big)
    assert r.status_code == 400 and "proof" in r.json()["field_errors"]
    # Ausführbare Datei mit PDF-Endung
    exe = ("nachweis.pdf", b"MZ\x90\x00" + b"\x00" * 200, "application/pdf")
    r = _submit(client, _body(client, portal["Ermäßigt"]["id"]), proof=exe)
    assert r.status_code == 400 and "proof" in r.json()["field_errors"]


def test_connection_check_shows_seen_address(db, client_factory, admin) -> None:  # noqa: ANN001
    r = admin.client.get("/api/internal/v1/admin/portal/connection")
    assert r.status_code == 200, r.text
    # Der Testclient kommt von "testclient" (keine gültige Adresse); hinter dem Proxy die echte Client-Adresse
    assert r.json()["scope"] in ("unknown", "internal", "public")
    assert _scope("172.18.0.1") == "internal" and _scope("127.0.0.1") == "internal"
    assert _scope("192.0.2.10") == "internal"  # Dokumentationsnetz, nicht öffentlich routbar
    assert _scope("8.8.8.8") == "public" and _scope("2a00:1450:4001::1") == "public"
    assert _scope(None) == "unknown"
    # Fachliche Rollen sehen die Seite nicht
    make_user(db, "fach.portal")
    assert (
        login(client_factory(), "fach.portal").client.get("/api/internal/v1/admin/portal/connection").status_code == 403
    )
