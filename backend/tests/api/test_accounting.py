"""Klassifikation und Buchungen mit Teilpositionen (Phase 0.5.0, docs/KONZEPT_PHASE_0.5.md, AT-07, AT-11).

Ausschließlich erfundene Gegenparteien; Umsätze entstehen hier nur als Kassenbuchungen (V-X-04).
"""

import pytest
from sqlalchemy import select

from app.models import AuditEntry, ClassNameHistory
from tests.conftest import login, make_role, make_user

ACC = "/api/internal/v1/accounting"
FIN = "/api/internal/v1/finance"


@pytest.fixture
def bookkeeper(db, client_factory):  # noqa: ANN001, ANN201
    """Buchhaltung und Finanzen: legt Kassenbuchungen an und ordnet sie zu."""
    make_user(db, "buch.test", roles=["accounting", "finance"], first_name="Berta")
    return login(client_factory(), "buch.test")


@pytest.fixture
def seeded(bookkeeper):  # noqa: ANN001, ANN201
    r = bookkeeper.client.post(f"{ACC}/classification/seed")
    assert r.status_code == 200, r.text
    return _tree(bookkeeper)


def _tree(s):  # noqa: ANN001, ANN202
    r = s.client.get(f"{ACC}/classification")
    assert r.status_code == 200, r.text
    return r.json()


def _type(tree, code: str):  # noqa: ANN001, ANN202
    for c in tree["categories"]:
        for t in c["types"]:
            if t["code"] == code:
                return c, t
    raise AssertionError(code)


def _cash_entry(s, amount: str, purpose: str = "Telefonrechnung Dezember"):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts",
        json={"kind": "cash", "name": f"Kasse {amount}", "opening_balance": "500.00", "opening_date": "2026-01-01"},
    )
    assert r.status_code == 201, r.text
    acc = r.json()
    r = s.client.post(
        f"{FIN}/accounts/{acc['id']}/cash-entries",
        json={
            "booking_date": "2026-12-15",
            "amount": amount,
            "purpose": purpose,
            "counterparty_name": "Fern Telefon AG",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _purpose(s, type_id: str, code: str, name: str, project_id: str | None = None):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{ACC}/purposes", json={"type_id": type_id, "code": code, "name": name, "project_id": project_id}
    )
    assert r.status_code == 201, r.text
    for c in r.json()["categories"]:
        for t in c["types"]:
            for p in t["purposes"]:
                if t["id"] == type_id and p["code"] == code:
                    return p
    raise AssertionError(code)


def _split(cat, typ, pur, amount: str, **extra):  # noqa: ANN001, ANN003, ANN202
    return {"amount": amount, "category_id": cat["id"], "type_id": typ["id"], "purpose_id": pur["id"], **extra}


def _save(s, tx, splits, version=None, text=None):  # noqa: ANN001, ANN202
    return s.client.put(f"{ACC}/bookings/{tx['id']}", json={"splits": splits, "version": version, "booking_text": text})


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights(db, admin, client_factory):  # noqa: ANN001
    """Administration und Finanzen ohne Buchhaltung sehen nichts; Lesen erlaubt kein Ändern."""
    make_user(db, "kasse.nur", roles=["finance"])
    make_role(db, "acc_read", ["accounting.read"])
    make_user(db, "pruef.test", roles=["acc_read"])
    fin = login(client_factory(), "kasse.nur")
    reader = login(client_factory(), "pruef.test")
    for s in (admin, fin):
        assert s.client.get(f"{ACC}/classification").status_code == 403
        assert s.client.get(f"{ACC}/bookings").status_code == 403
    assert reader.client.get(f"{ACC}/classification").status_code == 200
    assert reader.client.get(f"{ACC}/bookings").status_code == 200
    assert reader.client.post(f"{ACC}/classification/seed").status_code == 403
    assert reader.client.post(f"{ACC}/projects", json={"code": "P1", "name": "Sommerfest"}).status_code == 403


# ---------------------------------------------------------------------------------------- Vorschlagsliste


def test_seed_proposal_once(bookkeeper, seeded, db):  # noqa: ANN001
    assert seeded["can_seed"] is False
    assert len(seeded["categories"]) == 14
    _, typ = _type(seeded, "A10.03")
    assert typ["name"] == "Telefon/Internet" and typ["direction"] == "expense"
    assert [p["name"] for p in typ["purposes"]] == ["Allgemein"]
    _, inc = _type(seeded, "E50.01")
    assert inc["default_sphere"] == "vermoegen"
    assert bookkeeper.client.post(f"{ACC}/classification/seed").status_code == 400
    assert db.scalar(select(AuditEntry.id).where(AuditEntry.action == "accounting.proposal.seeded"))


# ------------------------------------------------------------------------------- Aufteilung (AT-07)


def test_at07_split_telekom(bookkeeper, seeded):  # noqa: ANN001
    """120 € Telefon → 50 € Verwaltung, 40 € Projekt A, 30 € Projekt B; 119,99 € bleibt „teilweise“."""
    s = bookkeeper
    cat, typ = _type(seeded, "A10.03")
    general = typ["purposes"][0]
    r = s.client.post(f"{ACC}/projects", json={"code": "PA", "name": "Projekt A"})
    pa = next(p for p in r.json()["projects"] if p["code"] == "PA")
    r = s.client.post(f"{ACC}/projects", json={"code": "PB", "name": "Projekt B"})
    pb = next(p for p in r.json()["projects"] if p["code"] == "PB")
    pur_a = _purpose(s, typ["id"], "PA", "Projekt A", pa["id"])
    pur_b = _purpose(s, typ["id"], "PB", "Projekt B", pb["id"])
    tx = _cash_entry(s, "-120.00")

    r = _save(s, tx, [_split(cat, typ, general, "-50.00"), _split(cat, typ, pur_a, "-40.00")])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "partial" and d["remaining"] == "-30.00"
    # Projekt wird aus der Verwendung übernommen
    assert d["splits"][1]["project_id"] == pa["id"]

    r = _save(
        s,
        tx,
        [
            _split(cat, typ, general, "-50.00"),
            _split(cat, typ, pur_a, "-40.00"),
            _split(cat, typ, pur_b, "-29.99"),
        ],
        version=d["version"],
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "partial" and d["remaining"] == "-0.01"

    splits = [_split(cat, typ, general, "-50.00"), _split(cat, typ, pur_a, "-40.00"), _split(cat, typ, pur_b, "-30.00")]
    assert _save(s, tx, splits, version=d["version"] - 1).status_code == 409
    r = _save(s, tx, splits, version=d["version"], text="Telefon Dezember")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "complete" and d["remaining"] == "0.00" and d["booking_text"] == "Telefon Dezember"

    over = [*splits, _split(cat, typ, general, "-0.01")]
    r = _save(s, tx, over, version=d["version"])
    assert r.status_code == 400 and "übersteigen" in r.json()["message"]

    lst = s.client.get(f"{ACC}/bookings", params={"status": "complete"}).json()
    assert [i["transaction_id"] for i in lst["items"]] == [tx["id"]]
    assert lst["counts"]["complete"] == 1


# ----------------------------------------------------------------------------- Ungültige Kombinationen (AT-11)


def test_at11_invalid_combinations(bookkeeper, seeded):  # noqa: ANN001
    s = bookkeeper
    cat_tel, typ_tel = _type(seeded, "A10.03")
    cat_bank, typ_bank = _type(seeded, "A20.01")
    cat_inc, typ_inc = _type(seeded, "E10.01")
    tx = _cash_entry(s, "-20.00")
    cases = [
        _split(cat_bank, typ_tel, typ_tel["purposes"][0], "-20.00"),  # Art nicht in Kategorie
        _split(cat_tel, typ_tel, typ_bank["purposes"][0], "-20.00"),  # Verwendung einer anderen Art
        _split(cat_inc, typ_inc, typ_inc["purposes"][0], "-20.00"),  # Einnahmeart auf Ausgabe
        _split(cat_tel, typ_tel, typ_tel["purposes"][0], "20.00"),  # falsches Vorzeichen
    ]
    for split in cases:
        r = _save(s, tx, [split])
        assert r.status_code == 400, split
        assert "splits.0" in r.json()["field_errors"]


def test_inactive_values_and_history(bookkeeper, seeded, db):  # noqa: ANN001
    """Deaktivierte Werte sind für neue Teilpositionen gesperrt, bestehende bleiben gültig; Umbenennung wird gemerkt."""
    s = bookkeeper
    cat, typ = _type(seeded, "A10.01")
    pur = typ["purposes"][0]
    tx = _cash_entry(s, "-15.00", "Papier")
    r = _save(s, tx, [_split(cat, typ, pur, "-15.00")])
    assert r.status_code == 200, r.text
    version = r.json()["version"]

    # verwendet → nicht löschbar, nur deaktivierbar
    r = s.client.post(f"{ACC}/purpose/{pur['id']}/delete", json={"version": pur["version"]})
    assert r.status_code == 400
    body = {"type_id": typ["id"], "code": "ALLG", "name": "Allgemein (alt)", "active": False, "version": pur["version"]}
    r = s.client.put(f"{ACC}/purposes/{pur['id']}", json=body)
    assert r.status_code == 200, r.text
    hist = s.client.get(f"{ACC}/purpose/{pur['id']}/history").json()
    assert hist[0]["name"] == "Allgemein"
    assert db.scalar(select(ClassNameHistory.id).where(ClassNameHistory.object_id == pur["id"]))

    # bestehende Teilposition mit inaktiver Verwendung lässt sich unverändert speichern
    r = _save(s, tx, [_split(cat, typ, pur, "-15.00", comment="A4")], version=version)
    assert r.status_code == 200, r.text
    # für einen anderen Umsatz ist die inaktive Verwendung gesperrt
    other = _cash_entry(s, "-5.00", "Stifte")
    r = _save(s, other, [_split(cat, typ, pur, "-5.00")])
    assert r.status_code == 400 and "deaktiviert" in r.json()["field_errors"]["splits.0"]

    # verwendete Art lässt sich keiner anderen Kategorie zuordnen
    cat2, _ = _type(seeded, "A90.01")
    body = {"category_id": cat2["id"], "code": typ["code"], "name": typ["name"], "direction": "expense"}
    r = s.client.put(f"{ACC}/types/{typ['id']}", json={**body, "version": typ["version"]})
    assert r.status_code == 400

    # unbenutzte Werte lassen sich löschen
    p = _purpose(s, typ["id"], "TMP", "Vorübergehend")
    r = s.client.post(f"{ACC}/purpose/{p['id']}/delete", json={"version": p["version"]})
    assert r.status_code == 200, r.text


def test_master_data_rules(bookkeeper, seeded):  # noqa: ANN001
    s = bookkeeper
    cat, typ = _type(seeded, "A10.01")
    # Code doppelt
    r = s.client.post(f"{ACC}/categories", json={"code": "a10", "name": "Doppelt", "direction": "expense"})
    assert r.status_code == 400 and r.json()["field_errors"]["code"]
    # Art mit falscher Richtung in Ausgabe-Kategorie
    r = s.client.post(
        f"{ACC}/types", json={"category_id": cat["id"], "code": "A10.99", "name": "Falsch", "direction": "income"}
    )
    assert r.status_code == 400
    # Richtung einer Kategorie mit Ausgabe-Arten auf Einnahme ändern
    body = {"code": cat["code"], "name": cat["name"], "direction": "income", "version": cat["version"]}
    assert s.client.put(f"{ACC}/categories/{cat['id']}", json=body).status_code == 400
    # Gültigkeit
    r = s.client.post(
        f"{ACC}/categories",
        json={"code": "X1", "name": "X", "direction": "both", "valid_from": "2027-02-01", "valid_to": "2027-01-01"},
    )
    assert r.status_code == 400


# ------------------------------------------------------------------------------------------- Neutrale Umsätze


def test_reversed_entries_are_neutral(bookkeeper, seeded):  # noqa: ANN001
    s = bookkeeper
    cat, typ = _type(seeded, "A10.02")
    pur = typ["purposes"][0]
    tx = _cash_entry(s, "-3.00", "Briefmarken")
    r = _save(s, tx, [_split(cat, typ, pur, "-3.00")])
    assert r.status_code == 200, r.text
    # Storno erst nach Entfernen der Teilpositionen
    r = s.client.post(f"{FIN}/transactions/{tx['id']}/reverse", json={"reason": "Doppelt erfasst"})
    assert r.status_code == 400 and "Teilpositionen" in r.json()["message"]
    r = _save(s, tx, [], version=_detail(s, tx)["version"])
    assert r.status_code == 200 and r.json()["status"] == "open"
    rev = s.client.post(f"{FIN}/transactions/{tx['id']}/reverse", json={"reason": "Doppelt erfasst"})
    assert rev.status_code == 201, rev.text

    d = _detail(s, tx)
    assert d["status"] == "neutral" and d["neutral_reason"] == "storniert"
    assert _save(s, tx, [_split(cat, typ, pur, "-3.00")], version=d["version"]).status_code == 400
    lst = s.client.get(f"{ACC}/bookings", params={"status": "neutral"}).json()
    assert {i["transaction_id"] for i in lst["items"]} == {tx["id"], rev.json()["id"]}


def _detail(s, tx):  # noqa: ANN001, ANN202
    r = s.client.get(f"{ACC}/bookings/{tx['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def test_booked_entry_cannot_become_transfer(bookkeeper, seeded):  # noqa: ANN001
    """Ein in Teilpositionen zugeordneter Umsatz lässt sich nicht als Umbuchung verknüpfen (V-A-01)."""
    s = bookkeeper
    cat, typ = _type(seeded, "A90.02")
    out = _cash_entry(s, "-25.00", "Einzahlung Bank")
    inc = _cash_entry(s, "25.00", "Einzahlung aus Kasse")
    assert _save(s, out, [_split(cat, typ, typ["purposes"][0], "-25.00")]).status_code == 200
    r = s.client.post(f"{FIN}/transfers", json={"out_transaction_id": out["id"], "in_transaction_id": inc["id"]})
    assert r.status_code == 400 and "Teilpositionen" in r.json()["message"]
    assert _save(s, out, [], version=_detail(s, out)["version"]).status_code == 200
    r = s.client.post(f"{FIN}/transfers", json={"out_transaction_id": out["id"], "in_transaction_id": inc["id"]})
    assert r.status_code == 201, r.text
    assert _detail(s, out)["status"] == "neutral" and _detail(s, inc)["neutral_reason"].startswith("Umbuchung")
