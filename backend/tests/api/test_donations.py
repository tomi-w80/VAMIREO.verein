"""Spenden und Zuwendungsbestätigungen (Phase 0.7.3, V-S-01, Entscheidungen E-1 bis E-8).

Ausschließlich erfundene Personen, Beträge und Steuerangaben (V-X-04). Rechnungen sind am 01.02.2027 festgeschrieben;
gezahlt wird bar am 10.02.2027. Sammelbestätigungen für 2027 gibt es erst ab 2028 (FF-2).
"""

import io
from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.domain import donations as dom
from app.models import AuditEntry, EmailMessage, PaymentAllocation
from app.services import finance
from app.services.audit import Actor
from tests.api.test_billing import API, _drafts, _type
from tests.api.test_finance import FIN, _cash, _entry, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import _finalize, _org, _term_id, fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import login, make_role, make_user

DON = "/api/internal/v1/donations"
MEMBERS = "/api/internal/v1/members"
EXEMPTION = {
    "tax_office": "Finanzamt Beispielstadt",
    "tax_number": "12/345/67890",
    "exemption_kind": "notice",
    "exemption_notice_date": date(2026, 6, 1),
    "exemption_period": "2023 bis 2025",
    "tax_privileged_purposes": "der Jugendhilfe",
}


@pytest.fixture
def day(monkeypatch, fixed_today):  # noqa: ANN001, ANN201, F811
    def setter(d: date) -> None:
        for target in (
            "app.services.donations.berlin_today",
            "app.api.internal.donations.berlin_today",
            "app.services.finance.berlin_today",
            "app.api.internal.finance.berlin_today",
        ):
            monkeypatch.setattr(target, lambda d=d: d)

    setter(date(2027, 3, 15))
    return setter


def _person(s, last_name: str, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {
        "kind": "person",
        "is_member": True,
        "last_name": last_name,
        "first_name": "Erika",
        "street": "Lindenweg 2",
        "postal_code": "01234",
        "city": "Beispielstadt",
        **extra,
    }
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _paid_invoice(staff, treasurer, kasse, contact, kind: str, name: str, amount: str = "40.00"):  # noqa: ANN001, ANN202, F811
    """Festgeschriebene Rechnung über einen Pooleintrag, bar bezahlt am 10.02.2027."""
    t = _type(staff, name, amount, kind=kind)
    r = staff.client.post(
        f"/api/internal/v1/contributions/members/{contact['id']}",
        json={"contribution_type_id": t["id"], "valid_from": "2026-01-01", "next_invoice_date": "2027-01-01",
              "payment_term_id": _term_id(staff)},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    inv = next(i for i in _drafts(staff)["items"] if i["contact_id"] == contact["id"] and i["status"] == "draft")
    r = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200, r.text
    r = _finalize(staff, r.json())
    assert r.status_code == 200, r.text
    inv = r.json()
    tx = _entry(treasurer, kasse, amount, f"Zahlung {inv['number']}", "2027-02-10").json()
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": tx["id"], "invoice_id": inv["id"], "amount": amount}
    )
    assert r.status_code == 201, r.text
    return inv, tx


def _zuw(s, year: int = 2027, **params):  # noqa: ANN001, ANN003, ANN202
    r = s.client.get(f"{DON}/zuwendungen", params={"year": year, **params})
    assert r.status_code == 200, r.text
    return r.json()


def _release(s, receipt):  # noqa: ANN001, ANN202
    return s.client.post(f"{DON}/receipts/{receipt['id']}/release", json={"version": receipt["version"]})


def _pdf_text(content: bytes) -> str:
    return " ".join(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(content)).pages).split())


# ------------------------------------------------------------------------------------------------ Regeln


def test_amount_in_words() -> None:
    cases = {
        "1": "ein Euro",
        "17": "siebzehn Euro",
        "21": "einundzwanzig Euro",
        "70": "siebzig Euro",
        "101": "einhunderteins Euro",
        "300": "dreihundert Euro",
        "125.50": "einhundertfünfundzwanzig Euro und fünfzig Cent",
        "1000": "eintausend Euro",
        "1001.01": "eintausendeins Euro und ein Cent",
        "0.05": "fünf Cent",
        "2000000": "zwei Millionen Euro",
        "1234567": "eine Million zweihundertvierunddreißigtausendfünfhundertsiebenundsechzig Euro",
    }
    for value, words in cases.items():
        assert dom.amount_in_words(Decimal(value)) == words, value
    with pytest.raises(ValueError):
        dom.amount_in_words(Decimal("0"))


def test_exemption_check_fields_and_age() -> None:
    check = dom.check_exemption({}, date(2027, 1, 1))
    assert len(check.problems) == 5 and check.valid_until is None
    ok = {**EXEMPTION}
    assert dom.check_exemption(ok, date(2031, 6, 1)).problems == []  # genau 5 Jahre: noch verwendbar
    late = dom.check_exemption(ok, date(2031, 6, 2))
    assert late.valid_until == date(2031, 6, 1) and "älter als 5 Jahre" in late.problems[0]
    assert "Veranlagungszeitraum" in dom.check_exemption({**ok, "exemption_period": None}, date(2027, 1, 1)).problems[0]
    a60 = {
        **ok,
        "exemption_kind": "assessment_60a",
        "exemption_period": None,
        "exemption_notice_date": date(2024, 2, 29),
    }
    assert dom.check_exemption(a60, date(2027, 2, 28)).problems == []
    assert "älter als 3 Jahre" in dom.check_exemption(a60, date(2027, 3, 1)).problems[0]
    assert (
        "Zukunft"
        in dom.check_exemption({**ok, "exemption_notice_date": date(2028, 1, 1)}, date(2027, 1, 1)).problems[0]
    )


def test_muster_texts() -> None:
    issuer = {**EXEMPTION, "exemption_notice_date": "2026-06-01"}
    t = dom.exemption_text(issuer)
    assert t.startswith("Wir sind wegen Förderung der Jugendhilfe nach dem Freistellungsbescheid")
    assert (
        "des Finanzamtes Beispielstadt, StNr. 12/345/67890, vom 01.06.2026 für den letzten Veranlagungszeitraum " in t
    )
    t60 = dom.exemption_text({**issuer, "exemption_kind": "assessment_60a"})
    assert "nach § 60a AO gesondert festgestellt. Wir fördern nach unserer Satzung der Jugendhilfe." in t60
    assert dom.usage_text(issuer, True).endswith("die Zuwendungen nur zur Förderung der Jugendhilfe verwendet werden.")


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights(db, admin, staff, treasurer, client_factory, day):  # noqa: ANN001, F811
    for s in (admin, staff):
        assert s.client.get(f"{DON}/meta").status_code == 403
        assert s.client.get(f"{DON}/zuwendungen", params={"year": 2027}).status_code == 403
    m = treasurer.client.get(f"{DON}/meta").json()
    assert m["can_manage"] and m["can_confirm"] and m["default_year"] == 2026
    assert m["exemption"]["problems"]  # noch keine Angaben zur Steuerbegünstigung
    make_role(db, "nur_spenden", ["donations.manage"])
    make_user(db, "spenden.erfassen", roles=["nur_spenden"])
    db.commit()
    s = login(client_factory(), "spenden.erfassen")
    m = s.client.get(f"{DON}/meta").json()
    assert m["can_manage"] and not m["can_confirm"]
    some = "00000000-0000-7000-8000-000000000000"
    assert s.client.post(f"{DON}/receipts/{some}/release", json={"version": 1}).status_code == 403
    assert s.client.put(f"{DON}/settings", json={"version": 0}).status_code == 403
    assert s.client.get(f"{DON}/print-list").status_code == 403


# ------------------------------------------------------------------------------------------------ Ablauf


def test_single_receipt_flow(db, staff, treasurer, day):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.")
    kasse = _cash(treasurer)
    spender = _person(staff, "Spendenreich", email="erika.spendenreich@example.org")
    member = _person(staff, "Beitragszahl")
    _paid_invoice(staff, treasurer, kasse, member, "contribution", "Normaltarif Spende-Test")
    don_inv, _ = _paid_invoice(staff, treasurer, kasse, spender, "donation", "Spende Jugendarbeit", "25.00")
    bar = _entry(treasurer, kasse, "60.00", "Spende bar Sommerfest", "2027-03-01").json()

    # Spende von Hand aus der Kasseneinnahme, höchstens der freie Rest
    body = {"transaction_id": bar["id"], "contact_id": spender["id"], "amount": "60.01", "purpose": "Jugendfreizeit"}
    assert treasurer.client.post(f"{DON}/donations", json=body).status_code == 400
    r = treasurer.client.post(f"{DON}/donations", json={**body, "amount": "50.00"})
    assert r.status_code == 201, r.text
    assert r.json()["donation_date"] == "2027-03-01"
    rest = [x for x in treasurer.client.get(f"{DON}/incoming").json() if x["id"] == bar["id"]]
    assert [Decimal(x["unallocated"]) for x in rest] == [Decimal("10.00")]  # die Spende verbraucht den Umsatz

    # Beiträge zählen nicht, solange Mitgliedsbeiträge nicht abziehbar sind (E-1)
    zs = _zuw(treasurer)
    assert sorted((z["kind"], z["amount"], z["contact_id"]) for z in zs) == [
        ("donation", "25.00", spender["id"]),
        ("donation", "50.00", spender["id"]),
    ]
    manual = next(z for z in zs if z["source"] == "donation")
    assert manual["purpose"] == "Jugendfreizeit" and manual["label"] == "Spende: Jugendfreizeit"
    from_invoice = next(z for z in zs if z["source"] == "allocation")
    assert from_invoice["invoice_number"] == don_inv["number"] and from_invoice["donation_date"] == "2027-02-10"

    # Einzelbestätigung: Entwurf, Freigabe gesperrt ohne Bescheid (E-6)
    r = treasurer.client.post(f"{DON}/receipts/single", json={"source": "donation", "id": manual["id"]})
    assert r.status_code == 201, r.text
    draft = r.json()
    assert draft["status"] == "draft" and draft["number"] is None and draft["kind"] == "single"
    assert (
        treasurer.client.post(f"{DON}/receipts/single", json={"source": "donation", "id": manual["id"]}).status_code
        == 400
    )
    detail = treasurer.client.get(f"{DON}/receipts/{draft['id']}").json()
    assert any("Steuernummer" in p for p in detail["release_problems"])
    preview = treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf")
    assert preview.status_code == 200 and "ENTWURF" in _pdf_text(preview.content)
    r = _release(treasurer, draft)
    assert r.status_code == 400 and r.json()["code"] == "release_blocked"

    _org(db, name="Beispielverein e. V.", **EXEMPTION)
    r = _release(treasurer, draft)
    assert r.status_code == 200, r.text
    rel = r.json()
    assert rel["status"] == "released" and rel["number"] == "ZB-2027-00001" and rel["receipt_date"] == "2027-03-15"
    pdf = treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf").content
    txt = _pdf_text(pdf)
    for part in ("Bestätigung über Geldzuwendungen/Mitgliedsbeitrag", "fünfzig Euro", "01.03.2027",
                 "Finanzamtes Beispielstadt", "dessen Abzug nach § 10b Abs. 1", "Unterschrift des Zuwendungsempfängers",
                 "Spendenreich", "Lindenweg 2"):  # fmt: skip
        assert part in txt, part
    assert "ENTWURF" not in txt
    assert treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf").content == pdf  # archiviert
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE donation_receipts SET total = 1 WHERE id = :i"), {"i": draft["id"]})
    db.rollback()
    # bestätigte Spende lässt sich nicht stornieren
    r = treasurer.client.post(
        f"{DON}/donations/{manual['id']}/cancel", json={"version": manual["donation_version"], "reason": "Irrtum"}
    )
    assert r.status_code == 400

    # mit Unterschrift nur über die Druckliste, auch mit E-Mail-Adresse (E-5)
    r = treasurer.client.post(f"{DON}/receipts/{draft['id']}/send", json={"channel": "email"})
    assert r.status_code == 200, r.text
    assert r.json()["deliveries"][0]["channel"] == "print"
    entries = treasurer.client.get(f"{DON}/print-list").json()
    assert [e["number"] for e in entries] == ["ZB-2027-00001"]
    assert treasurer.client.get(f"{DON}/print-list/pdf").content.startswith(b"%PDF")

    # Storno (Korrektur durch Storno): Druckliste geleert, Zuwendung wieder offen
    r = treasurer.client.post(
        f"{DON}/receipts/{draft['id']}/cancel", json={"version": rel["version"], "reason": "Betrag falsch"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled" and treasurer.client.get(f"{DON}/print-list").json() == []
    assert treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf").content == pdf
    assert {z["id"] for z in _zuw(treasurer, state="open")} == {manual["id"], from_invoice["id"]}
    r = treasurer.client.post(
        f"{DON}/donations/{manual['id']}/cancel", json={"version": manual["donation_version"], "reason": "Irrtum"}
    )
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    actions = {a for (a,) in db.execute(select(AuditEntry.action).where(AuditEntry.action.like("donations.%")))}
    expected = {
        "created",
        "receipt_drafted",
        "receipt_released",
        "delivery_requested",
        "receipt_cancelled",
        "cancelled",
    }
    assert {f"donations.{a}" for a in expected} <= actions


def test_collective_receipt_and_locks(db, staff, treasurer, day):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", **EXEMPTION)
    day(date(2027, 6, 1))
    kasse = _cash(treasurer)
    spender = _person(staff, "Sammelmann")
    other = _person(staff, "Ohneanschrift", street=None)
    inv, tx = _paid_invoice(staff, treasurer, kasse, spender, "donation", "Spende Sammel")
    bar = _entry(treasurer, kasse, "15.00", "Spende bar", "2027-05-02").json()
    assert (
        treasurer.client.post(
            f"{DON}/donations", json={"transaction_id": bar["id"], "contact_id": spender["id"], "amount": "15.00"}
        ).status_code
        == 201
    )
    bar2 = _entry(treasurer, kasse, "5.00", "Spende bar", "2027-05-03").json()
    assert (
        treasurer.client.post(
            f"{DON}/donations", json={"transaction_id": bar2["id"], "contact_id": other["id"], "amount": "5.00"}
        ).status_code
        == 201
    )

    # Sammelbestätigung erst nach Ablauf des Jahres
    r = treasurer.client.post(f"{DON}/receipts/collective", json={"year": 2027, "contact_ids": [spender["id"]]})
    assert r.status_code == 400
    day(date(2028, 1, 10))
    props = treasurer.client.get(f"{DON}/proposals", params={"year": 2027}).json()
    by = {p["contact_id"]: p for p in props}
    assert (by[spender["id"]]["count"], by[spender["id"]]["total"]) == (2, "55.00")
    assert by[other["id"]]["problems"] and "Anschrift" in by[other["id"]]["problems"][0]
    assert (
        treasurer.client.post(
            f"{DON}/receipts/collective", json={"year": 2027, "contact_ids": [other["id"]]}
        ).status_code
        == 400
    )
    r = treasurer.client.post(f"{DON}/receipts/collective", json={"year": 2027, "contact_ids": [spender["id"]]})
    assert r.status_code == 201, r.text
    draft = r.json()[0]
    assert draft["kind"] == "collective" and draft["item_count"] == 2 and draft["total"] == "55.00"
    assert spender["id"] not in {
        p["contact_id"] for p in treasurer.client.get(f"{DON}/proposals", params={"year": 2027}).json()
    }
    rel = _release(treasurer, draft).json()
    assert rel["number"] == "ZB-2028-00001"
    txt = _pdf_text(treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf").content)
    for part in ("Sammelbestätigung über Geldzuwendungen/Mitgliedsbeiträge", "fünfundfünfzig Euro",
                 "01.01.2027 – 31.12.2027", "keine weiteren Bestätigungen", "Anlage zur Sammelbestätigung",
                 "10.02.2027", "02.05.2027", "Gesamtsumme"):  # fmt: skip
        assert part in txt, part

    # bestätigte Zahlung: Zuordnung lösen und Umsatz stornieren gesperrt
    alloc = db.execute(select(PaymentAllocation).where(PaymentAllocation.invoice_id == inv["id"])).scalar_one()
    r = treasurer.client.post(f"{FIN}/allocations/{alloc.id}/release", json={"reason": "Test"})
    assert r.status_code == 400 and r.json()["code"] == "donation_confirmed"
    r = treasurer.client.post(f"{FIN}/transactions/{bar['id']}/reverse", json={"reason": "Test"})
    assert r.status_code == 400
    # Rücklastschrift löst die Zuordnung trotzdem; die Bestätigung zeigt einen Hinweis
    finance.release_allocation(db, alloc.id, "Rücklastschrift MD06", Actor(None), return_debit=True)
    db.commit()
    detail = treasurer.client.get(f"{DON}/receipts/{draft['id']}").json()
    assert detail["has_issues"] and "Zahlungszuordnung gelöst" in detail["issues"][0]


def test_members_deductible_machine_mode_and_email(db, staff, treasurer, day, tmp_path):  # noqa: ANN001, F811
    _org(db, name="Beispielverein e. V.", **EXEMPTION)
    kasse = _cash(treasurer)
    member = _person(staff, "Abzugsfähig", email="erika.abzug@example.org")
    _paid_invoice(staff, treasurer, kasse, member, "contribution", "Normaltarif Abzug")
    assert _zuw(treasurer) == []
    cfg = treasurer.client.get(f"{DON}/settings").json()
    r = treasurer.client.put(f"{DON}/settings", json={**cfg, "members_deductible": True, "signature_mode": "machine"})
    assert r.status_code == 422  # maschinell nur nach Anzeige beim Finanzamt
    r = treasurer.client.put(
        f"{DON}/settings",
        json={**cfg, "members_deductible": True, "signature_mode": "machine", "machine_notified": True,
              "signatory_name": "Karla Kasse", "signatory_function": "Schatzmeisterin"},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    zs = _zuw(treasurer)
    assert [(z["kind"], z["kind_label"]) for z in zs] == [("membership_fee", "Mitgliedsbeitrag")]
    draft = treasurer.client.post(f"{DON}/receipts/single", json={"source": "allocation", "id": zs[0]["id"]}).json()

    # Einstellung zurückgenommen: der Entwurf ist veraltet
    cfg = treasurer.client.get(f"{DON}/settings").json()
    treasurer.client.put(f"{DON}/settings", json={**cfg, "members_deductible": False})
    r = _release(treasurer, draft)
    assert r.status_code == 400 and "nicht mehr aktuell" in r.json()["message"]
    cfg = treasurer.client.get(f"{DON}/settings").json()
    treasurer.client.put(f"{DON}/settings", json={**cfg, "members_deductible": True})
    rel = _release(treasurer, draft).json()
    txt = _pdf_text(treasurer.client.get(f"{DON}/receipts/{draft['id']}/pdf").content)
    assert "maschinell erstellt" in txt and "Karla Kasse" in txt and "dessen Abzug" not in txt

    # maschinell erstellt: per E-Mail mit PDF
    from email import message_from_bytes

    from app.services.outbox import dispatch_due
    from tests.api.test_mail import configure
    from tests.smtp_server import SmtpTestServer

    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        r = treasurer.client.post(f"{DON}/send-unsent")
        assert r.status_code == 200 and r.json() == {"email": 1, "print": 0}
        msg = db.execute(
            select(EmailMessage).where(EmailMessage.template_key == "zuwendungsbestaetigung_versand")
        ).scalar_one()
        assert msg.to_address == "erika.abzug@example.org" and rel["number"] in msg.subject
        assert "IBAN" not in msg.body_text
        assert dispatch_due(db)["sent"] == 1
        [received] = server.messages
    part = next(p for p in message_from_bytes(received.content).walk() if p.get_content_type() == "application/pdf")
    assert part.get_payload(decode=True) == treasurer.client.get(f"{DON}/receipts/{rel['id']}/pdf").content
