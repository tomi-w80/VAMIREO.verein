"""Vorbelegung, Festschreiben, Korrektur und Periodenabschluss (Phase 0.5.1, V-K-04, P-4 bis P-7).

Ausschließlich erfundene Personen und Gegenparteien; Umsätze entstehen hier nur als Kassenbuchungen (V-X-04).
"""

from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditEntry, Invoice
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    _approved,
    _finalize,
    _org,
    fixed_today,
    staff,
)
from tests.conftest import login, make_role, make_user

ACC = "/api/internal/v1/accounting"
FIN = "/api/internal/v1/finance"
TODAY = date(2027, 3, 15)
NIL = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def today(monkeypatch, fixed_today):  # noqa: ANN001, ANN201, F811
    for target in ("app.services.finance", "app.api.internal.finance", "app.services.periods"):
        monkeypatch.setattr(f"{target}.berlin_today", lambda: TODAY)
    return TODAY


@pytest.fixture
def keeper(db, client_factory, today):  # noqa: ANN001, ANN201
    """Buchhaltung und Finanzen (ohne Wiederöffnen und Einstellungen)."""
    make_user(db, "buch.eins", roles=["accounting", "finance"], first_name="Berta")
    s = login(client_factory(), "buch.eins")
    assert s.client.post(f"{ACC}/classification/seed").status_code == 200
    return s


def _tree(s):  # noqa: ANN001, ANN202
    return s.client.get(f"{ACC}/classification").json()


def _type(tree, code: str):  # noqa: ANN001, ANN202
    for c in tree["categories"]:
        for t in c["types"]:
            if t["code"] == code:
                return c, t, t["purposes"][0]
    raise AssertionError(code)


def _account(s, kind: str = "cash", name: str = "Barkasse", **extra):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(
        f"{FIN}/accounts",
        json={"kind": kind, "name": name, "opening_balance": "100.00", "opening_date": "2027-01-01", **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _entry(s, acc, amount: str, day: str = "2027-01-15", purpose: str = "Ausgabe fiktiv"):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts/{acc['id']}/cash-entries",
        json={"booking_date": day, "amount": amount, "purpose": purpose, "counterparty_name": "Erika Probe"},
    )
    return r


def _book(s, tx, code: str, amount: str | None = None, version=None):  # noqa: ANN001, ANN202
    c, t, p = _type(_tree(s), code)
    amt = amount or tx["amount"].lstrip("-")
    sign = "-" if tx["amount"].startswith("-") else ""
    return s.client.put(
        f"{ACC}/bookings/{tx['id']}",
        json={
            "splits": [{"amount": f"{sign}{amt}", "category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"]}],
            "version": version,
        },
    )


def _detail(s, tx):  # noqa: ANN001, ANN202
    r = s.client.get(f"{ACC}/bookings/{tx['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def _finalize_tx(s, *txs):  # noqa: ANN001, ANN202
    r = s.client.post(f"{ACC}/bookings/finalize", json={"transaction_ids": [t["id"] for t in txs]})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights_and_role(db, client_factory, keeper, today):  # noqa: ANN001
    """Neue Rechte; die Rolle „Buchhaltung“ enthält Wiederöffnen und Einstellungen bewusst nicht."""
    make_role(db, "nur_lesen", ["accounting.read"])
    make_user(db, "pruef.eins", roles=["nur_lesen"])
    reader = login(client_factory(), "pruef.eins").client
    assert reader.get(f"{ACC}/periods").status_code == 200
    assert reader.post(f"{ACC}/bookings/finalize", json={"transaction_ids": [NIL]}).status_code == 403
    assert reader.post(f"{ACC}/bookings/prefill").status_code == 403
    assert reader.put(f"{ACC}/settings", json={"four_eyes": True, "version": 0}).status_code == 403
    assert keeper.client.put(f"{ACC}/settings", json={"four_eyes": True, "version": 0}).status_code == 403
    assert keeper.client.post(f"{ACC}/periods/{NIL}/reopen", json={"reason": "x", "version": 1}).status_code in (
        403,
        404,
    )


# ------------------------------------------------------------------------------------- Festschreiben (P-5)


def test_finalize_receipt_numbers_and_immutability(db, keeper):  # noqa: ANN001
    s = keeper.client
    kasse = _account(keeper)
    assert kasse["short_code"] == "KASSE"
    second = _account(keeper, name="Zweitkasse")
    assert second["short_code"] == "KASSE2"
    late = _entry(keeper, kasse, "-20.00", "2027-02-10").json()
    early = _entry(keeper, kasse, "-30.00", "2027-01-10").json()
    part = _entry(keeper, kasse, "-12.00", "2027-01-20").json()
    for tx in (late, early):
        assert _book(keeper, tx, "A10.03").status_code == 200
    assert _book(keeper, part, "A10.03", "10.00").status_code == 200
    out = _finalize_tx(keeper, late, early, part)
    # Nummern in Reihenfolge des Buchungsdatums, je Konto und Geschäftsjahr; teilweise zugeordnet übersprungen
    numbers = {f["transaction_id"]: f["receipt_number"] for f in out["finalized"]}
    assert numbers == {early["id"]: "2027-KASSE-0001", late["id"]: "2027-KASSE-0002"}
    assert out["skipped"] == [
        {"transaction_id": part["id"], "reason": "Nur vollständig zugeordnete Buchungen lassen sich festschreiben."}
    ]
    d = _detail(keeper, early)
    assert (d["status"], d["receipt_number"], d["finalize_blocker"]) == ("finalized", "2027-KASSE-0001", None)
    # Unveränderlich: kein Speichern, kein Storno, kein zweites Festschreiben, Datenbank-Trigger
    again = _book(keeper, early, "A10.03", version=d["version"])
    assert again.status_code == 400 and "festgeschrieben" in again.json()["message"]
    assert s.post(f"{FIN}/transactions/{early['id']}/reverse", json={"reason": "x"}).status_code == 400
    assert _finalize_tx(keeper, early)["skipped"][0]["reason"].startswith("Bereits festgeschrieben")
    with pytest.raises(DBAPIError, match="festgeschrieben"):
        db.execute(text("UPDATE bookings SET booking_text = 'x' WHERE receipt_number = '2027-KASSE-0001'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(
            text(
                "UPDATE booking_splits SET comment = 'x' WHERE booking_id = "
                "(SELECT id FROM bookings WHERE receipt_number = '2027-KASSE-0001')"
            )
        )
    db.rollback()
    # Statusfilter „festgeschrieben“ und Belegnummer in der Liste
    listed = s.get(f"{ACC}/bookings", params={"status": "finalized"}).json()
    assert {i["receipt_number"] for i in listed["items"]} == {"2027-KASSE-0001", "2027-KASSE-0002"}
    # Kürzel ist nach dem ersten Beleg fest
    r = s.put(
        f"{FIN}/accounts/{kasse['id']}",
        json={
            "kind": "cash",
            "name": "Barkasse",
            "opening_balance": "100.00",
            "opening_date": "2027-01-01",
            "short_code": "BAR",
            "version": kasse["version"],
        },
    )
    assert r.status_code == 400 and r.json()["field_errors"]["short_code"].startswith("Nach dem ersten Beleg")
    bad = s.post(
        f"{FIN}/accounts",
        json={"kind": "cash", "name": "Dritte", "opening_date": "2027-01-01", "short_code": "KASSE2"},
    )
    assert bad.json()["field_errors"]["short_code"].startswith("Kürzel wird schon")
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "accounting.booking.finalized")) is not None


def test_four_eyes(db, client_factory, keeper):  # noqa: ANN001
    make_role(db, "buch_einst", ["accounting.settings", "accounting.finalize", "accounting.read"])
    make_user(db, "buch.zwei", roles=["buch_einst"])
    other = login(client_factory(), "buch.zwei").client
    r = other.put(f"{ACC}/settings", json={"four_eyes": True, "version": 0})
    assert r.status_code == 200 and r.json()["four_eyes"] is True
    kasse = _account(keeper)
    tx = _entry(keeper, kasse, "-15.00").json()
    assert _book(keeper, tx, "A10.03").status_code == 200
    d = _detail(keeper, tx)
    assert d["finalize_blocker"].startswith("Vier-Augen-Prinzip")
    assert _finalize_tx(keeper, tx)["skipped"][0]["reason"].startswith("Vier-Augen-Prinzip")
    assert _finalize_tx(login(client_factory(), "buch.zwei"), tx)["finalized"][0]["receipt_number"] == (
        "2027-KASSE-0001"
    )


# ------------------------------------------------------------------------------------------- Korrektur


def test_correction_keeps_history(db, keeper):  # noqa: ANN001
    s = keeper.client
    kasse = _account(keeper)
    tx = _entry(keeper, kasse, "-40.00").json()
    _book(keeper, tx, "A10.03")
    _finalize_tx(keeper, tx)
    d = _detail(keeper, tx)
    assert s.post(f"{ACC}/bookings/{tx['id']}/correct", json={"reason": "", "version": d["version"]}).status_code == 422
    assert s.post(f"{ACC}/bookings/{tx['id']}/correct", json={"reason": "x", "version": 99}).status_code == 409
    r = s.post(f"{ACC}/bookings/{tx['id']}/correct", json={"reason": "Falsche Art", "version": d["version"]})
    assert r.status_code == 200, r.text
    new = r.json()
    assert (new["status"], new["receipt_number"], len(new["splits"])) == ("complete", None, 1)
    assert [h["receipt_number"] for h in new["history"]] == ["2027-KASSE-0001"]
    assert new["history"][0]["correction_reason"] == "Falsche Art"
    assert _book(keeper, tx, "A20.01", version=new["version"]).status_code == 200
    assert _finalize_tx(keeper, tx)["finalized"][0]["receipt_number"] == "2027-KASSE-0002"
    d = _detail(keeper, tx)
    assert d["splits"][0]["type_label"].startswith("A20.01") and d["history"][0]["splits"][0]["type_label"].startswith(
        "A10.03"
    )
    # nur festgeschriebene Buchungen lassen sich korrigieren; ersetzte Buchung ist per Trigger fest
    other = _entry(keeper, kasse, "-5.00").json()
    assert s.post(f"{ACC}/bookings/{other['id']}/correct", json={"reason": "x", "version": 1}).status_code == 400
    with pytest.raises(DBAPIError, match="festgeschrieben"):
        db.execute(text("UPDATE bookings SET correction_reason = 'y' WHERE receipt_number = '2027-KASSE-0001'"))
    db.rollback()


# -------------------------------------------------------------------------------------- Periodenabschluss


def test_period_close_and_reopen(db, client_factory, keeper):  # noqa: ANN001
    s = keeper.client
    kasse = _account(keeper)
    a = _entry(keeper, kasse, "-20.00", "2027-01-10").json()
    b = _entry(keeper, kasse, "50.00", "2027-01-20").json()
    jan = {"date_from": "2027-01-01", "date_to": "2027-01-31"}
    check = s.post(f"{ACC}/periods/check", json=jan).json()
    assert check["open_count"] == 2 and check["is_fiscal_year"] is False
    assert check["balances"][0]["balance"] == "130.00"
    blocked = s.post(f"{ACC}/periods", json={**jan, "balances_confirmed": True})
    assert blocked.status_code == 400 and "noch nicht festgeschrieben" in blocked.json()["message"]
    _book(keeper, a, "A10.03")
    _book(keeper, b, "E20.01")
    _finalize_tx(keeper, a, b)
    unconfirmed = s.post(f"{ACC}/periods", json={**jan, "balances_confirmed": False})
    assert unconfirmed.json()["field_errors"]["balances_confirmed"] == "Bestätigung erforderlich"
    assert s.post(f"{ACC}/periods", json={"date_from": "2027-03-01", "date_to": "2027-03-31",
                                           "balances_confirmed": True}).status_code == 400  # fmt: skip
    r = s.post(f"{ACC}/periods", json={**jan, "balances_confirmed": True, "note": "Kassenzählung 31.01."})
    assert r.status_code == 201, r.text
    lock = r.json()
    assert lock["balances"][0]["balance"] == "130.00"
    overlap = s.post(f"{ACC}/periods", json={"date_from": "2027-01-15", "date_to": "2027-02-10",
                                              "balances_confirmed": True})  # fmt: skip
    assert overlap.status_code == 400 and "überschneidet" in overlap.json()["message"]
    # Sperren: keine Kassenbuchung, keine Korrektur im Zeitraum
    late = _entry(keeper, kasse, "-5.00", "2027-01-25")
    assert late.status_code == 400 and late.json()["field_errors"]["booking_date"] == "Der Zeitraum ist abgeschlossen"
    d = _detail(keeper, a)
    assert d["period_locked"] is True
    r = s.post(f"{ACC}/bookings/{a['id']}/correct", json={"reason": "x", "version": d["version"]})
    assert r.status_code == 400 and r.json()["code"] == "period_locked"
    # Wiederöffnen: eigenes Recht, Begründung
    make_role(db, "wieder", ["accounting.reopen"])
    make_user(db, "vorstand.eins", roles=["wieder"])
    board = login(client_factory(), "vorstand.eins").client
    url = f"{ACC}/periods/{lock['id']}/reopen"
    assert s.post(url, json={"reason": "x", "version": lock["version"]}).status_code == 403
    assert board.post(url, json={"reason": "  ", "version": lock["version"]}).status_code == 400
    r = board.post(url, json={"reason": "Beleg nachgereicht", "version": lock["version"]})
    assert r.status_code == 200 and r.json()["reopen_reason"] == "Beleg nachgereicht"
    assert _entry(keeper, kasse, "-5.00", "2027-01-25").status_code == 201
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "accounting.period.reopened")) is not None


def test_fiscal_year_close_flag(db, keeper):  # noqa: ANN001
    """Jahresabschluss: Zeitraum gleich Geschäftsjahr (Beginn Januar, Voreinstellung)."""
    s = keeper.client
    _account(keeper)
    check = s.post(f"{ACC}/periods/check", json={"date_from": "2026-01-01", "date_to": "2026-12-31"}).json()
    assert check["is_fiscal_year"] is True and check["open_count"] == 0
    r = s.post(f"{ACC}/periods", json={"date_from": "2026-01-01", "date_to": "2026-12-31", "balances_confirmed": True})
    assert r.status_code == 201 and r.json()["is_fiscal_year"] is True


# -------------------------------------------------------------------------------------------- Vorbelegung


def _invoice(db, staff):  # noqa: ANN001, ANN202, F811
    """Festgeschriebene Beitragsrechnung über 40 €."""
    _org(db)
    r = _finalize(staff, _approved(staff, "Zahler"))
    assert r.status_code == 200, r.text
    return r.json()


def test_prefill_from_invoice(db, staff, keeper):  # noqa: ANN001, F811
    inv = _invoice(db, staff)
    pool_id = db.scalar(select(Invoice.contribution_type_id).where(Invoice.id == inv["id"]))
    s = keeper.client
    c, t, p = _type(_tree(keeper), "E10.01")
    # Vorgabe für Ausgaben wird abgelehnt; Einnahme-Art passt
    _, et, ep = _type(_tree(keeper), "A10.03")
    wrong = s.put(f"{ACC}/defaults/pool/{pool_id}", json={"category_id": c["id"], "type_id": et["id"],
                                                           "purpose_id": ep["id"]})  # fmt: skip
    assert wrong.status_code == 400
    r = s.put(
        f"{ACC}/defaults/pool/{pool_id}", json={"category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"]}
    )
    assert r.status_code == 200, r.text
    row = next(d for d in r.json() if d["object_type"] == "pool" and d["object_id"] == str(pool_id))
    assert row["purpose_id"] == p["id"]
    kasse = _account(keeper)
    pay = _entry(keeper, kasse, "50.00", "2027-02-20", "Beitrag bar").json()
    r = s.post(f"{FIN}/allocations", json={"transaction_id": pay["id"], "invoice_id": inv["id"], "amount": "40.00"})
    assert r.status_code == 201, r.text
    d = _detail(keeper, pay)
    # 40 € aus der Rechnung vorbelegt, 10 € Überzahlung bleiben offen (K-6)
    assert d["status"] == "partial" and d["remaining"] == "10.00"
    assert [(x["amount"], x["origin"], x["invoice_number"]) for x in d["splits"]] == [
        ("40.00", "invoice", inv["number"])
    ]
    assert d["splits"][0]["type_id"] == t["id"]
    # Zuordnung lösen: Vorbelegung verschwindet
    alloc = s.get(f"{FIN}/receivables/{inv['id']}").json()["allocations"][0]
    s.post(f"{FIN}/allocations/{alloc['id']}/release", json={"reason": "Falsch"})
    assert _detail(keeper, pay)["splits"] == []
    # Nach dem Speichern durch eine Person ändert die Vorbelegung nichts mehr
    s.post(f"{FIN}/allocations", json={"transaction_id": pay["id"], "invoice_id": inv["id"], "amount": "40.00"})
    d = _detail(keeper, pay)
    assert len(d["splits"]) == 1
    split = {k: d["splits"][0][k] for k in ("category_id", "type_id", "purpose_id")}
    rest = {"category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"]}
    r = s.put(
        f"{ACC}/bookings/{pay['id']}",
        json={"splits": [{"amount": "40.00", **split}, {"amount": "10.00", **rest}], "version": d["version"]},
    )
    assert r.status_code == 200 and r.json()["status"] == "complete"
    assert all(x["origin"] == "manual" for x in r.json()["splits"])
    assert s.post(f"{ACC}/bookings/prefill").json()["changed"] == 0
    assert _detail(keeper, pay)["status"] == "complete"
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "accounting.booking.prefilled")) is not None


def test_prefill_without_default_and_catch_up(db, staff, keeper):  # noqa: ANN001, F811
    """Ohne Vorgabe bleibt der Umsatz offen; nach dem Festlegen holt „Vorbelegung nachholen“ ihn nach."""
    inv = _invoice(db, staff)
    s = keeper.client
    kasse = _account(keeper)
    pay = _entry(keeper, kasse, "40.00", "2027-02-20", "Beitrag bar").json()
    s.post(f"{FIN}/allocations", json={"transaction_id": pay["id"], "invoice_id": inv["id"], "amount": "40.00"})
    assert _detail(keeper, pay)["status"] == "open"
    pool_id = db.scalar(select(Invoice.contribution_type_id).where(Invoice.id == inv["id"]))
    c, t, p = _type(_tree(keeper), "E10.01")
    s.put(f"{ACC}/defaults/pool/{pool_id}", json={"category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"]})
    assert s.post(f"{ACC}/bookings/prefill").json()["changed"] == 1
    assert _detail(keeper, pay)["status"] == "complete"
    # Vorgabe entfernen (leerer Inhalt)
    r = s.put(f"{ACC}/defaults/pool/{pool_id}")
    assert r.status_code == 200
    assert next(d for d in r.json() if d["object_type"] == "pool")["purpose_id"] is None


def test_transfer_release_blocked_in_closed_period(db, keeper):  # noqa: ANN001
    """Umbuchungen im abgeschlossenen Zeitraum bleiben neutral; Lösen erst nach dem Wiederöffnen."""
    s = keeper.client
    a = _account(keeper, name="Kasse A")
    b = _account(keeper, name="Kasse B")
    out = _entry(keeper, a, "-10.00", "2027-01-10", "Umbuchung fiktiv").json()
    inc = _entry(keeper, b, "10.00", "2027-01-10", "Umbuchung fiktiv").json()
    r = s.post(f"{FIN}/transfers", json={"out_transaction_id": out["id"], "in_transaction_id": inc["id"]})
    assert r.status_code == 201, r.text
    transfer = r.json()
    jan = {"date_from": "2027-01-01", "date_to": "2027-01-31", "balances_confirmed": True}
    assert s.post(f"{ACC}/periods", json=jan).status_code == 201
    r = s.post(f"{FIN}/transfers/{transfer['id']}/release", json={"reason": "falsch"})
    assert r.status_code == 400 and r.json()["code"] == "period_locked"
