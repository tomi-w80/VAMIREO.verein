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
    assert pdf.status_code == 200 and "Gruppe (heute, mit Untergruppen): Chor" in pdf.content.decode("utf-8-sig")


def test_admin_sees_no_groups(admin):  # noqa: ANN001
    assert admin.client.get(GROUPS).status_code == 403
