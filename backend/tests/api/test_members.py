"""Mitglieder und Kontakte: Rechte, Anlage, Änderung, Nummern, Status, Liste, Export (V-M-01–V-M-03, V-R-02).

Ausschließlich frei erfundene Personen und Adressen (V-X-04).
"""

from datetime import date, timedelta

import pytest

from app.core.time import berlin_today
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1/members"
ADMIN = "/api/internal/v1/admin"


@pytest.fixture
def mv(db, client_factory):  # noqa: ANN001, ANN201
    """Angemeldete Person mit der Standardrolle Mitgliederverwaltung."""
    make_user(db, "mv.test", roles=["member_management"], first_name="Mona")
    return login(client_factory(), "mv.test")


def _member(**overrides):  # noqa: ANN003, ANN202
    body = {
        "kind": "person",
        "is_member": True,
        "last_name": "Beispiel",
        "first_name": "Berta",
        "street": "Am Testweg 3",
        "postal_code": "01234",
        "city": "Teststadt",
        "email": "berta.beispiel@example.org",
        "entry_date": "2020-04-01",
    }
    body.update(overrides)
    return body


def _create(s, **overrides):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(API, json=_member(**overrides))
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------------------------------- Rechte


def test_without_member_rights_everything_is_forbidden(db, client_factory, admin):  # noqa: ANN001
    """Neue Konten und die Systemadministration sehen keine Mitgliederdaten (TA-A03, TA-A04, AT-13)."""
    make_user(db, "ohne.rechte")
    plain = login(client_factory(), "ohne.rechte")
    for s in (plain, admin):
        assert s.client.get(API).status_code == 403
        assert s.client.get(f"{API}/meta").status_code == 403
        assert s.client.post(API, json=_member()).status_code == 403
        assert s.client.get(f"{API}/export.csv").status_code == 403
        assert s.client.get("/api/internal/v1/member-imports").status_code == 403


def test_read_only_role_cannot_change_or_export(db, client_factory, mv):  # noqa: ANN001
    created = _create(mv)
    make_role(db, "nur_lesen", ["members.read"])
    make_user(db, "lese.person", roles=["nur_lesen"])
    s = login(client_factory(), "lese.person")
    assert s.client.get(f"{API}/{created['id']}").status_code == 200
    meta = s.client.get(f"{API}/meta").json()
    assert meta["can_write"] is False and meta["can_export"] is False
    body = _member(version=created["version"], city="Anderswo")
    assert s.client.put(f"{API}/{created['id']}", json=body).status_code == 403
    assert s.client.post(f"{API}/{created['id']}/archive", json={"version": 1, "reason": "Test"}).status_code == 403
    assert s.client.get(f"{API}/export.csv").status_code == 403
    assert s.client.get(f"{API}/export/wiso").status_code == 403


def test_granting_member_rights_requires_reason(db, admin):  # noqa: ANN001
    """Fachrechte mit Personenbezug nur mit Begründung vergeben (V-R-02)."""
    from sqlalchemy import select

    from app.models import Role

    user = make_user(db, "neu.mv")
    role_id = str(db.execute(select(Role.id).where(Role.key == "member_management")).scalar_one())
    r = admin.client.post(f"{ADMIN}/users/{user.id}/roles", json={"role_id": role_id, "reason": ""})
    assert r.status_code == 400
    r = admin.client.post(f"{ADMIN}/users/{user.id}/roles", json={"role_id": role_id, "reason": "Vorstandsbeschluss"})
    assert r.status_code in (200, 201), r.text


# ----------------------------------------------------------------------------------- Anlage/Änderung


def test_create_read_update_with_contact_persons_and_custom_fields(mv):  # noqa: ANN001
    created = _create(
        mv,
        kind="organization",
        last_name="Fiktiv-Werkstatt GmbH",
        first_name=None,
        custom_values={"3": "Sponsor seit 2019"},
        contact_persons=[
            {"last_name": "Probe", "first_name": "Paula", "function": "Kasse", "email": "paula@example.org"},
            {"last_name": "Versuch", "first_name": "Volker", "is_primary": True},
        ],
    )
    assert created["status"] == "active"
    assert created["postal_code"] == "01234"  # führende Null bleibt erhalten
    assert created["custom_values"] == {"3": "Sponsor seit 2019"}
    primary = [p for p in created["contact_persons"] if p["is_primary"]]
    assert len(primary) == 1 and primary[0]["last_name"] == "Versuch"

    body = _member(
        version=created["version"],
        kind="organization",
        last_name="Fiktiv-Werkstatt GmbH",
        city="Neustadt",
        custom_values={"3": "Sponsor seit 2019"},
        contact_persons=[{"last_name": "Probe", "first_name": "Paula"}],
    )
    r = mv.client.put(f"{API}/{created['id']}", json=body)
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["city"] == "Neustadt" and updated["version"] == created["version"] + 1
    assert [p["is_primary"] for p in updated["contact_persons"]] == [True]
    # veralteter Stand wird abgelehnt (optimistische Sperre)
    assert mv.client.put(f"{API}/{created['id']}", json=body).status_code == 409


def test_validation_messages_are_field_related(mv):  # noqa: ANN001
    r = mv.client.post(
        API,
        json=_member(email="kein-at-zeichen", entry_date="2020-01-01", exit_date="2019-12-31", last_name=" "),
    )
    assert r.status_code == 400
    fields = r.json()["field_errors"]
    assert {"email", "exit_date", "last_name"} <= set(fields)


def test_member_numbers_are_unique_and_never_reused(mv):  # noqa: ANN001
    """Nummern eindeutig, auch frühere Nummern werden nicht wiederverwendet (V-M-03)."""
    a = _create(mv, number="0100")
    r = mv.client.post(API, json=_member(number="0100", last_name="Zweite"))
    assert r.status_code == 400 and r.json()["code"] == "number_taken"
    # Nummer von A ändern: die alte Nummer bleibt für A reserviert
    r = mv.client.put(f"{API}/{a['id']}", json=_member(version=a["version"], number="0101"))
    assert r.status_code == 200 and r.json()["number"] == "0101"
    r = mv.client.post(API, json=_member(number="0100", last_name="Dritte"))
    assert r.status_code == 400 and r.json()["code"] == "number_taken"


def test_automatic_number_range(db, mv, admin):  # noqa: ANN001
    """Nummernkreis in sys → Vereinseinstellungen; vergebene Nummern werden übersprungen."""
    r = admin.client.get(f"{ADMIN}/association")
    assert r.status_code == 200
    rng = r.json()["number_range"]
    assert rng["auto"] is False  # Vorschlag bis zur Entscheidung OE-08
    r = admin.client.put(
        f"{ADMIN}/association/number-range",
        json={"version": rng["version"], "auto": True, "prefix": "M", "next": 7, "width": 4, "grouping": False},
    )
    assert r.status_code == 200 and r.json()["preview"] == "M0007"
    _create(mv, number="M0007", last_name="Vorhanden")
    created = _create(mv, assign_number=True, last_name="Automatisch")
    assert created["number"] == "M0008"
    again = _create(mv, assign_number=True, last_name="Nochmal")
    assert again["number"] == "M0009"


def test_numbers_keep_wiso_syntax_and_continue_above_highest(db, mv, admin):  # noqa: ANN001
    """OE-08: Nummern mit Tausenderpunkt wie in WISO; automatische Vergabe oberhalb der höchsten Nummer."""
    rng = admin.client.get(f"{ADMIN}/association").json()["number_range"]
    assert rng["grouping"] is True and rng["highest_assigned"] is None
    _create(mv, number="10.081", last_name="Höchste")
    _create(mv, number="9.950", last_name="Niedriger")
    _create(mv, number="Alt-3", last_name="Andere Schreibweise")
    rng = admin.client.get(f"{ADMIN}/association").json()["number_range"]
    assert rng["highest_assigned"] == "10.081" and rng["preview"] == "10.082"
    r = admin.client.put(f"{ADMIN}/association/number-range", json={"version": rng["version"], "auto": True})
    assert r.status_code == 200
    assert _create(mv, assign_number=True, last_name="Neu")["number"] == "10.082"
    assert _create(mv, assign_number=True, last_name="Neu2")["number"] == "10.083"
    items = mv.client.get(API, params={"sort": "number"}).json()["items"]
    assert [i["number"] for i in items] == ["9.950", "10.081", "10.082", "10.083", "Alt-3"]


def test_marital_status_codes(mv):  # noqa: ANN001
    meta = mv.client.get(f"{API}/meta").json()
    assert meta["marital_statuses"] == {
        "0": "keine Angabe",
        "1": "ledig",
        "2": "verheiratet",
        "3": "geschieden",
        "4": "verwitwet",
    }
    c = _create(mv, marital_status="3")
    assert c["marital_status"] == "3"
    r = mv.client.post(API, json=_member(marital_status="verheiratet"))
    assert r.status_code == 400 and "marital_status" in r.json()["field_errors"]


def test_active_dates_are_validated_filterable_and_exportable(mv):  # noqa: ANN001
    """AKTIVVON/AKTIVBIS sind auswertbar (OE-05): Prüfung, Stichtagsfilter, Listenexport."""
    r = mv.client.post(API, json=_member(active_from="2026-02-01", active_to="2026-01-01"))
    assert r.status_code == 400 and "active_to" in r.json()["field_errors"]
    _create(mv, last_name="Sommer", active_from="2026-06-01", active_to="2026-08-31")
    _create(mv, last_name="Offen", active_from="2020-01-01")
    _create(mv, last_name="Ohne")
    names = lambda **p: sorted(i["last_name"] for i in mv.client.get(API, params=p).json()["items"])  # noqa: E731
    assert names(active_on="2026-07-01") == ["Offen", "Sommer"]
    assert names(active_on="2026-12-01") == ["Offen"]
    assert names(active_dates="any") == ["Offen", "Sommer"]
    assert names(active_dates="none") == ["Ohne"]
    assert mv.client.get(API, params={"active_dates": "x"}).status_code == 400
    csv_text = mv.client.get(
        f"{API}/export.csv", params={"columns": ["last_name", "active_from", "active_to"], "active_dates": "any"}
    ).content.decode("utf-8-sig")
    assert '"Sommer";"01.06.2026";"31.08.2026"' in csv_text


def test_status_is_derived_from_entry_exit_and_archive_only(mv):  # noqa: ANN001
    """AKTIVVON/AKTIVBIS fließen nicht in den Status ein (OE-05)."""
    today = berlin_today()
    future = _create(mv, last_name="Zukunft", entry_date=(today + timedelta(days=10)).isoformat())
    exited = _create(
        mv, last_name="Ehemals", entry_date="2000-01-01", exit_date=(today - timedelta(days=1)).isoformat()
    )
    exiting = _create(mv, last_name="Bisheute", entry_date="2000-01-01", exit_date=today.isoformat())
    unknown = _create(mv, last_name="Ohnedatum", entry_date=None, active_from="2000-01-01", active_to="2001-01-01")
    contact = _create(mv, last_name="Spenderin", is_member=False, entry_date=None)
    assert future["status"] == "future"
    assert exited["status"] == "exited"
    assert exiting["status"] == "active"  # Austritt zum heutigen Tag: heute noch Mitglied
    assert unknown["status"] == "unknown"
    assert contact["status"] == "contact"


def test_archive_and_restore_with_history(mv):  # noqa: ANN001
    c = _create(mv)
    r = mv.client.post(f"{API}/{c['id']}/archive", json={"version": c["version"], "reason": "Verstorben (fiktiv)"})
    assert r.status_code == 200 and r.json()["status"] == "archived"
    archived = r.json()
    body = _member(version=archived["version"], city="Woanders")
    r = mv.client.put(f"{API}/{c['id']}", json=body)
    assert r.status_code == 400  # archivierte Kontakte sind schreibgeschützt
    r = mv.client.post(f"{API}/{c['id']}/restore", json={"version": archived["version"], "reason": "Irrtum"})
    assert r.status_code == 200 and r.json()["status"] == "active"
    history = mv.client.get(f"{API}/{c['id']}/history").json()
    archived_entries = [h for h in history if h["field"] == "archived"]
    assert [h["new_value"] for h in archived_entries] == ["nein", "ja"]
    assert archived_entries[1]["reason"] == "Verstorben (fiktiv)"
    # Es gibt keinen Löschendpunkt (Archivierung statt Löschung, V-M-03)
    assert mv.client.delete(f"{API}/{c['id']}").status_code == 405


def test_audit_contains_references_but_no_personal_data(db, mv):  # noqa: ANN001
    from sqlalchemy import select

    from app.models import AuditEntry

    c = _create(mv, last_name="Geheimname")
    mv.client.put(f"{API}/{c['id']}", json=_member(version=c["version"], last_name="Geheimname", city="Ortgeheim"))
    entries = db.execute(select(AuditEntry).where(AuditEntry.object_id == c["id"])).scalars().all()
    assert {e.action for e in entries} == {"member.created", "contact.updated"}
    dump = str([e.details for e in entries])
    assert "Geheimname" not in dump and "Ortgeheim" not in dump and "city" in dump


# ------------------------------------------------------------------------------------- Zusatzfelder


def test_custom_field_types_are_validated_and_type_change_checked(mv, admin):  # noqa: ANN001
    r = admin.client.put(
        f"{ADMIN}/association/custom-fields/2",
        json={"version": 0, "label": "Ehrenamt seit", "field_type": "date", "required": False},
    )
    assert r.status_code == 200, r.text
    meta = mv.client.get(f"{API}/meta").json()
    assert meta["custom_fields"][1]["label"] == "Ehrenamt seit"
    r = mv.client.post(API, json=_member(custom_values={"2": "irgendwann"}))
    assert r.status_code == 400 and "custom_values.2" in r.json()["field_errors"]
    _create(mv, custom_values={"2": "01.05.2015", "5": "Freitext"})
    # Typwechsel auf Zahl scheitert, weil ein vorhandener Wert kein Zahlwert ist; Werte werden nicht gezeigt
    r = admin.client.put(
        f"{ADMIN}/association/custom-fields/2",
        json={"version": 1, "label": "Ehrenamt seit", "field_type": "number"},
    )
    assert r.status_code == 400 and r.json()["code"] == "type_mismatch"
    assert "01.05.2015" not in r.text
    # Pflichtfeld
    r = admin.client.put(
        f"{ADMIN}/association/custom-fields/4",
        json={"version": 0, "label": "Mannschaft", "field_type": "choice", "choices": ["A", "B"], "required": True},
    )
    assert r.status_code == 200
    r = mv.client.post(API, json=_member(custom_values={"2": "01.05.2015"}))
    assert r.status_code == 400 and r.json()["field_errors"]["custom_values.4"] == "Pflichtfeld"
    assert mv.client.post(API, json=_member(custom_values={"4": "B"})).status_code == 201


def test_association_settings_require_system_right(mv):  # noqa: ANN001
    assert mv.client.get(f"{ADMIN}/association").status_code == 403


# ----------------------------------------------------------------------------------- Liste, Export


def test_list_search_filter_sort_and_paging(mv):  # noqa: ANN001
    today = berlin_today()
    _create(mv, last_name="Adler", first_name="Anna", number="3", birth_date="1980-03-15", email=None)
    _create(mv, last_name="Bauer", first_name="Bernd", number="1", city="Bergdorf", entry_date="2015-06-01")
    _create(
        mv,
        last_name="Christ",
        first_name="Clara",
        number="2",
        exit_date=(today - timedelta(days=3)).isoformat(),
        entry_date="2001-01-01",
    )
    _create(mv, last_name="Spende_Prozent%", is_member=False)

    def names(**params):  # noqa: ANN003, ANN202
        r = mv.client.get(API, params=params)
        assert r.status_code == 200, r.text
        return [i["last_name"] for i in r.json()["items"]]

    assert names() == ["Adler", "Bauer", "Christ"]
    assert names(scope="contacts") == ["Spende_Prozent%"]
    assert names(scope="all", q="%") == ["Spende_Prozent%"]  # Platzhalterzeichen werden wörtlich gesucht
    assert names(q="bernd bauer") == ["Bauer"]  # Vor- und Nachname, ohne Groß-/Kleinschreibung
    assert names(q="bergdorf") == ["Bauer"]
    assert names(status="exited") == ["Christ"]
    assert names(status=["active", "exited"], sort="number") == ["Bauer", "Christ", "Adler"]
    assert names(missing="email") == ["Adler"]
    assert names(birthday_month=3) == ["Adler"]
    assert names(entry_from="2010-01-01", entry_to="2016-01-01") == ["Bauer"]
    assert names(sort="name", desc=True) == ["Christ", "Bauer", "Adler"]
    r = mv.client.get(API, params={"page_size": 2, "page": 2}).json()
    assert r["total"] == 3 and [i["last_name"] for i in r["items"]] == ["Christ"]
    assert mv.client.get(API, params={"status": "irgendwas"}).status_code == 400


def test_list_csv_export_guards_formulas_and_is_audited(db, mv):  # noqa: ANN001
    from sqlalchemy import select

    from app.models import AuditEntry

    a = _create(mv, last_name="=HYPERLINK(1)", first_name="Formel", number="1")
    _create(mv, last_name="Zweiter", number="2")
    r = mv.client.get(f"{API}/export.csv", params={"ids": [a["id"]], "columns": ["number", "last_name", "postal_code"]})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    text = r.content.decode("utf-8-sig")
    assert text.splitlines() == ['"Nummer";"Nachname/Firma";"PLZ"', '"1";"\'=HYPERLINK(1)";"01234"']
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "members.exported")).scalar_one()
    assert entry.details["count"] == 1
    assert mv.client.get(f"{API}/export.csv", params={"columns": ["passwort"]}).status_code == 400


def test_raw_wiso_export_needs_import_right(db, client_factory, mv):  # noqa: ANN001
    _create(mv, last_name="=1+1", number="1", birth_date="1990-12-24")
    make_role(db, "export_only", ["members.read", "members.export"])
    make_user(db, "exp.person", roles=["export_only"])
    s = login(client_factory(), "exp.person")
    safe = s.client.get(f"{API}/export/wiso")
    assert safe.status_code == 200
    assert "'=1+1" in safe.content.decode("utf-8-sig") and "24.12.1990" in safe.content.decode("utf-8-sig")
    assert s.client.get(f"{API}/export/wiso", params={"mode": "raw"}).status_code == 403
    raw = mv.client.get(f"{API}/export/wiso", params={"mode": "raw", "date_profile": "iso"})
    assert raw.status_code == 200
    body = raw.content.decode("utf-8-sig")
    assert '"=1+1"' in body and "1990-12-24" in body
    other = _create(mv, last_name="Auswahlprobe", number="2")
    only = mv.client.get(f"{API}/export/wiso", params={"ids": [other["id"]]}).content.decode("utf-8-sig")
    assert "Auswahlprobe" in only and "=1+1" not in only and len(only.splitlines()) == 2


def test_birth_date_in_future_rejected(mv):  # noqa: ANN001
    r = mv.client.post(API, json=_member(birth_date=(date.today() + timedelta(days=400)).isoformat()))
    assert r.status_code == 400 and "birth_date" in r.json()["field_errors"]
