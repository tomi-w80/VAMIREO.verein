"""Import „Mitgliederliste“ (CSV, 0.3.7): Probelauf, Funktionen, IBAN, Spende als zzgl. Betrag, Wiederholung.

Grundlage ist die künstliche Datei tests/fixtures/mitgliederliste/mitgliederliste_fiktiv.csv mit frei erfundenen
Werten (V-X-04).
"""

from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import ExternalIdentity, ImportBatch, ImportRow
from tests.conftest import login, make_user

API = "/api/internal/v1/member-imports"
MEMBERS = "/api/internal/v1/members"
CONTRIB = "/api/internal/v1/contributions"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "mitgliederliste" / "mitgliederliste_fiktiv.csv"
HEADER = (
    "Mitgliedsnummer;Anrede;Name;Vorname;Straße;PLZ;Ort;Ortsteil;Telefon;E-Mail;Geb.Datum;Kategorie;"
    "Beginn der Mitgliedschaft;Ende der Mitgliedschaft;IBAN;Spende"
)


@pytest.fixture
def mv(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.liste", roles=["member_management", "contribution_management"])
    return login(client_factory(), "mv.liste")


def _upload(s, data: bytes, **form: str):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(API, files={"file": ("liste.csv", data, "text/csv")}, data={"profile": "member_list", **form})
    assert r.status_code == 201, r.text
    return r.json()


def _analyze(s, batch, mode="update", confirm=False, **options):  # noqa: ANN001, ANN003, ANN202
    opts = {"category_mapping": batch["options"]["category_mapping"]} | options
    body = {"version": batch["version"], "mode": mode, "confirm_number_matches": confirm, "options": opts}
    r = s.client.post(f"{API}/{batch['id']}/analyze", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _apply(s, batch):  # noqa: ANN001, ANN202
    r = s.client.post(f"{API}/{batch['id']}/apply", json={"version": batch["version"],
                                                          "analysis_hash": batch["analysis_hash"]})  # fmt: skip
    assert r.status_code == 200, r.text
    return r.json()


def _rows(s, batch) -> dict[int, dict]:  # noqa: ANN001
    return {r["line"]: r for r in s.client.get(f"{API}/{batch['id']}/rows?page_size=500").json()["items"]}


def _find(s, number: str) -> dict:  # noqa: ANN001
    items = s.client.get(MEMBERS, params={"q": number, "scope": "all"}).json()["items"]
    assert len(items) == 1, items
    return s.client.get(f"{MEMBERS}/{items[0]['id']}").json()


def test_dry_run_reads_fixture_without_changing_data(db, mv):  # noqa: ANN001
    batch = _upload(mv, FIXTURE.read_bytes())
    assert batch["profile"] == "member_list" and batch["profile_name"] == "Mitgliederliste (CSV)"
    assert batch["art_values"] == {"Vorstand": 1, "Mitglied": 4, "Ehrenmitglied": 1, "Fördermitglied": 1}
    assert batch["options"]["category_mapping"]["Vorstand"] == {"action": "create", "function_id": None}
    rows = _rows(mv, batch)
    assert rows[5]["action"] == "error" and rows[5]["messages"][0]["column"] == "Geb.Datum"
    # Ungültige IBAN: Hinweis, übrige Angaben werden übernommen
    assert rows[6]["action"] == "create"
    assert any(m["column"] == "IBAN" and m["severity"] == "warning" for m in rows[6]["messages"])
    # Ohne Mitgliedsnummer: Hinweis auf erneute Anlage bei Wiederholung
    assert any(m["column"] == "Mitgliedsnummer" for m in rows[7]["messages"])
    # IBAN nie im Klartext gespeichert: Vorschau maskiert, Datei verschlüsselt
    assert rows[2]["values"]["IBAN"] == "DE89 … 3000"
    stored = db.execute(select(ImportBatch).where(ImportBatch.profile == "member_list")).scalar_one()
    assert b"Beispiel" not in stored.source_data and b"DE89" not in stored.source_data
    for r in db.execute(select(ImportRow)).scalars():
        assert "0532013000" not in str(r.values)
    # Spende ohne Tarif: Hinweis in der Datei, keine Daten geändert
    assert any(i["column"] == "Spende" for i in batch["file_issues"])
    assert mv.client.get(MEMBERS, params={"scope": "all"}).json()["total"] == 0


def test_apply_creates_members_functions_bank_and_contribution(db, mv):  # noqa: ANN001
    pool = mv.client.post(f"{CONTRIB}/types", json={"name": "Normaltarif", "amount": "40.00",
                          "valid_from": "2020-01-01", "default_interval": "yearly"}).json()  # fmt: skip
    batch = _upload(mv, FIXTURE.read_bytes())
    mapping = dict(batch["options"]["category_mapping"]) | {"Fördermitglied": {"action": "ignore"}}
    batch = _analyze(
        mv, batch, category_mapping=mapping, contribution_type_id=pool["id"], next_invoice_date="2027-01-01"
    )
    assert batch["counts"]["create"] == 5 and batch["counts"]["error"] == 1
    assert not [i for i in batch["file_issues"] if i["severity"] == "error"]
    done = _apply(mv, batch)
    assert done["status"] == "applied"

    berta = _find(mv, "T100001")
    assert (berta["postal_code"], berta["district"], berta["kind"], berta["is_member"]) == (
        "01234", "OT Probedorf", "person", True,
    )  # fmt: skip
    assert berta["birth_date"] == "1980-02-07" and berta["entry_date"] == "2015-04-01"
    assert [e["source"] for e in berta["external_ids"]] == ["mitgliederliste"]
    functions = mv.client.get(f"{MEMBERS}/{berta['id']}/functions").json()
    assert sorted(f["name"] for f in functions) == ["Mitglied", "Vorstand"]
    accounts = mv.client.get(f"{MEMBERS}/{berta['id']}/bank-accounts").json()
    assert [a["iban_masked"] for a in accounts] == ["DE89 … 3000"]
    assignments = mv.client.get(f"{CONTRIB}/members/{berta['id']}").json()["items"]
    assert len(assignments) == 1
    a = assignments[0]
    assert (a["additional_amount"], a["valid_from"], a["next_invoice_date"]) == ("5.00", "2015-04-01", "2027-01-01")

    max_ = _find(mv, "T100002")
    assert max_["birth_date"] == "1975-03-01"
    assert mv.client.get(f"{CONTRIB}/members/{max_['id']}").json()["items"][0]["additional_amount"] == "0.00"
    # Beendete Mitgliedschaft: keine Beitragszuordnung, Bankverbindung schon
    erika = _find(mv, "T100003")
    assert erika["exit_date"] == "2023-12-31"
    assert mv.client.get(f"{CONTRIB}/members/{erika['id']}").json()["items"] == []
    assert len(mv.client.get(f"{MEMBERS}/{erika['id']}/bank-accounts").json()) == 1
    # Ungültige IBAN: Mitglied ja, Bankverbindung nein
    zach = _find(mv, "T100005")
    assert mv.client.get(f"{MEMBERS}/{zach['id']}/bank-accounts").json() == []
    # Organisation ohne Nummer, Kategorie ignoriert
    org = _find(mv, "Beispiel GmbH")
    assert org["kind"] == "organization" and mv.client.get(f"{MEMBERS}/{org['id']}/functions").json() == []
    # Funktionen wurden einmal angelegt
    names = [f["name"] for f in mv.client.get("/api/internal/v1/member-functions").json()]
    assert sorted(names) == ["Ehrenmitglied", "Mitglied", "Vorstand"]
    # Quellkennung ohne IBAN im Klartext
    for ident in db.execute(select(ExternalIdentity)).scalars():
        assert "0532013000" not in str(ident.source_values)


def test_reimport_is_unchanged_and_changes_are_detected(mv):  # noqa: ANN001
    data = FIXTURE.read_bytes()
    first = _upload(mv, data)
    _apply(mv, _analyze(mv, first))
    again = _analyze(mv, _upload(mv, data))
    assert again["counts"]["create"] == 1  # nur die Zeile ohne Mitgliedsnummer
    assert again["counts"]["unchanged"] == 4 and again["counts"]["update"] == 0
    # Geänderte Anschrift und neue Funktion werden erkannt, bestehende Funktionen nicht verdoppelt
    changed = (
        data.decode("utf-8-sig")
        .replace("Am Testweg 3", "Am Testweg 4")
        .replace("Vorstand, Mitglied", "Vorstand, Mitglied, Kassenwart")
    )
    batch = _upload(mv, changed.encode("utf-8-sig"))
    batch = _analyze(mv, batch)
    rows = _rows(mv, batch)
    assert rows[2]["action"] == "update" and rows[2]["changes"] == ["Straße", "Kategorie"]
    _apply(mv, batch)
    berta = _find(mv, "T100001")
    assert berta["street"] == "Am Testweg 4"
    functions = mv.client.get(f"{MEMBERS}/{berta['id']}/functions").json()
    assert sorted(f["name"] for f in functions) == ["Kassenwart", "Mitglied", "Vorstand"]


def test_existing_number_needs_confirmation(mv):  # noqa: ANN001
    r = mv.client.post(MEMBERS, json={"kind": "person", "last_name": "Vorhanden", "number": "T200001"})
    assert r.status_code == 201
    data = f"{HEADER}\r\nT200001;;Vorhanden;Vera;Neuer Weg 1;04444;Teststadt;;;;;;;;;\r\n".encode()
    batch = _upload(mv, data)
    assert _rows(mv, batch)[2]["action"] == "review"
    confirmed = _analyze(mv, batch, confirm=True)
    row = _rows(mv, confirmed)[2]
    assert row["action"] == "update" and "Vorname" in row["changes"]


def test_unknown_header_is_rejected_and_wiso_profile_unchanged(mv):  # noqa: ANN001
    r = mv.client.post(API, files={"file": ("x.csv", b"Nummer;Nachname\r\n1;Test\r\n", "text/csv")},
                       data={"profile": "member_list"})  # fmt: skip
    assert r.status_code == 400 and "Name" in r.json()["message"]
    assert mv.client.post(API, files={"file": ("x.csv", b"a", "text/csv")},
                          data={"profile": "unbekannt"}).status_code == 400  # fmt: skip


def test_import_side_effects_need_their_own_rights(db, client_factory):  # noqa: ANN001
    """members.import allein genügt nicht, um IBAN, neue Funktionen oder Beitragszuordnungen anzulegen."""
    from tests.conftest import make_role

    make_role(db, "nur_import", ["members.read", "members.write", "members.import"])
    make_user(db, "nur.import", roles=["nur_import"])
    s = login(client_factory(), "nur.import")
    batch = _analyze(s, _upload(s, FIXTURE.read_bytes()))
    assert sorted(batch["missing_permissions"]) == [
        "„Bankverbindungen pflegen“ (IBAN übernehmen)",
        "„Funktionen pflegen“ (neue Funktionen anlegen)",
    ]
    r = s.client.post(f"{API}/{batch['id']}/apply", json={"version": batch["version"],
                                                         "analysis_hash": batch["analysis_hash"]})  # fmt: skip
    assert r.status_code == 403 and "Bankverbindungen pflegen" in r.json()["message"]
    assert s.client.get(MEMBERS, params={"scope": "all"}).json()["total"] == 0
    # Ohne IBAN-Spalte und mit ignorierten Kategorien reicht members.import
    text = FIXTURE.read_bytes().decode("utf-8-sig").splitlines()
    stripped = "\r\n".join(";".join(line.split(";")[:14]) for line in text) + "\r\n"
    batch = _upload(s, stripped.encode("utf-8"))
    ignore = {name: {"action": "ignore"} for name in batch["art_values"]}
    batch = _analyze(s, batch, category_mapping=ignore)
    assert batch["missing_permissions"] == []
    assert _apply(s, batch)["status"] == "applied"
