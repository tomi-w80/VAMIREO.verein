"""Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (0.7.5, V-M-04, I-1 bis I-8).

Ausschließlich erfundene Personen (V-X-04).
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.time import berlin_today
from app.models import AuditEntry, MemberStatusHistory
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1"
MEMBERS = f"{API}/members"
GROUPS = f"{API}/member-groups"


@pytest.fixture
def mv(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.rel", roles=["member_management"])
    return login(client_factory(), "mv.rel")


def _member(s, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "person", "last_name": "Beispiel", "first_name": "Berta", "entry_date": "2010-04-01"} | extra
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _group(s, name: str, **extra) -> dict:  # noqa: ANN001, ANN003
    r = s.client.post(GROUPS, json={"name": name} | extra)
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------ Gruppen


def test_groups_catalog_tree_uniqueness_and_rights(db, client_factory, mv):  # noqa: ANN001
    sport = _group(mv, "Abteilung Sport", kind="Abteilung", leader="Erika Beispiel")
    swim = _group(mv, "Schwimmen", kind="Gruppe", parent_id=sport["id"])
    assert swim["path"] == "Abteilung Sport › Schwimmen"
    dup = mv.client.post(GROUPS, json={"name": "schwimmen"})
    assert dup.status_code == 400 and dup.json()["field_errors"]["name"] == "Bereits vergeben"
    # keine Schleife: Sport darf nicht unter Schwimmen stehen
    loop = mv.client.put(f"{GROUPS}/{sport['id']}", json={"name": "Abteilung Sport", "parent_id": swim["id"],
                                                          "version": sport["version"]})  # fmt: skip
    assert loop.status_code == 400 and "parent_id" in loop.json()["field_errors"]
    # nur lesen: Liste ja, anlegen nein
    make_role(db, "nur_lesen_rel", ["members.read"])
    make_user(db, "leser.rel", roles=["nur_lesen_rel"])
    reader = login(client_factory(), "leser.rel")
    assert reader.client.get(GROUPS).status_code == 200
    assert reader.client.post(GROUPS, json={"name": "Chor"}).status_code == 403
    # Untergruppe verhindert das Löschen der Abteilung
    r = mv.client.delete(f"{GROUPS}/{sport['id']}", params={"version": sport["version"]})
    assert r.status_code == 400 and "Untergruppen" in r.json()["message"]
    assert db.execute(select(AuditEntry).where(AuditEntry.action == "members.group.created")).first()


def test_contact_groups_period_history_and_filter_with_subgroups(db, mv):  # noqa: ANN001
    today = berlin_today()
    sport = _group(mv, "Sport")
    swim = _group(mv, "Schwimmen", parent_id=sport["id"])
    berta = _member(mv)
    max_ = _member(mv, first_name="Max", last_name="Mustermann")
    url = f"{MEMBERS}/{berta['id']}/groups"
    cg = mv.client.post(url, json={"group_id": swim["id"], "valid_from": str(today - timedelta(days=30))})
    assert cg.status_code == 201 and cg.json()["current"] is True and cg.json()["path"] == "Sport › Schwimmen"
    old = mv.client.post(f"{MEMBERS}/{max_['id']}/groups", json={"group_id": sport["id"],
                         "valid_to": str(today - timedelta(days=1))})  # fmt: skip
    assert old.json()["current"] is False
    bad = mv.client.post(url, json={"group_id": sport["id"], "valid_from": "2025-02-01", "valid_to": "2025-01-01"})
    assert bad.status_code == 400 and "valid_to" in bad.json()["field_errors"]
    # Filter „Sport (heute)“ findet Berta über die Untergruppe, nicht Max (beendet)
    found = mv.client.get(MEMBERS, params={"group_id": sport["id"]}).json()
    assert [i["id"] for i in found["items"]] == [berta["id"]]
    assert mv.client.get(MEMBERS, params={"group_id": swim["id"]}).json()["total"] == 1
    groups = {g["name"]: g for g in mv.client.get(GROUPS).json()}
    assert groups["Schwimmen"]["current"] == 1 and groups["Sport"]["used"] == 1
    # Ändern und Entfernen mit Historie
    upd = mv.client.put(f"{url}/{cg.json()['id']}", json={"group_id": swim["id"], "valid_from": None,
                        "valid_to": str(today + timedelta(days=10)), "version": cg.json()["version"]})  # fmt: skip
    assert upd.status_code == 200, upd.text
    rm = mv.client.delete(f"{url}/{cg.json()['id']}", params={"version": upd.json()["version"]})
    assert rm.status_code == 204
    hist = db.execute(select(MemberStatusHistory).where(MemberStatusHistory.field == "group")).scalars().all()
    assert len(hist) == 4  # Berta zugeordnet, geändert, entfernt; Max zugeordnet
    # deaktivierte Gruppe nicht neu zuordenbar
    upd_g = mv.client.put(f"{GROUPS}/{sport['id']}", json={"name": "Sport", "active": False,
                          "version": groups["Sport"]["version"]})  # fmt: skip
    assert upd_g.status_code == 200
    r = mv.client.post(url, json={"group_id": sport["id"]})
    assert r.status_code == 400 and r.json()["field_errors"]["group_id"] == "Die Gruppe ist deaktiviert"


def test_group_filter_in_distribution_list_and_list_header(mv):  # noqa: ANN001
    chor = _group(mv, "Chor")
    berta = _member(mv, street="Am Testweg 1", postal_code="01234", city="Teststadt")
    mv.client.post(f"{MEMBERS}/{berta['id']}/groups", json={"group_id": chor["id"]})
    _member(mv, first_name="Max", last_name="Mustermann")
    dl = mv.client.post(f"{API}/circulars/lists", json={"name": "Chor", "filter": {"group_id": [chor["id"]]}})
    assert dl.status_code == 201, dl.text
    assert dl.json()["count"] == 1
    pdf = mv.client.get(f"{MEMBERS}/lists/address", params={"group_id": chor["id"], "format": "csv"})
    assert pdf.status_code == 200 and "Gruppe (heute, mit Untergruppen): Chor" in pdf.content.decode(
        "utf-8-sig"
    ).replace('"', "")


def test_admin_sees_no_groups(admin):  # noqa: ANN001
    assert admin.client.get(GROUPS).status_code == 403


# ---------------------------------------------------------------------------------------------- Haushalte

HOUSEHOLDS = f"{API}/households"


def test_household_roles_one_per_contact_history_and_filter(db, mv):  # noqa: ANN001
    erika = _member(mv, first_name="Erika")
    max_ = _member(mv, first_name="Max", last_name="Beispiel", birth_date="2015-05-05")
    other = _member(mv, first_name="Otto", last_name="Muster")
    r = mv.client.post(HOUSEHOLDS, json={"name": "Familie Beispiel", "member": {"contact_id": erika["id"],
                                                                                "role": "parent"}})  # fmt: skip
    assert r.status_code == 201, r.text
    h = r.json()
    r = mv.client.post(f"{HOUSEHOLDS}/{h['id']}/members", json={"contact_id": max_["id"], "role": "child",
                                                                "version": h["version"]})  # fmt: skip
    assert r.status_code == 201, r.text
    h = r.json()
    assert [(m["label"], m["role_label"]) for m in h["members"]] == [
        ("Erika Beispiel", "Elternteil"),
        ("Max Beispiel", "Kind"),
    ]
    # veraltete Version wird abgelehnt
    stale = mv.client.post(f"{HOUSEHOLDS}/{h['id']}/members", json={"contact_id": other["id"], "role": "other",
                                                                    "version": h["version"] - 1})  # fmt: skip
    assert stale.status_code == 409
    # ein Kontakt höchstens in einem Haushalt
    second = mv.client.post(HOUSEHOLDS, json={"name": "Zweiter", "member": {"contact_id": max_["id"],
                                                                            "role": "child"}})  # fmt: skip
    assert second.status_code == 400 and "Familie Beispiel" in second.json()["message"]
    assert mv.client.get(f"{MEMBERS}/{max_['id']}/household").json()["name"] == "Familie Beispiel"
    assert mv.client.get(f"{MEMBERS}/{other['id']}/household").json() is None
    # Filter
    assert mv.client.get(MEMBERS, params={"household": "any"}).json()["total"] == 2
    assert [i["id"] for i in mv.client.get(MEMBERS, params={"household": "none"}).json()["items"]] == [other["id"]]
    assert mv.client.get(MEMBERS, params={"household": "x"}).status_code == 400
    # Suche nach Mitglied, Rolle ändern, entfernen; der letzte Austritt löst den Haushalt auf
    assert [x["name"] for x in mv.client.get(HOUSEHOLDS, params={"q": "max"}).json()] == ["Familie Beispiel"]
    kid = next(m for m in h["members"] if m["contact_id"] == max_["id"])
    h = mv.client.put(f"{HOUSEHOLDS}/{h['id']}/members/{kid['id']}", json={"role": "other",
                      "version": h["version"]}).json()  # fmt: skip
    assert {m["role"] for m in h["members"]} == {"parent", "other"}
    for m in h["members"]:
        cur = mv.client.get(f"{HOUSEHOLDS}/{h['id']}")
        if cur.status_code != 200:
            break
        assert mv.client.delete(f"{HOUSEHOLDS}/{h['id']}/members/{m['id']}",
                                params={"version": cur.json()["version"]}).status_code == 204  # fmt: skip
    assert mv.client.get(f"{HOUSEHOLDS}/{h['id']}").status_code == 404
    fields = db.execute(select(MemberStatusHistory.field).where(MemberStatusHistory.field == "household")).all()
    assert len(fields) == 5  # 2 x hinzugefügt, 1 x Rolle, 2 x entfernt


def test_one_letter_per_household_in_circular(db, client_factory):  # noqa: ANN001
    make_user(db, "rs.rel", roles=["member_management"])
    s = login(client_factory(), "rs.rel")
    addr = {"street": "Am Testweg 1", "postal_code": "01234", "city": "Teststadt"}
    erika = _member(s, first_name="Erika", **addr)
    max_ = _member(s, first_name="Max", birth_date="2015-05-05", **addr)
    otto = _member(s, first_name="Otto", last_name="Muster", **addr)
    h = s.client.post(HOUSEHOLDS, json={"name": "Familie Beispiel", "member": {"contact_id": max_["id"],
                                                                               "role": "child"}}).json()  # fmt: skip
    s.client.post(f"{HOUSEHOLDS}/{h['id']}/members", json={"contact_id": erika["id"], "role": "parent",
                                                           "version": h["version"]})  # fmt: skip
    body = {"kind": "notice", "subject": "Einladung", "body": "{briefanrede}", "one_letter_per_household": True}
    c = s.client.post(f"{API}/circulars", json=body)
    assert c.status_code == 201 and c.json()["one_letter_per_household"] is True
    pv = s.client.get(f"{API}/circulars/{c.json()['id']}/preview").json()
    by_id = {p["contact_id"]: p for p in pv["recipients"]}
    assert by_id[erika["id"]]["channel"] == "post" and by_id[otto["id"]]["channel"] == "post"
    assert by_id[max_["id"]]["channel"] == "skipped"
    assert "ein Brief je Haushalt, Brief geht an Beispiel, Erika" in by_id[max_["id"]]["reason"]


# ------------------------------------------------------------------------------- Gesetzliche Vertretung


def test_guardians_linked_or_free_consent_minor_filter_and_rights(db, client_factory, mv):  # noqa: ANN001
    today = berlin_today()
    kid_birth = today.replace(year=today.year - 10)
    kid = _member(mv, first_name="Mia", birth_date=kid_birth.isoformat())
    _member(mv, first_name="Lena", birth_date=today.replace(year=today.year - 30).isoformat())
    parent = _member(mv, first_name="Erika")
    url = f"{MEMBERS}/{kid['id']}/guardians"
    g = mv.client.get(url).json()
    assert g["minor"] is True and g["missing"] is True and g["guardians"] == []
    found = mv.client.get(MEMBERS, params={"minor_without_guardian": True}).json()
    assert [i["id"] for i in found["items"]] == [kid["id"]]
    # weder Kontakt noch Name, ungültige E-Mail, sich selbst
    assert mv.client.post(url, json={}).json()["field_errors"]["name"]
    assert mv.client.post(url, json={"name": "X", "email": "kaputt"}).json()["field_errors"]["email"]
    assert mv.client.post(url, json={"guardian_contact_id": kid["id"]}).status_code == 400
    r = mv.client.post(url, json={"guardian_contact_id": parent["id"], "relation": "Mutter", "name": "wird leer"})
    assert r.status_code == 201, r.text
    linked = r.json()["guardians"][0]
    assert linked["label"] == "Erika Beispiel" and linked["name"] is None and r.json()["missing"] is False
    r = mv.client.post(url, json={"name": "Hans Beispiel", "relation": "Vater", "email": "hans@beispiel.example"})
    assert r.status_code == 201 and len(r.json()["guardians"]) == 2
    assert mv.client.post(url, json={"name": "Dritte Person"}).status_code == 400  # höchstens zwei
    assert mv.client.get(MEMBERS, params={"minor_without_guardian": True}).json()["total"] == 0
    # Gegenrichtung: Erika ist Vertretung für Mia
    wards = mv.client.get(f"{MEMBERS}/{parent['id']}/guardians").json()["wards"]
    assert [w["contact_id"] for w in wards] == [kid["id"]]
    # Zustimmung: nicht in der Zukunft, Version des Kontakts
    v = r.json()["contact_version"]
    bad = mv.client.put(f"{MEMBERS}/{kid['id']}/guardian-consent",
                        json={"consent_on": (today + timedelta(days=1)).isoformat(), "version": v})  # fmt: skip
    assert bad.status_code == 400
    ok = mv.client.put(f"{MEMBERS}/{kid['id']}/guardian-consent", json={"consent_on": today.isoformat(), "version": v})
    assert ok.status_code == 200 and ok.json()["consent_on"] == today.isoformat()
    # ändern und entfernen
    free = next(x for x in ok.json()["guardians"] if x["guardian_contact_id"] is None)
    upd = mv.client.put(f"{url}/{free['id']}", json={"name": "Hans Beispiel", "relation": "Vormund",
                                                     "version": free["version"]})  # fmt: skip
    assert upd.status_code == 200
    assert mv.client.delete(f"{url}/{free['id']}", params={"version": free["version"] + 1}).status_code == 204
    hist = {h.field for h in db.execute(select(MemberStatusHistory)).scalars()}
    assert {"guardian", "guardian_consent_on"} <= hist
    # nur lesen: ansehen ja, ändern nein
    make_role(db, "lesen_vertretung", ["members.read"])
    make_user(db, "leser.vertretung", roles=["lesen_vertretung"])
    reader = login(client_factory(), "leser.vertretung")
    assert reader.client.get(url).status_code == 200
    assert reader.client.post(url, json={"name": "X"}).status_code == 403


def test_anonymize_removes_household_and_guardians_keeps_groups(db, mv):  # noqa: ANN001
    from datetime import date

    from app.models import Contact, ContactGroup, LegalGuardian
    from app.services import privacy
    from app.services.audit import Actor

    kid = _member(mv, first_name="Mia", birth_date="2016-01-01")
    parent = _member(mv, first_name="Erika")
    h = mv.client.post(HOUSEHOLDS, json={"name": "Familie Beispiel", "member": {"contact_id": kid["id"],
                                                                                "role": "child"}}).json()  # fmt: skip
    mv.client.post(f"{HOUSEHOLDS}/{h['id']}/members", json={"contact_id": parent["id"], "role": "parent",
                                                            "version": h["version"]})  # fmt: skip
    mv.client.post(f"{MEMBERS}/{kid['id']}/guardians", json={"name": "Hans Beispiel"})
    mv.client.post(f"{MEMBERS}/{kid['id']}/guardians", json={"guardian_contact_id": parent["id"]})
    chor = _group(mv, "Chor")
    mv.client.post(f"{MEMBERS}/{kid['id']}/groups", json={"group_id": chor["id"]})
    result = privacy.anonymize_contact(db, db.get(Contact, kid["id"]), Actor(None), date.today())
    db.commit()
    assert result["households"] == 1 and result["guardians"] == 2
    assert db.scalar(select(LegalGuardian).where(LegalGuardian.contact_id == kid["id"])) is None
    assert mv.client.get(f"{MEMBERS}/{parent['id']}/household").json()["members"][0]["contact_id"] == parent["id"]
    assert db.scalar(select(ContactGroup).where(ContactGroup.contact_id == kid["id"])) is not None


# ------------------------------------------------------------------------------------ Ehrungen und Jubiläen

HONOR_TYPES = f"{API}/honor-types"


def _pdf_text(content: bytes) -> str:
    import io

    from pypdf import PdfReader

    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(content)).pages)


def test_honor_types_and_honors_with_history_filter_and_rights(db, client_factory, mv):  # noqa: ANN001
    silver = mv.client.post(HONOR_TYPES, json={"name": "Ehrennadel Silber", "min_years": 25})
    assert silver.status_code == 201, silver.text
    silver = silver.json()
    gold = mv.client.post(HONOR_TYPES, json={"name": "Ehrennadel Gold", "min_years": 40}).json()
    assert mv.client.post(HONOR_TYPES, json={"name": "ehrennadel silber"}).status_code == 400
    assert mv.client.post(HONOR_TYPES, json={"name": "Zu früh", "min_years": 0}).status_code == 422
    erika = _member(mv, first_name="Erika")
    url = f"{MEMBERS}/{erika['id']}/honors"
    future = (berlin_today() + timedelta(days=1)).isoformat()
    assert mv.client.post(url, json={"honor_type_id": silver["id"], "awarded_on": future}).status_code == 400
    r = mv.client.post(url, json={"honor_type_id": silver["id"], "awarded_on": "2024-05-01", "note": " MV 2024 "})
    assert r.status_code == 201, r.text
    h = r.json()["honors"][0]
    assert h["honor_type_name"] == "Ehrennadel Silber" and h["note"] == "MV 2024"
    upd = mv.client.put(f"{url}/{h['id']}", json={"honor_type_id": silver["id"], "awarded_on": "2024-05-02",
                                                  "version": h["version"]})  # fmt: skip
    assert upd.status_code == 200 and upd.json()["honors"][0]["awarded_on"] == "2024-05-02"
    # Filter „Ehrung erhalten“
    _member(mv, first_name="Otto", last_name="Muster")
    found = mv.client.get(MEMBERS, params={"honor_type_id": silver["id"]}).json()
    assert [i["id"] for i in found["items"]] == [erika["id"]]
    assert mv.client.get(MEMBERS, params={"honor_type_id": gold["id"]}).json()["total"] == 0
    # Verwendete Art lässt sich nicht löschen, nur deaktivieren; deaktivierte nicht neu vergeben
    types = {t["name"]: t for t in mv.client.get(HONOR_TYPES).json()}
    assert types["Ehrennadel Silber"]["used"] == 1
    assert mv.client.delete(f"{HONOR_TYPES}/{silver['id']}", params={"version": silver["version"]}).status_code == 400
    off = mv.client.put(f"{HONOR_TYPES}/{gold['id']}", json={"name": "Ehrennadel Gold", "min_years": 40,
                                                             "active": False, "version": gold["version"]})  # fmt: skip
    assert off.status_code == 200
    r = mv.client.post(url, json={"honor_type_id": gold["id"], "awarded_on": "2024-05-01"})
    assert r.status_code == 400 and r.json()["field_errors"]["honor_type_id"] == "Die Ehrungsart ist deaktiviert"
    assert mv.client.delete(f"{HONOR_TYPES}/{gold['id']}", params={"version": off.json()["version"]}).status_code == 204
    # entfernen mit Historie
    cur = mv.client.get(url).json()["honors"][0]
    assert mv.client.delete(f"{url}/{cur['id']}", params={"version": cur["version"]}).status_code == 204
    hist = list(db.execute(select(MemberStatusHistory).where(MemberStatusHistory.field == "honor")).scalars())
    assert [(x.old_value, x.new_value) for x in hist] == [
        (None, "Ehrennadel Silber (01.05.2024)"),
        ("Ehrennadel Silber (01.05.2024)", "Ehrennadel Silber (02.05.2024)"),
        ("Ehrennadel Silber (02.05.2024)", None),
    ]
    # Rechte: Stammdaten nur mit members.functions, Verleihen nur mit members.write
    make_role(db, "nur_lesen_ehr", ["members.read"])
    make_user(db, "leser.ehr", roles=["nur_lesen_ehr"])
    reader = login(client_factory(), "leser.ehr")
    assert reader.client.get(HONOR_TYPES).status_code == 200 and reader.client.get(url).status_code == 200
    assert reader.client.post(HONOR_TYPES, json={"name": "X"}).status_code == 403
    assert reader.client.post(url, json={"honor_type_id": silver["id"], "awarded_on": "2024-01-01"}).status_code == 403
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "members.honor.awarded")) is not None


def test_credited_entry_jubilee_settings_and_lists(db, mv):  # noqa: ANN001
    year = berlin_today().year
    silver = mv.client.post(HONOR_TYPES, json={"name": "Ehrennadel Silber", "min_years": 25}).json()
    erika = _member(mv, first_name="Erika", entry_date=f"{year - 25}-03-15")  # 25 Jahre
    otto = _member(mv, first_name="Otto", last_name="Muster", entry_date=f"{year - 3}-06-01")
    _member(mv, first_name="Lena", last_name="Probe", entry_date=f"{year - 12}-01-10")  # kein Jubiläum
    gone = _member(mv, first_name="Paul", last_name="Weg", entry_date=f"{year - 10}-09-01",
                   exit_date=f"{year}-08-31")  # Austritt vor dem Jubiläumstag  # fmt: skip
    assert gone["exit_date"]
    # anrechenbares Eintrittsdatum: Otto war schon früher Mitglied
    r = mv.client.put(f"{MEMBERS}/{otto['id']}/credited-entry",
                      json={"credited_entry_date": f"{year - 40}-06-01", "version": otto["version"]})  # fmt: skip
    assert r.status_code == 200 and r.json()["membership_start"] == f"{year - 40}-06-01"
    stale = mv.client.put(f"{MEMBERS}/{otto['id']}/credited-entry",
                          json={"credited_entry_date": None, "version": otto["version"]})  # fmt: skip
    assert stale.status_code == 409
    # Jubiläumsjahre
    s = mv.client.get(f"{API}/jubilee-settings").json()
    assert s == {"years": [10, 25, 40, 50, 60], "version": 0}
    assert mv.client.put(f"{API}/jubilee-settings", json={"years": [], "version": 0}).status_code == 422
    # Liste (CSV)
    r = mv.client.get(f"{MEMBERS}/lists/jubilees", params={"format": "csv"})
    assert r.status_code == 200, r.text
    text = r.content.decode("utf-8-sig").replace('"', "")
    assert f"15.03.{year};25;Beispiel, Erika" in text and "Ehrennadel Silber" in text  # mögliche Ehrung
    assert f"01.06.{year};40;Muster, Otto" in text
    assert "Probe" not in text and "Weg, Paul" not in text
    # 12 Jahre aufnehmen
    r = mv.client.put(f"{API}/jubilee-settings", json={"years": [12, 25, 40], "version": 0})
    assert r.status_code == 200 and r.json()["years"] == [12, 25, 40]
    text = (
        mv.client.get(f"{MEMBERS}/lists/jubilees", params={"format": "csv"})
        .content.decode("utf-8-sig")
        .replace('"', "")
    )
    assert "Probe, Lena" in text
    # verliehene Ehrung erscheint, mögliche entfällt
    mv.client.post(
        f"{MEMBERS}/{erika['id']}/honors", json={"honor_type_id": silver["id"], "awarded_on": f"{year}-01-01"}
    )
    pdf = mv.client.get(f"{MEMBERS}/lists/jubilees", params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert "Jubiläumsliste" in _pdf_text(pdf.content)
    # Ehrungsliste mit Filter auf die Art
    r = mv.client.get(f"{MEMBERS}/lists/honors", params={"format": "csv", "list_honor_type_id": silver["id"]})
    assert r.status_code == 200
    text = r.content.decode("utf-8-sig").replace('"', "")
    assert "Ehrung: Ehrennadel Silber" in text and f"01.01.{year};Ehrennadel Silber;Beispiel, Erika" in text
    assert mv.client.get(f"{MEMBERS}/lists/honors", params={"format": "xlsx"}).status_code == 200
    # Haushaltsliste
    first = {"contact_id": erika["id"], "role": "parent"}
    h = mv.client.post(f"{API}/households", json={"name": "Familie Beispiel", "member": first}).json()
    second = {"contact_id": otto["id"], "role": "partner", "version": h["version"]}
    mv.client.post(f"{API}/households/{h['id']}/members", json=second)
    r = mv.client.get(f"{MEMBERS}/lists/households", params={"format": "csv", "ids": [erika["id"]]})
    text = r.content.decode("utf-8-sig").replace('"', "")
    assert "Familie Beispiel;Beispiel, Erika;;Elternteil" in text
    assert "Familie Beispiel;Muster, Otto;;Partner/in" in text
    audit = list(db.execute(select(AuditEntry).where(AuditEntry.action == "members.list_exported")).scalars())
    assert {a.details["list"] for a in audit} >= {"jubilees", "honors", "households"}
