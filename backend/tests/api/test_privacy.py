"""Löschliste und Auskunft nach Art. 15 DSGVO (Phase 0.5.5, OE-15, Festlegungen Q-1 bis Q-10).

Ausschließlich erfundene Personen, Beispiel-IBANs aus Bankdokumentationen und die Beispiel-Gläubiger-ID der Bundesbank
(V-X-04). Der Stichtag der Löschliste wird auf den 01.02.2031 gesetzt, damit die Fristen der heute angelegten Daten
abgelaufen sind.
"""

import io
from datetime import date

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AuditEntry, Contact, ContactPerson, DeletionRequest, MemberBankAccount, SepaMandate
from tests.api.test_billing import CONTRIB, MEMBERS, _type
from tests.api.test_direct_debits import CREDITOR_ID, MEMBER_IBAN, OTHER_IBAN
from tests.api.test_invoice_finalize import _org
from tests.conftest import login, make_role, make_user

PRIV = "/api/internal/v1/privacy"
DEL = f"{PRIV}/deletions"
TODAY = date(2031, 2, 1)


@pytest.fixture(autouse=True)
def _clock(monkeypatch):  # noqa: ANN001, ANN202
    monkeypatch.setattr("app.services.privacy.berlin_today", lambda: TODAY)
    monkeypatch.setattr("app.api.internal.privacy.berlin_today", lambda: TODAY)


@pytest.fixture
def staff(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.dsgvo", roles=["member_management", "contribution_management"], first_name="Mia")
    return login(client_factory(), "mv.dsgvo")


@pytest.fixture
def privacy_users(db, client_factory):  # noqa: ANN001, ANN201
    make_role(db, "loeschung", ["privacy.deletions"], name="Löschungen")
    make_user(db, "ds.eins", roles=["loeschung"], first_name="Dora")
    make_user(db, "ds.zwei", roles=["loeschung"], first_name="Dieter")
    return login(client_factory(), "ds.eins"), login(client_factory(), "ds.zwei")


def _contact(s, number: str, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "person", "is_member": True, "last_name": "Probe", "first_name": "Erika", "number": number, **extra}
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _bank(s, contact, iban: str = MEMBER_IBAN, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"iban": iban, "account_holder": "Erika Probe", "bic": "COBADEFFXXX", **extra}
    r = s.client.post(f"{MEMBERS}/{contact['id']}/bank-accounts", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _find(items, kind: str, contact_id: str):  # noqa: ANN001, ANN202
    return [i for i in items if i["kind"] == kind and i["contact_id"] == contact_id]


def test_rights(db, client_factory, admin, staff):  # noqa: ANN001
    """Nur mit privacy.deletions bzw. privacy.disclosure; Administration und Fachrollen haben sie nicht."""
    c = _contact(staff, "9.001")
    for s in (admin, staff):
        assert s.client.get(DEL).status_code == 403
        assert s.client.post(DEL, json={"kind": "contact", "contact_id": c["id"]}).status_code == 403
        assert s.client.get(f"{PRIV}/disclosure/{c['id']}").status_code == 403
    from app.authz.permissions import DEFAULT_ROLES

    assert not any(p.startswith("privacy.") for r in DEFAULT_ROLES for p in r.permissions)


def test_due_four_eyes_and_anonymization(db, staff, privacy_users):  # noqa: ANN001
    one, two = privacy_users
    exited = _contact(
        staff, "9.010", exit_date="2026-06-30", entry_date="2010-01-01", email="erika.probe@example.org",
        phone1="0000 000000", birth_date="1970-05-05", street="Musterweg 1", postal_code="01234",
        city="Beispielstadt", notes="fiktive Notiz",
    )  # fmt: skip
    _bank(staff, exited)
    later = _contact(staff, "9.011", exit_date="2028-03-31", entry_date="2010-01-01")
    active = _contact(staff, "9.012", entry_date="2010-01-01")
    donor = _contact(staff, "9.013", is_member=False, last_name="Spender")
    db.add(ContactPerson(contact_id=exited["id"], last_name="Ansprech", first_name="Anton", position=0))
    db.commit()

    ov = one.client.get(DEL).json()
    assert ov["today"] == "2031-02-01"
    cand = _find(ov["candidates"], "contact", exited["id"])
    assert cand and cand[0]["due_on"] == "2030-01-01" and cand[0]["basis"] == "Austritt 30.06.2026"
    assert cand[0]["blockers"] == []
    bank = _find(ov["candidates"], "bank_account", exited["id"])
    assert bank and bank[0]["due_on"] == "2027-08-30" and bank[0]["iban_masked"]
    assert _find(ov["candidates"], "contact", donor["id"])[0]["basis"].startswith("Angelegt")
    assert not _find(ov["candidates"], "contact", later["id"])  # Austritt 2028 → fällig ab 01.01.2032
    assert not _find(ov["candidates"], "contact", active["id"])  # ohne Austritt nie fällig

    r = one.client.post(DEL, json={"kind": "contact", "contact_id": exited["id"], "note": "Austritt lange her"})
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "proposed" and req["can_approve"] is False
    assert one.client.post(DEL, json={"kind": "contact", "contact_id": exited["id"]}).status_code == 400
    ov = two.client.get(DEL).json()
    assert not _find(ov["candidates"], "contact", exited["id"])
    prop = next(p for p in ov["proposals"] if p["id"] == req["id"])
    assert prop["can_approve"] is True and prop["blockers"] == []

    r = one.client.post(f"{DEL}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 400 and "zweite Person" in r.json()["message"]
    r = two.client.post(f"{DEL}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "executed" and done["result"]["bank_accounts"] == 1
    assert done["result"]["contact_persons"] == 1 and done["contact_name"] == "Anonymisiert"

    db.expire_all()
    c = db.get(Contact, exited["id"])
    assert c.last_name == "Anonymisiert" and c.first_name is None and c.email is None and c.birth_date is None
    assert c.street is None and c.notes is None and c.phone1 is None
    assert c.number == "9.010" and str(c.exit_date) == "2026-06-30" and str(c.entry_date) == "2010-01-01"
    assert c.archived_at is not None and c.anonymized_at is not None
    acc = db.scalar(select(MemberBankAccount).where(MemberBankAccount.contact_id == c.id))
    assert acc.erased_at is not None and acc.iban_encrypted is None and acc.iban_masked is None
    assert acc.account_holder is None and acc.bic is None
    assert db.scalars(select(ContactPerson).where(ContactPerson.contact_id == c.id)).all() == []

    # Keine Namen im Protokoll, kein Wiederherstellen, nicht mehr in der Liste
    entries = db.scalars(select(AuditEntry).where(AuditEntry.action.like("privacy.%"))).all()
    assert {e.action for e in entries} >= {"privacy.deletion.proposed", "privacy.deletion.executed"}
    assert all("Erika" not in str(e.details) and "Probe" not in str(e.details) for e in entries)
    r = staff.client.post(f"{MEMBERS}/{c.id}/restore", json={"version": c.version, "reason": "Versehen"})
    assert r.status_code == 400 and "Anonymisierte" in r.json()["message"]
    ov = two.client.get(DEL).json()
    assert not _find(ov["candidates"], "contact", exited["id"]) and not _find(
        ov["candidates"], "bank_account", exited["id"]
    )
    assert any(h["id"] == req["id"] and h["status"] == "executed" for h in ov["history"])


def test_blockers_and_defer(db, staff, privacy_users):  # noqa: ANN001
    one, two = privacy_users
    payer = _contact(staff, "9.020", exit_date="2026-03-31", entry_date="2010-01-01", last_name="Zahler")
    child = _contact(staff, "9.021", entry_date="2010-01-01", last_name="Kind")
    t = _type(staff, "Familientarif fiktiv", "20.00")
    r = staff.client.post(
        f"{CONTRIB}/members/{child['id']}",
        json={"contribution_type_id": t["id"], "valid_from": "2025-01-01", "payer_contact_id": payer["id"]},
    )
    assert r.status_code == 201, r.text

    cand = _find(one.client.get(DEL).json()["candidates"], "contact", payer["id"])[0]
    assert cand["blockers"] == ["Zahlt Beiträge für ein anderes Mitglied"]
    r = one.client.post(DEL, json={"kind": "contact", "contact_id": payer["id"]})
    assert r.status_code == 400 and "gesperrt" in r.json()["message"]

    body = {"kind": "contact", "contact_id": payer["id"], "reason": "Klärung mit der Familie", "until": "2030-01-01"}
    assert one.client.post(f"{DEL}/defer", json=body).status_code == 400  # Datum in der Vergangenheit
    body["until"] = "2031-06-30"
    r = one.client.post(f"{DEL}/defer", json=body)
    assert r.status_code == 201, r.text
    ov = two.client.get(DEL).json()
    assert not _find(ov["candidates"], "contact", payer["id"])
    deferred = _find(ov["deferred"], "contact", payer["id"])[0]
    assert deferred["deferred_until"] == "2031-06-30" and deferred["deferred_reason"] == "Klärung mit der Familie"

    # Offenen Vorschlag zurückstellen (auch durch die vorschlagende Person)
    other = _contact(staff, "9.022", is_member=False, last_name="Lieferant")
    req = one.client.post(DEL, json={"kind": "contact", "contact_id": other["id"]}).json()
    r = one.client.post(
        f"{DEL}/{req['id']}/defer", json={"version": req["version"], "reason": "ab", "until": "2031-03-01"}
    )
    assert r.status_code == 400 and "reason" in r.json()["field_errors"]
    r = one.client.post(
        f"{DEL}/{req['id']}/defer", json={"version": req["version"], "reason": "Vertrag läuft", "until": "2031-03-01"}
    )
    assert r.status_code == 200 and r.json()["status"] == "deferred"
    r = two.client.post(f"{DEL}/{req['id']}/approve", json={"version": r.json()["version"]})
    assert r.status_code == 400
    assert db.get(Contact, other["id"]).anonymized_at is None


def test_bank_account_only(db, staff, privacy_users):  # noqa: ANN001
    """Aktives Mitglied mit widerrufenem Mandat: nur Bankdaten und Mandatsangaben werden gelöscht."""
    one, two = privacy_users
    _org(db, creditor_id=CREDITOR_ID)
    c = _contact(staff, "9.030", entry_date="2010-01-01")
    acc = _bank(staff, c)
    r = staff.client.post(
        f"{MEMBERS}/{c['id']}/mandates",
        json={"bank_account_id": acc["id"], "signed_on": "2026-11-01", "evidence": "Papiermandat Ordner 1"},
    )
    assert r.status_code == 201, r.text
    m = r.json()
    r = staff.client.post(
        f"{MEMBERS}/{c['id']}/mandates/{m['id']}/revoke",
        json={"version": m["version"], "revoked_on": "2026-12-01", "reason": "Umstellung auf Überweisung"},
    )
    assert r.status_code == 200, r.text
    other_acc = _bank(staff, c, iban=OTHER_IBAN)  # neue Verbindung ohne Mandat, weiter in Nutzung

    ov = one.client.get(DEL).json()
    assert not _find(ov["candidates"], "contact", c["id"])
    banks = _find(ov["candidates"], "bank_account", c["id"])
    assert [b["bank_account_id"] for b in banks] == [acc["id"]]
    assert banks[0]["due_on"] == "2028-02-01" and banks[0]["basis"] == "Mandat beendet 01.12.2026"

    body = {"kind": "bank_account", "contact_id": c["id"], "bank_account_id": acc["id"]}
    req = one.client.post(DEL, json=body).json()
    r = two.client.post(f"{DEL}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 200, r.text
    assert r.json()["result"] == {"bank_accounts": 1, "mandates": 1}

    db.expire_all()
    erased = db.get(MemberBankAccount, acc["id"])
    assert erased.erased_at is not None and erased.iban_hmac is None and erased.bank_name is None
    mandate = db.get(SepaMandate, m["id"])
    assert mandate.erased_at is not None and mandate.evidence is None and mandate.reference
    assert db.get(MemberBankAccount, other_acc["id"]).erased_at is None
    assert db.get(Contact, c["id"]).anonymized_at is None

    # Gelöschte Bankdaten: weder anzeigen noch ändern noch für ein neues Mandat nutzen
    accounts = staff.client.get(f"{MEMBERS}/{c['id']}/bank-accounts").json()
    shown = next(a for a in accounts if a["id"] == acc["id"])
    assert shown["iban_masked"] is None and shown["erased_at"]
    assert staff.client.post(f"{MEMBERS}/{c['id']}/bank-accounts/{acc['id']}/reveal").status_code == 400
    r = staff.client.put(
        f"{MEMBERS}/{c['id']}/bank-accounts/{acc['id']}", json={"version": shown["version"], "bank_name": "x"}
    )
    assert r.status_code == 400
    r = staff.client.post(
        f"{MEMBERS}/{c['id']}/mandates", json={"bank_account_id": acc["id"], "signed_on": "2026-12-01"}
    )
    assert r.status_code == 400 and "bank_account_id" in r.json()["field_errors"]
    assert db.scalar(select(DeletionRequest.status).where(DeletionRequest.id == req["id"])) == "executed"


def test_disclosure_pdf(db, client_factory, staff):  # noqa: ANN001
    make_role(db, "auskunft", ["privacy.disclosure"], name="Auskunft")
    make_user(db, "ds.auskunft", roles=["auskunft"], first_name="Anna")
    s = login(client_factory(), "ds.auskunft")
    c = _contact(staff, "9.040", entry_date="2015-04-01", email="erika.probe@example.org", city="Beispielstadt")
    _bank(staff, c)
    # 0.7.5: Gruppe, Haushalt, Vertretung und Ehrung erscheinen in der Auskunft
    from app.models import ContactHonor, HonorType

    grp = staff.client.post("/api/internal/v1/member-groups", json={"name": "Chor", "kind": "Gruppe"})
    if grp.status_code == 403:  # Stammdaten der Gruppen brauchen members.functions
        make_role(db, "gruppen_pflege", ["members.functions"])
        make_user(db, "gr.pflege", roles=["gruppen_pflege"])
        grp = login(client_factory(), "gr.pflege").client.post(
            "/api/internal/v1/member-groups", json={"name": "Chor", "kind": "Gruppe"}
        )
    assert grp.status_code == 201, grp.text
    assert staff.client.post(f"/api/internal/v1/members/{c['id']}/groups",
                             json={"group_id": grp.json()["id"]}).status_code == 201  # fmt: skip
    assert staff.client.post("/api/internal/v1/households", json={"name": "Familie Probe", "member": {
        "contact_id": c["id"], "role": "parent"}}).status_code == 201  # fmt: skip
    assert staff.client.post(f"/api/internal/v1/members/{c['id']}/guardians",
                             json={"name": "Hans Probe", "relation": "Vater"}).status_code == 201  # fmt: skip
    ht = HonorType(name="Ehrennadel Silber")
    db.add(ht)
    db.flush()
    db.add(ContactHonor(contact_id=c["id"], honor_type_id=ht.id, awarded_on=date(2025, 5, 1)))
    db.commit()
    r = s.client.get(f"{PRIV}/disclosure/{c['id']}")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and "Auskunft_9.040.pdf" in r.headers["content-disposition"]
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Auskunft nach Art. 15 DSGVO" in text and "Probe, Erika (Nr. 9.040)" in text
    assert "erika.probe@example.org" in text and "Beispielstadt" in text and "Bankverbindungen" in text
    assert MEMBER_IBAN not in text.replace(" ", "")  # IBAN nur maskiert
    assert "Ihre Rechte" in text
    for part in ("Gruppen und Abteilungen", "Chor", "Haushalt: Familie Probe", "Elternteil", "Gesetzliche Vertretung",
                 "Hans Probe", "Ehrungen", "Ehrennadel Silber", "01.05.2025"):  # fmt: skip
        assert part in text, part
    entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "privacy.disclosure.created"))
    assert entry is not None and entry.object_id == c["id"]
