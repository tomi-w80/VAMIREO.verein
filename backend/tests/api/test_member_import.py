"""WISO-Import: Probelauf, ART-Zuordnung, Dubletten, Modi, atomare Übernahme, Rundlauf (V-I-01–V-I-04, AT-01).

Grundlage ist die künstliche Datei tests/fixtures/wiso/mitglieder_fiktiv.csv bzw. hier erzeugte Zeilen mit
erfundenen Werten (V-X-04).
"""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.domain.wiso_csv import WISO_COLUMNS
from app.models import Contact
from tests.conftest import login, make_user

API = "/api/internal/v1/member-imports"
MEMBERS = "/api/internal/v1/members"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "wiso" / "mitglieder_fiktiv.csv"
MAPPING = {
    "Mitglied": {"is_member": True, "kind": "person"},
    "Firma": {"is_member": False, "kind": "organization"},
}


@pytest.fixture
def mv(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.import", roles=["member_management"])
    return login(client_factory(), "mv.import")


def _row(**values: str) -> dict[str, str]:
    r = dict.fromkeys(WISO_COLUMNS, "")
    r.update({k.replace("__", " ").upper(): v for k, v in values.items()})
    return r


def _csv(*rows: dict[str, str]) -> bytes:
    lines = [";".join(f'"{c}"' for c in WISO_COLUMNS)]
    for r in rows:
        lines.append(";".join('"' + r[c].replace('"', '""') + '"' for c in WISO_COLUMNS))
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def _upload(s, data: bytes, name: str = "export.csv", **form: str):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(API, files={"file": (name, data, "text/csv")}, data=form)
    assert r.status_code == 201, r.text
    return r.json()


def _analyze(s, batch, mode="review", confirm=False, mapping=None):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{API}/{batch['id']}/analyze",
        json={
            "version": batch["version"],
            "mode": mode,
            "confirm_number_matches": confirm,
            "art_mapping": MAPPING if mapping is None else mapping,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def _apply(s, batch):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{API}/{batch['id']}/apply", json={"version": batch["version"], "analysis_hash": batch["analysis_hash"]}
    )
    assert r.status_code == 200, r.text
    return r.json()


def _rows(s, batch, action=None):  # noqa: ANN001, ANN202
    params = {"page_size": 500}
    if action:
        params["action"] = action
    return s.client.get(f"{API}/{batch['id']}/rows", params=params).json()["items"]


def _count(db) -> int:  # noqa: ANN001
    return db.execute(select(func.count()).select_from(Contact)).scalar_one()


# ----------------------------------------------------------------------------------------- AT-01


def test_at01_fixture_import_roundtrip_and_reimport(db, mv):  # noqa: ANN001
    """Alle 55 Felder, Umlaute, PLZ 01234, leere Werte, Anführungszeichen, mehrzeilige Werte; Wiederholimport
    ohne Dubletten; Rundlauf verlustfrei (AT-01)."""
    data = FIXTURE.read_bytes()
    batch = _upload(mv, data, "mitglieder_fiktiv.csv", encoding="cp1252")
    assert batch["encoding"] == "utf-8"  # BOM ist eindeutig und geht der Auswahl vor
    assert batch["counts"]["create"] == 0 and batch["counts"]["review"] == 4  # ART noch nicht zugeordnet
    assert batch["art_values"] == {"Mitglied": 3, "Firma": 1}
    assert _count(db) == 0  # Probelauf ist rein lesend
    batch = _analyze(mv, batch)
    assert batch["counts"]["create"] == 4 and batch["counts"]["error"] == 0
    notes = [m["message"] for row in _rows(mv, batch) for m in row["messages"] if m["severity"] == "info"]
    assert any(n.startswith("INDIVIDUELL3 wird nicht übernommen") for n in notes)
    batch = _apply(mv, batch)
    assert batch["status"] == "applied" and batch["counts"]["create"] == 4
    assert _count(db) == 4

    members = mv.client.get(MEMBERS, params={"scope": "all", "sort": "number"}).json()["items"]
    by_number = {m["number"]: m for m in members}
    assert by_number["0001"]["postal_code"] == "01234"
    assert by_number["S-17"]["kind"] == "organization" and by_number["S-17"]["is_member"] is False
    assert by_number["0004"]["first_name"] == "Jörg-Søren"
    detail = mv.client.get(f"{MEMBERS}/{by_number['0002']['id']}").json()
    # INDIVIDUELL1–20 werden nicht übernommen (Vorgabe des Vereins); der Wert bleibt für den Rückexport erhalten
    assert detail["custom_values"] == {}
    assert detail["external_ids"] == [{"source": "wiso", "external_id": "1002"}]
    firm = mv.client.get(f"{MEMBERS}/{by_number['S-17']['id']}").json()
    assert firm["contact_persons"][0]["last_name"] == "Öztürk"

    # Rundlauf: Rohdatenexport entspricht Byte für Byte der Quelldatei
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all"})
    assert raw.status_code == 200
    assert raw.content == data

    # Wiederholter identischer Import: keine Dubletten, alles unverändert
    again = _upload(mv, data, "mitglieder_fiktiv.csv")
    assert again["art_mapping"] == MAPPING  # zuletzt verwendete Zuordnung wird vorgeschlagen
    assert again["counts"]["unchanged"] == 4 and again["counts"]["create"] == 0
    again = _apply(mv, again)
    assert _count(db) == 4


def test_wiso_schreibweise_import_status_and_byte_exact_roundtrip(db, mv):  # noqa: ANN001
    """Beobachtete WISO-Schreibweise mit erfundenen Werten: Windows-1252, innere Anführungszeichen nicht
    verdoppelt, ART 0/1, Nummern mit Tausenderpunkt, unsortierter DBINDEX; Rundlauf Byte für Byte."""
    data = FIXTURE.with_name("mitglieder_wiso_schreibweise.csv").read_bytes()
    batch = _upload(mv, data, "export.csv", encoding="cp1252")
    assert batch["art_values"] == {"1": 6, "0": 4}
    assert any("WISO-Schreibweise" in i["message"] for i in batch["file_issues"])
    # Vorgabe des Vereins: ART 1 = natürliche Person, 0 = juristische Person, alle Mitglieder (OE-05)
    mapping = {"1": {"is_member": True, "kind": "person"}, "0": {"is_member": True, "kind": "organization"}}
    assert batch["art_mapping"] == mapping
    assert batch["counts"]["create"] == 10 and batch["counts"]["error"] == 0
    _apply(mv, batch)

    members = mv.client.get(MEMBERS, params={"scope": "all", "sort": "number"}).json()["items"]
    by_number = {m["number"]: m for m in members}
    assert by_number["10.006"]["last_name"] == 'KGV "Gartenfreude"'
    assert by_number["10.006"]["kind"] == "organization" and by_number["10.006"]["is_member"] is True
    assert by_number["10.000"]["status"] == "exited"
    assert by_number["10.008"]["status"] == "unknown"  # Mitglied ohne Eintrittsdatum
    today = date.today()
    season = "future" if today < date(2026, 6, 1) else "active" if today <= date(2026, 8, 31) else "exited"
    assert by_number["10.014"]["status"] == season  # Saisonmitgliedschaft 2026
    firm = mv.client.get(f"{MEMBERS}/{by_number['10.011']['id']}").json()
    assert firm["contact_persons"][0]["function"] == "Geschäftsführer"
    assert all(mv.client.get(f"{MEMBERS}/{m['id']}").json()["custom_values"] == {} for m in members)
    assert mv.client.get(f"{MEMBERS}/{by_number['10.000']['id']}").json()["active_to"] == "2020-12-31"

    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all", "encoding": "cp1252"})
    assert raw.status_code == 200 and raw.content == data
    # Export für Tabellenprogramme: RFC 4180 (verdoppelte Anführungszeichen) und Formelschutz
    safe = mv.client.get(f"{MEMBERS}/export/wiso", params={"scope": "all"}).content.decode("utf-8-sig")
    assert '"KGV ""Gartenfreude"""' in safe and '"\'=1+1"' in safe

    again = _upload(mv, data, "export.csv", encoding="cp1252")
    assert again["counts"]["unchanged"] == 10


def test_upload_rejects_unreadable_file_with_line(mv):  # noqa: ANN001
    data = _csv(_row(dbindex="1", art="M", nachnamefirma="Müller")).decode().encode("cp1252")
    r = mv.client.post(API, files={"file": ("x.csv", data, "text/csv")})
    assert r.status_code == 400 and "Windows-1252" in r.json()["message"]
    batch = _upload(mv, data, encoding="cp1252")
    assert batch["encoding"] == "cp1252"


def test_row_errors_and_warnings_are_reported(mv):  # noqa: ANN001
    data = _csv(
        _row(dbindex="1", art="Mitglied", nachnamefirma="Gut", geburtstag="01.01.1990"),
        _row(dbindex="2", art="Mitglied", nachnamefirma="Datum", eintrittsdatum="2020-01-01"),
        _row(dbindex="3", art="Mitglied", nachnamefirma=""),
        _row(
            dbindex="4",
            art="Mitglied",
            nachnamefirma="Rückwärts",
            eintrittsdatum="01.01.2020",
            austrittsdatum="01.01.2019",
        ),
        _row(dbindex="1", art="Mitglied", nachnamefirma="Doppelt"),
        _row(dbindex="6", art="Mitglied", nachnamefirma="Mail", email="keine-adresse"),
        _row(dbindex="7", art="Mitglied", nachnamefirma="X" * 501),
    )
    batch = _analyze(mv, _upload(mv, data))
    rows = {r["line"]: r for r in _rows(mv, batch)}
    assert rows[2]["action"] == "error"  # DBINDEX 1 doppelt → beide Zeilen
    assert rows[6]["action"] == "error"
    assert rows[3]["action"] == "error" and rows[3]["messages"][0]["column"] == "EINTRITTSDATUM"
    assert rows[4]["action"] == "error"
    assert rows[5]["action"] == "error" and any("Austritt" in m["message"] for m in rows[5]["messages"])
    assert rows[7]["action"] == "create"
    assert any(m["severity"] == "warning" and m["column"] == "EMAIL" for m in rows[7]["messages"])
    assert rows[8]["action"] == "error"
    report = mv.client.get(f"{API}/{batch['id']}/report.csv", params={"problems_only": True})
    assert report.status_code == 200
    text = report.content.decode("utf-8-sig")
    assert '"Zeile";"DBINDEX"' in text and "fehlerhaft" in text and "Rückwärts" in text
    # Übernahme übernimmt nur fehlerfreie Zeilen
    batch = _apply(mv, batch)
    assert batch["counts"]["create"] == 1 and batch["counts"]["error"] == 6


def test_wrong_field_count_and_missing_columns(mv):  # noqa: ANN001
    header = ";".join(f'"{c}"' for c in WISO_COLUMNS if c != "WEBSEITE") + ';"EXTRA"'
    good = ";".join(['"9"', '"Mitglied"', '""', '""', '""', '"Kurz"'] + ['""'] * 49)
    bad = '"10";"Mitglied";"zu wenige"'
    data = ("\r\n".join([header, good, bad]) + "\r\n").encode()
    batch = _analyze(mv, _upload(mv, data))
    issues = {(i["column"], i["severity"]) for i in batch["file_issues"]}
    assert ("WEBSEITE", "warning") in issues and ("EXTRA", "warning") in issues
    rows = {r["line"]: r for r in _rows(mv, batch)}
    assert rows[2]["action"] == "create" and rows[3]["action"] == "error"


def test_modes_for_existing_records(db, mv):  # noqa: ANN001
    first = _csv(_row(dbindex="77", art="Mitglied", nummer="77", nachnamefirma="Alt", ort="Altdorf"))
    _apply(mv, _analyze(mv, _upload(mv, first)))
    changed = _csv(_row(dbindex="77", art="Mitglied", nummer="77", nachnamefirma="Alt", ort="Neudorf"))

    review = _analyze(mv, _upload(mv, changed), mode="review")
    [row] = _rows(mv, review)
    assert row["action"] == "review" and row["changes"] == ["ORT"]
    mv.client.post(f"{API}/{review['id']}/discard", json={"version": review["version"]})

    skip = _apply(mv, _analyze(mv, _upload(mv, changed), mode="skip"))
    assert skip["counts"]["skip"] == 1
    assert db.execute(select(Contact.city)).scalar_one() == "Altdorf"

    update = _apply(mv, _analyze(mv, _upload(mv, changed), mode="update"))
    assert update["counts"]["update"] == 1
    db.expire_all()
    assert db.execute(select(Contact.city)).scalar_one() == "Neudorf"
    assert _count(db) == 1
    contact_id = db.execute(select(Contact.id)).scalar_one()
    history = mv.client.get(f"{MEMBERS}/{contact_id}/history").json()
    assert all(h["from_import"] for h in history)


def test_number_match_requires_confirmation_and_hints_never_merge(db, mv):  # noqa: ANN001
    r = mv.client.post(
        MEMBERS,
        json={
            "last_name": "Handlich",
            "first_name": "Hanna",
            "number": "500",
            "email": "hanna@example.org",
            "birth_date": "1985-05-05",
            "entry_date": "2019-01-01",
        },
    )
    assert r.status_code == 201
    data = _csv(
        _row(dbindex="9001", art="Mitglied", nummer="500", nachnamefirma="Handlich", vorname="Hanna"),
        _row(
            dbindex="9002",
            art="Mitglied",
            nummer="501",
            nachnamefirma="Handlich",
            vorname="Hanna",
            geburtstag="05.05.1985",
            email="HANNA@example.org",
        ),
    )
    batch = _analyze(mv, _upload(mv, data))
    rows = _rows(mv, batch)
    assert rows[0]["action"] == "review" and "bestätigen" in rows[0]["messages"][0]["message"]
    assert rows[1]["action"] == "create"
    hints = [m for m in rows[1]["messages"] if m["severity"] == "warning"]
    assert len(hints) == 2 and all("nicht zusammengeführt" in m["message"] for m in hints)
    batch = _analyze(mv, batch, confirm=True, mode="update")
    rows = _rows(mv, batch)
    assert rows[0]["action"] == "update" and rows[0]["contact_id"] == r.json()["id"]
    _apply(mv, batch)
    assert _count(db) == 2  # Hinweiszeile wurde neu angelegt, nicht zusammengeführt
    detail = mv.client.get(f"{MEMBERS}/{r.json()['id']}").json()
    assert detail["external_ids"] == [{"source": "wiso", "external_id": "9001"}]


def test_number_of_other_wiso_contact_is_an_error(mv):  # noqa: ANN001
    _apply(mv, _analyze(mv, _upload(mv, _csv(_row(dbindex="1", art="Mitglied", nummer="10", nachnamefirma="A")))))
    data = _csv(_row(dbindex="2", art="Mitglied", nummer="10", nachnamefirma="B"))
    batch = _analyze(mv, _upload(mv, data), confirm=True, mode="update")
    [row] = _rows(mv, batch)
    assert row["action"] == "error"


def test_apply_refuses_when_data_changed_since_dry_run(mv):  # noqa: ANN001
    data = _csv(_row(dbindex="5", art="Mitglied", nummer="5", nachnamefirma="Fünf"))
    batch = _analyze(mv, _upload(mv, data))
    # zwischenzeitlich legt jemand die Nummer 5 an
    assert mv.client.post(MEMBERS, json={"last_name": "Zuvor", "number": "5"}).status_code == 201
    r = mv.client.post(
        f"{API}/{batch['id']}/apply", json={"version": batch["version"], "analysis_hash": batch["analysis_hash"]}
    )
    assert r.status_code == 409
    fresh = mv.client.get(f"{API}/{batch['id']}").json()
    assert fresh["status"] == "analyzed" and fresh["counts"]["review"] == 1  # Probelauf wurde aktualisiert


def test_auto_number_for_new_members_without_number(db, mv, admin):  # noqa: ANN001
    rng = admin.client.get("/api/internal/v1/admin/association").json()["number_range"]
    admin.client.put(
        "/api/internal/v1/admin/association/number-range",
        json={"version": rng["version"], "auto": True, "prefix": "", "next": 100, "width": 0},
    )
    data = _csv(
        _row(dbindex="1", art="Mitglied", nachnamefirma="Ohne"),
        _row(dbindex="2", art="Firma", nachnamefirma="Firma ohne"),
    )
    _apply(mv, _analyze(mv, _upload(mv, data)))
    numbers = dict(db.execute(select(Contact.last_name, Contact.number)).all())
    assert numbers == {"Ohne": "100", "Firma ohne": None}


def test_archived_target_is_not_changed(db, mv):  # noqa: ANN001
    data = _csv(_row(dbindex="1", art="Mitglied", nummer="1", nachnamefirma="Archiv"))
    _apply(mv, _analyze(mv, _upload(mv, data)))
    c = mv.client.get(MEMBERS).json()["items"][0]
    detail = mv.client.get(f"{MEMBERS}/{c['id']}").json()
    mv.client.post(f"{MEMBERS}/{c['id']}/archive", json={"version": detail["version"], "reason": "Test"})
    changed = _csv(_row(dbindex="1", art="Mitglied", nummer="1", nachnamefirma="Archiv", ort="Neu"))
    batch = _analyze(mv, _upload(mv, changed), mode="update")
    [row] = _rows(mv, batch)
    assert row["action"] == "review"


def test_discard_removes_source_and_rows_and_delete_source_after_apply(db, mv):  # noqa: ANN001
    from app.models import ImportBatch, ImportRow

    batch = _upload(mv, _csv(_row(dbindex="1", art="Mitglied", nachnamefirma="Weg")))
    r = mv.client.post(f"{API}/{batch['id']}/discard", json={"version": batch["version"]})
    assert r.status_code == 200 and r.json()["status"] == "discarded" and r.json()["source_available"] is False
    assert db.execute(select(func.count()).select_from(ImportRow)).scalar_one() == 0
    applied = _apply(mv, _analyze(mv, _upload(mv, _csv(_row(dbindex="1", art="Mitglied", nachnamefirma="Da")))))
    r = mv.client.post(f"{API}/{applied['id']}/delete-source", json={"version": applied["version"]})
    assert r.status_code == 200 and r.json()["source_available"] is False
    assert db.get(ImportBatch, applied["id"]).source_data is None
    assert mv.client.get(f"{API}/{applied['id']}/report.csv").status_code == 200  # Bericht bleibt


def test_import_requires_import_right(db, client_factory, mv):  # noqa: ANN001
    from tests.conftest import make_role

    batch = _upload(mv, _csv(_row(dbindex="1", art="Mitglied", nachnamefirma="X")))
    make_role(db, "lesen", ["members.read", "members.write"])
    make_user(db, "ohne.import", roles=["lesen"])
    s = login(client_factory(), "ohne.import")
    assert s.client.get(f"{API}/{batch['id']}").status_code == 403
    assert s.client.post(API, files={"file": ("x.csv", b"x", "text/csv")}).status_code == 403


def test_roundtrip_reflects_changes_made_in_the_application(mv):  # noqa: ANN001
    """Nach einer Änderung in der Anwendung exportiert der Rundlauf den neuen Wert, die übrigen Originalwerte
    unverändert."""
    data = _csv(
        _row(
            dbindex="3",
            art="Mitglied",
            nummer="3",
            nachnamefirma="Rund",
            ort="Alt",
            plz="01099",
            eintrittsdatum="01.04.2011",
            individuell7="  Leerzeichen  ",
        )
    )
    _apply(mv, _analyze(mv, _upload(mv, data)))
    item = mv.client.get(MEMBERS).json()["items"][0]
    detail = mv.client.get(f"{MEMBERS}/{item['id']}").json()
    body = {
        k: detail[k] for k in ("kind", "is_member", "number", "last_name", "postal_code", "entry_date", "custom_values")
    }
    body.update(version=detail["version"], city="Neu")
    assert mv.client.put(f"{MEMBERS}/{item['id']}", json=body).status_code == 200
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw"}).content
    expected = _csv(
        _row(
            dbindex="3",
            art="Mitglied",
            nummer="3",
            nachnamefirma="Rund",
            ort="Neu",
            plz="01099",
            eintrittsdatum="01.04.2011",
            individuell7="  Leerzeichen  ",
        )
    )
    assert raw == b"\xef\xbb\xbf" + expected


def test_unknown_marital_status_and_reversed_active_dates_are_kept_with_warning(db, mv):  # noqa: ANN001
    """FAMILIENSTATUS 0–4 (Angabe des Vereins); unbekannte Werte und AKTIVBIS vor AKTIVVON werden gemeldet,
    aber unverändert übernommen (keine stillen Konvertierungen, V-I-03)."""
    data = _csv(
        _row(dbindex="1", art="1", nummer="10.001", nachnamefirma="Bekannt", familienstatus="4"),
        _row(dbindex="2", art="1", nummer="10.002", nachnamefirma="Unbekannt", familienstatus="7"),
        _row(
            dbindex="3",
            art="1",
            nummer="10.003",
            nachnamefirma="Rückwärts",
            aktivvon="01.02.2026",
            aktivbis="01.01.2026",
        ),
    )
    batch = _upload(mv, data)
    assert batch["counts"]["create"] == 3  # ART 0/1 sind vorbelegt
    rows = {r["line"]: r for r in _rows(mv, batch)}
    assert rows[2]["messages"] == []
    assert [m["column"] for m in rows[3]["messages"]] == ["FAMILIENSTATUS"]
    assert [m["column"] for m in rows[4]["messages"]] == ["AKTIVBIS"]
    _apply(mv, batch)
    statuses = dict(db.execute(select(Contact.last_name, Contact.marital_status)).all())
    assert statuses == {"Bekannt": "4", "Unbekannt": "7", "Rückwärts": None}


def test_saved_art_mapping_overrides_default(mv):  # noqa: ANN001
    data = _csv(_row(dbindex="1", art="0", nachnamefirma="Förderverein"))
    batch = _upload(mv, data)
    custom = {"0": {"is_member": False, "kind": "organization"}}
    _apply(mv, _analyze(mv, batch, mapping=custom))
    again = _upload(
        mv, _csv(_row(dbindex="2", art="0", nachnamefirma="Anderer"), _row(dbindex="3", art="1", nachnamefirma="P"))
    )
    assert again["art_mapping"] == custom | {"1": {"is_member": True, "kind": "person"}}


def test_app_custom_value_wins_over_source_in_raw_export(db, mv, admin):  # noqa: ANN001
    """Nicht übernommene INDIVIDUELL-Werte bleiben im Rückexport, bis der Verein ein eigenes Zusatzfeld pflegt."""
    data = _csv(_row(dbindex="1", art="1", nummer="10.001", nachnamefirma="Quelle", individuell2="aus WISO"))
    _apply(mv, _upload(mv, data))
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all"})
    assert raw.content.decode("utf-8-sig") == data.decode("utf-8")
    r = admin.client.put(
        "/api/internal/v1/admin/association/custom-fields/2",
        json={
            "version": 0,
            "label": "Schlüssel",
            "field_type": "text",
            "required": False,
            "choices": [],
            "active": True,
        },
    )
    assert r.status_code == 200, r.text
    [m] = mv.client.get(MEMBERS, params={"scope": "all"}).json()["items"]
    detail = mv.client.get(f"{MEMBERS}/{m['id']}").json()
    body = {k: detail[k] for k in ("kind", "is_member", "last_name", "number", "notes")}
    r = mv.client.put(
        f"{MEMBERS}/{m['id']}", json=body | {"version": detail["version"], "custom_values": {"2": "Nr. 5"}}
    )
    assert r.status_code == 200, r.text
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all"}).content.decode("utf-8-sig")
    assert '"Nr. 5"' in raw and "aus WISO" not in raw


def test_sources_expire_after_90_days(db, mv):  # noqa: ANN001
    """OE-17: Originaldateien werden 90 Tage nach dem Hochladen gelöscht; Bericht und Daten bleiben."""
    from datetime import timedelta

    from app.core.time import utcnow
    from app.models import AuditEntry, ImportBatch, ImportRow
    from app.services.member_import import expire_sources

    applied = _apply(mv, _analyze(mv, _upload(mv, _csv(_row(dbindex="1", art="Mitglied", nachnamefirma="Alt")))))
    pending = _analyze(mv, _upload(mv, _csv(_row(dbindex="2", art="Mitglied", nachnamefirma="Offen"))))
    fresh = _upload(mv, _csv(_row(dbindex="3", art="Mitglied", nachnamefirma="Neu")))
    detail = mv.client.get(f"{API}/{fresh['id']}").json()
    assert detail["source_expires_at"] is not None

    old = utcnow() - timedelta(days=91)
    db.execute(
        ImportBatch.__table__.update().where(ImportBatch.id.in_([applied["id"], pending["id"]])).values(created_at=old)
    )
    db.commit()
    assert expire_sources(db, utcnow() - timedelta(days=2)) == {"source_deleted": 0, "discarded": 0}
    result = expire_sources(db)
    db.commit()
    assert result == {"source_deleted": 1, "discarded": 1}
    db.expire_all()
    a = db.get(ImportBatch, applied["id"])
    p = db.get(ImportBatch, pending["id"])
    f = db.get(ImportBatch, fresh["id"])
    assert a.source_data is None and a.status == "applied"
    assert p.source_data is None and p.status == "discarded"
    assert f.source_data is not None
    assert db.execute(select(func.count()).select_from(ImportRow).where(ImportRow.batch_id == p.id)).scalar_one() == 0
    assert db.execute(select(func.count()).select_from(ImportRow).where(ImportRow.batch_id == a.id)).scalar_one() > 0
    assert mv.client.get(f"{API}/{applied['id']}/report.csv").status_code == 200  # Bericht bleibt
    assert mv.client.get(f"{API}/{applied['id']}").json()["source_expires_at"] is None
    actions = set(db.execute(select(AuditEntry.action).where(AuditEntry.actor_user_id.is_(None))).scalars())
    assert {"members.import.expired", "members.import.source_deleted"} <= actions
    assert expire_sources(db) == {"source_deleted": 0, "discarded": 0}  # wiederholbar


@pytest.mark.parametrize("final_newline", [True, False])
def test_raw_export_keeps_line_ending_and_end_of_file_of_source(mv, final_newline):  # noqa: ANN001
    """Rundlauf Byte für Byte auch bei LF-Zeilenenden und mit oder ohne Zeilenende nach der letzten Zeile."""
    data = FIXTURE.with_name("mitglieder_wiso_schreibweise.csv").read_bytes().replace(b"\r\n", b"\n")
    if not final_newline:
        data = data.rstrip(b"\n")
    batch = _upload(mv, data, "export.csv", encoding="cp1252")
    assert batch["counts"]["error"] == 0
    _apply(mv, batch)
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all", "encoding": "cp1252"})
    assert raw.status_code == 200 and raw.content == data
    # Der Export für Tabellenprogramme bleibt bei CRLF mit Zeilenende am Schluss
    safe = mv.client.get(f"{MEMBERS}/export/wiso", params={"scope": "all"}).content
    assert safe.endswith(b"\r\n")


def test_raw_export_of_entries_imported_before_0_3_6_uses_stored_batch(db, mv):  # noqa: ANN001
    """Einträge aus Importen vor 0.3.6 haben Zeilen- und Dateiende nicht in den Originalwerten: Der Export
    nimmt beides aus dem gespeicherten Import, solange dessen Originaldatei vorliegt."""
    from app.models import ExternalIdentity
    from app.services.member_export import FINAL_NEWLINE_KEY, LINE_ENDING_KEY

    data = FIXTURE.with_name("mitglieder_wiso_schreibweise.csv").read_bytes().replace(b"\r\n", b"\n").rstrip(b"\n")
    _apply(mv, _upload(mv, data, "export.csv", encoding="cp1252"))
    for ident in db.execute(select(ExternalIdentity)).scalars():
        ident.source_values = {
            k: v for k, v in ident.source_values.items() if k not in (LINE_ENDING_KEY, FINAL_NEWLINE_KEY)
        }
    db.commit()
    raw = mv.client.get(f"{MEMBERS}/export/wiso", params={"mode": "raw", "scope": "all", "encoding": "cp1252"})
    assert raw.content == data
