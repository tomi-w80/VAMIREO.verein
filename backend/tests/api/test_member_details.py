"""Funktionen im Verein, Ortsteil und Bankverbindungen der Mitglieder (Phase 0.3.7, V-M-04, Pflichtenheft §6).

Ausschließlich erfundene Personen. Die IBAN sind die üblichen Beispielwerte aus Dokumentationen (V-X-04).
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.time import berlin_today
from app.models import AuditEntry, MemberBankAccount
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1"
MEMBERS = f"{API}/members"
FUNCTIONS = f"{API}/member-functions"
IBAN = "DE89 3704 0044 0532 0130 00"
IBAN_2 = "DE02120300000000202051"


@pytest.fixture
def mv(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.test", roles=["member_management"])
    return login(client_factory(), "mv.test")


def _member(s, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "person", "last_name": "Beispiel", "first_name": "Berta", "entry_date": "2020-04-01"} | extra
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _function(s, name: str) -> dict:  # noqa: ANN001
    r = s.client.post(FUNCTIONS, json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


# --------------------------------------------------------------------------------------------- Ortsteil


def test_district_is_stored_searchable_and_in_list_export(mv):  # noqa: ANN001
    m = _member(mv, street="Am Testweg 3", postal_code="01234", city="Teststadt", district="OT Beispielhausen")
    assert m["district"] == "OT Beispielhausen"
    found = mv.client.get(MEMBERS, params={"q": "Beispielhausen"}).json()
    assert found["total"] == 1 and found["items"][0]["district"] == "OT Beispielhausen"
    csv = mv.client.get(f"{MEMBERS}/export.csv", params={"columns": ["last_name", "city", "district"]})
    assert csv.status_code == 200 and "Ortsteil" in csv.content.decode("utf-8-sig")


def test_district_in_invoice_address() -> None:
    from app.services.document_pdf import address_lines

    lines = address_lines(
        {
            "kind": "person",
            "first_name": "Berta",
            "last_name": "Beispiel",
            "street": "Am Testweg 3",
            "postal_code": "01234",
            "city": "Teststadt",
            "district": "OT Beispielhausen",
        }  # fmt: skip
    )
    assert lines[-1] == "01234 Teststadt OT Beispielhausen"


# ------------------------------------------------------------------------------------------- Funktionen


def test_functions_catalog_rights_and_uniqueness(db, client_factory, mv):  # noqa: ANN001
    vorstand = _function(mv, "Vorstand")
    r = mv.client.post(FUNCTIONS, json={"name": "vorstand"})
    assert r.status_code == 400 and r.json()["field_errors"]["name"] == "Bereits vergeben"
    make_role(db, "lesen", ["members.read", "members.write"])
    make_user(db, "nur.lesen", roles=["lesen"])
    s = login(client_factory(), "nur.lesen")
    assert [f["name"] for f in s.client.get(FUNCTIONS).json()] == ["Vorstand"]
    assert s.client.post(FUNCTIONS, json={"name": "Kassenwart"}).status_code == 403
    put = {"name": "Vorstand", "active": False, "sort_order": 1, "version": vorstand["version"]}
    assert s.client.put(f"{FUNCTIONS}/{vorstand['id']}", json=put).status_code == 403


def test_contact_functions_with_period_history_and_filter(mv):  # noqa: ANN001
    today = berlin_today()
    ehren = _function(mv, "Ehrenmitglied")
    vorstand = _function(mv, "Vorstand")
    m = _member(mv)
    other = _member(mv, last_name="Muster", first_name="Max")
    url = f"{MEMBERS}/{m['id']}/functions"
    assert mv.client.post(url, json={"function_id": ehren["id"], "valid_from": "2010-05-01"}).status_code == 201
    past = mv.client.post(url, json={"function_id": vorstand["id"], "valid_from": "2018-01-01",
                                     "valid_to": "2021-12-31"})  # fmt: skip
    assert past.status_code == 201
    bad = mv.client.post(url, json={"function_id": vorstand["id"], "valid_from": "2022-01-01",
                                    "valid_to": "2021-01-01"})  # fmt: skip
    assert bad.status_code == 400 and "valid_to" in bad.json()["field_errors"]
    items = mv.client.get(url).json()
    assert {(i["name"], i["current"]) for i in items} == {("Ehrenmitglied", True), ("Vorstand", False)}
    # Filter: nur Funktionen, die heute gelten
    by_ehren = mv.client.get(MEMBERS, params={"function_id": ehren["id"]}).json()
    assert [i["id"] for i in by_ehren["items"]] == [m["id"]]
    assert mv.client.get(MEMBERS, params={"function_id": vorstand["id"]}).json()["total"] == 0
    # Vorstand erneut ab morgen: gilt heute noch nicht
    future = {"function_id": vorstand["id"], "valid_from": (today + timedelta(days=1)).isoformat()}
    assert mv.client.post(f"{MEMBERS}/{other['id']}/functions", json=future).status_code == 201
    assert mv.client.get(MEMBERS, params={"function_id": vorstand["id"]}).json()["total"] == 0
    # Historie des Kontakts nennt die Funktionen
    history = mv.client.get(f"{MEMBERS}/{m['id']}/history").json()
    assert any(h["field"] == "function" and h["new_value"].startswith("Ehrenmitglied") for h in history)
    # Zugeordnete Funktion lässt sich nicht löschen, nur deaktivieren
    r = mv.client.delete(f"{FUNCTIONS}/{ehren['id']}", params={"version": ehren["version"]})
    assert r.status_code == 400
    upd = {"name": "Ehrenmitglied", "active": False, "sort_order": 0, "version": ehren["version"]}
    assert mv.client.put(f"{FUNCTIONS}/{ehren['id']}", json=upd).status_code == 200
    # Deaktivierte Funktion kann nicht neu zugeordnet werden
    r = mv.client.post(f"{MEMBERS}/{other['id']}/functions", json={"function_id": ehren["id"]})
    assert r.status_code == 400 and r.json()["field_errors"]["function_id"] == "Die Funktion ist deaktiviert"
    # Ändern und Entfernen
    cf = next(i for i in items if i["name"] == "Vorstand")
    upd_cf = {"function_id": vorstand["id"], "valid_from": "2018-01-01", "valid_to": "2022-12-31",
              "version": cf["version"]}  # fmt: skip
    r = mv.client.put(f"{url}/{cf['id']}", json=upd_cf)
    assert r.status_code == 200 and r.json()["valid_to"] == "2022-12-31"
    assert mv.client.delete(f"{url}/{cf['id']}", params={"version": r.json()["version"]}).status_code == 204
    assert [i["name"] for i in mv.client.get(url).json()] == ["Ehrenmitglied"]


# ------------------------------------------------------------------------------------- Bankverbindungen


def test_bank_account_encrypted_masked_and_reveal_audited(db, mv):  # noqa: ANN001
    m = _member(mv)
    url = f"{MEMBERS}/{m['id']}/bank-accounts"
    r = mv.client.post(url, json={"iban": IBAN, "bic": "cobadeffxxx", "account_holder": "Berta Beispiel"})
    assert r.status_code == 201, r.text
    acc = r.json()
    assert acc["iban_masked"] == "DE89 … 3000" and acc["bic"] == "COBADEFFXXX" and acc["current"] is True
    assert "iban" not in acc
    row = db.execute(select(MemberBankAccount)).scalar_one()
    assert b"DE89370400440532013000" not in row.iban_encrypted and b"3704" not in row.iban_encrypted
    shown = mv.client.post(f"{url}/{acc['id']}/reveal")
    assert shown.status_code == 200 and shown.json()["iban"] == "DE89 3704 0044 0532 0130 00"
    actions = [a.action for a in db.execute(select(AuditEntry).order_by(AuditEntry.id)).scalars()]
    assert "members.bank_account.created" in actions and "members.bank_account.revealed" in actions
    # Im Audit-Protokoll steht die IBAN nie vollständig
    details = " ".join(str(a.details) for a in db.execute(select(AuditEntry)).scalars())
    assert "0532013000" not in details and "3704" not in details


def test_bank_account_validation_change_and_delete(mv):  # noqa: ANN001
    m = _member(mv)
    url = f"{MEMBERS}/{m['id']}/bank-accounts"
    wrong_check = mv.client.post(url, json={"iban": "DE88370400440532013000"})
    assert wrong_check.status_code == 400 and "Prüfziffer" in wrong_check.json()["field_errors"]["iban"]
    wrong_len = mv.client.post(url, json={"iban": "DE8937040044053201300"})
    assert wrong_len.status_code == 400 and "22 Zeichen" in wrong_len.json()["field_errors"]["iban"]
    assert mv.client.post(url, json={}).json()["field_errors"]["iban"] == "Pflichtfeld"
    acc = mv.client.post(url, json={"iban": IBAN}).json()
    # Ändern ohne IBAN behält die gespeicherte; Ende setzen
    end = (berlin_today() - timedelta(days=1)).isoformat()
    upd = mv.client.put(f"{url}/{acc['id']}", json={"bank_name": "Beispielbank", "valid_to": end,
                                                     "version": acc["version"]})  # fmt: skip
    assert upd.status_code == 200 and upd.json()["iban_masked"] == "DE89 … 3000" and upd.json()["current"] is False
    new = mv.client.post(url, json={"iban": IBAN_2})
    assert new.status_code == 201
    listed = mv.client.get(url).json()
    assert [a["iban_masked"] for a in listed] == ["DE02 … 2051", "DE89 … 3000"]
    assert mv.client.delete(f"{url}/{acc['id']}", params={"version": upd.json()["version"]}).status_code == 204
    assert len(mv.client.get(url).json()) == 1


def test_bank_rights_are_separate(db, client_factory, mv):  # noqa: ANN001
    m = _member(mv)
    acc = mv.client.post(f"{MEMBERS}/{m['id']}/bank-accounts", json={"iban": IBAN}).json()
    make_role(db, "pflege_ohne_bank", ["members.read", "members.write"])
    make_user(db, "ohne.bank", roles=["pflege_ohne_bank"])
    s = login(client_factory(), "ohne.bank")
    url = f"{MEMBERS}/{m['id']}/bank-accounts"
    assert s.client.get(url).json()[0]["iban_masked"] == "DE89 … 3000"
    assert s.client.post(f"{url}/{acc['id']}/reveal").status_code == 403
    assert s.client.post(url, json={"iban": IBAN_2}).status_code == 403
    assert s.client.delete(f"{url}/{acc['id']}", params={"version": acc["version"]}).status_code == 403
    meta = s.client.get(f"{MEMBERS}/meta").json()
    assert meta["can_read_bank"] is False and meta["can_write_bank"] is False
    assert mv.client.get(f"{MEMBERS}/meta").json()["can_read_bank"] is True


def test_admin_sees_no_bank_or_functions(admin, mv):  # noqa: ANN001
    m = _member(mv)
    assert admin.client.get(FUNCTIONS).status_code == 403
    assert admin.client.get(f"{MEMBERS}/{m['id']}/bank-accounts").status_code == 403
    assert admin.client.get(f"{MEMBERS}/{m['id']}/functions").status_code == 403
