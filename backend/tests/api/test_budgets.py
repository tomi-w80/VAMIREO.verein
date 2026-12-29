"""Budgets und Plan-Ist (Phase 0.7.6, V-A-03, Entscheidungen BU-1 bis BU-5, BU-8).

Nur fiktive Daten: erfundene Kassenbuchungen, Projekte und Beträge.
"""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AuditEntry, Budget
from tests.api.test_funding import FUND, _project, _save
from tests.api.test_ledger import (  # noqa: F401 – Fixtures und Hilfen
    ACC,
    _account,
    _entry,
    _finalize_tx,
    _tree,
    _type,
    fixed_today,
    keeper,
    today,
)
from tests.conftest import login, make_role, make_user

BUD = f"{ACC}/budgets"
DASH = "/api/internal/v1/dashboard"


@pytest.fixture(autouse=True)
def _budget_today(monkeypatch, today):  # noqa: ANN001, ANN202, F811
    for target in ("app.services.budgets.berlin_today", "app.services.dashboard.berlin_today"):
        monkeypatch.setattr(target, lambda: today)


def _ids(s, code: str) -> tuple[str, str, str]:  # noqa: ANN001
    c, t, p = _type(_tree(s), code)
    return c["id"], t["id"], p["id"]


def _split(s, tx, parts):  # noqa: ANN001, ANN202
    """parts = [(Code, Betrag mit Vorzeichen, Projekt-ID oder None)]."""
    splits = []
    for code, amount, prj in parts:
        c, t, p = _ids(s, code)
        splits.append({"amount": amount, "category_id": c, "type_id": t, "purpose_id": p, "project_id": prj})
    r = s.client.put(f"{ACC}/bookings/{tx['id']}", json={"splits": splits, "version": None})
    assert r.status_code == 200, r.text


def _budget(s, amount: str, direction: str = "expense", year: int = 2027, **dims):  # noqa: ANN001, ANN003, ANN202
    return s.client.post(BUD, json={"fiscal_year": year, "direction": direction, "amount": amount, **dims})


def test_rights(db, client_factory, keeper):  # noqa: ANN001, F811
    """Pflege mit accounting.master_data, Ansehen mit Rechten der Buchhaltung, Export nur mit accounting.export."""
    _, t, _ = _ids(keeper, "A10.01")
    assert _budget(keeper, "100.00", type_id=t).status_code == 201
    make_role(db, "nur_lesen", ["accounting.read"])
    make_user(db, "lese.eins", roles=["nur_lesen"])
    make_user(db, "pruef.zwei", roles=["cash_audit"])
    make_user(db, "fremd.eins", roles=["finance"])
    adm = make_user(db, "admin.zwei", roles=["administrator"], mfa=True)
    reader = login(client_factory(), "lese.eins").client
    auditor = login(client_factory(), "pruef.zwei").client
    other = login(client_factory(), "fremd.eins").client
    admin = login(client_factory(), "admin.zwei", totp_secret=adm.totp_secret_for_tests).client
    assert len(reader.get(BUD).json()["rows"]) == 1
    assert (
        reader.post(BUD, json={"fiscal_year": 2027, "direction": "expense", "amount": "1.00", "type_id": t}).status_code
        == 403
    )
    assert reader.get(f"{BUD}/export", params={"format": "csv", "year": 2027}).status_code == 403
    assert auditor.get(f"{BUD}/export", params={"format": "csv", "year": 2027}).status_code == 200
    assert other.get(BUD).status_code == 403
    assert admin.get(BUD).status_code == 403
    impact = {"transaction_id": "00000000-0000-0000-0000-000000000000", "lines": []}
    assert reader.post(f"{BUD}/impact", json=impact).status_code == 403
    exported = db.scalars(select(AuditEntry).where(AuditEntry.action == "reports.exported")).all()
    assert [e.details["report"] for e in exported] == ["plan_actual"]


def test_create_validation_and_uniqueness(keeper):  # noqa: ANN001, F811
    s = keeper.client
    _, t, p = _ids(keeper, "A10.01")
    _, t_other, _ = _ids(keeper, "A10.02")
    _, income_type, _ = _ids(keeper, "E10.01")
    prj = _project(keeper, "SF", funding=False)
    # ohne Ziel
    r = _budget(keeper, "10.00")
    assert r.status_code == 400 and "type_id" in r.json()["field_errors"]
    # Verwendung passt nicht zur Art
    r = _budget(keeper, "10.00", type_id=t_other, purpose_id=p)
    assert r.status_code == 400 and "purpose_id" in r.json()["field_errors"]
    # Richtung passt nicht zur Art
    r = _budget(keeper, "10.00", direction="income", type_id=t)
    assert r.status_code == 400 and "direction" in r.json()["field_errors"]
    # Geschäftsjahr außerhalb 10 Jahre zurück / 5 voraus
    assert _budget(keeper, "10.00", year=2033, type_id=t).status_code == 400
    assert _budget(keeper, "-1.00", type_id=t).status_code == 422
    # Verwendung ohne Art: Art wird aus der Verwendung übernommen
    r = _budget(keeper, "50.00", purpose_id=p)
    assert r.status_code == 201
    (row,) = r.json()["rows"]
    assert (row["type_id"], row["purpose_id"]) == (t, p)
    # dieselbe Kombination zweimal
    r = _budget(keeper, "60.00", type_id=t, purpose_id=p)
    assert r.status_code == 400 and r.json()["message"].startswith("Für diese Kombination")
    # Kombination mit Projekt ist eine andere Kombination; nur Projekt geht in beide Richtungen
    assert _budget(keeper, "40.00", type_id=t, purpose_id=p, project_id=prj["id"]).status_code == 201
    assert _budget(keeper, "500.00", project_id=prj["id"]).status_code == 201
    assert _budget(keeper, "300.00", direction="income", project_id=prj["id"]).status_code == 201
    assert _budget(keeper, "900.00", direction="income", type_id=income_type).status_code == 201
    pa = s.get(BUD, params={"year": 2027}).json()
    assert len(pa["rows"]) == 5
    # Einnahmen zuerst
    assert [r["direction"] for r in pa["rows"]][:2] == ["income", "income"]
    assert pa["overlaps"] is True


def test_plan_actual_status_and_finalized(db, keeper):  # noqa: ANN001, F811
    s = keeper.client
    kasse = _account(keeper)
    _, t, p = _ids(keeper, "A10.01")
    prj = _project(keeper, "SF", funding=False)
    # Ausgabenbudget 100 für Bürobedarf, Projekt-Budget 50 für Bürobedarf im Projekt
    _budget(keeper, "100.00", type_id=t)
    _budget(keeper, "50.00", type_id=t, project_id=prj["id"])
    b = _entry(keeper, kasse, "-60.00", "2027-01-20", "Papier fiktiv").json()
    _split(keeper, b, [("A10.01", "-40.00", prj["id"]), ("A10.01", "-20.00", None)])
    pa = s.get(BUD, params={"year": 2027}).json()
    general = next(r for r in pa["rows"] if r["project_id"] is None)
    project = next(r for r in pa["rows"] if r["project_id"] is not None)
    assert (general["actual"], general["percent"], general["status"]) == ("60.00", 60, "ok")
    assert (project["actual"], project["percent"], project["status"]) == ("40.00", 80, "ok")
    assert general["finalized"] == "0.00"
    # weitere Ausgabe im Projekt: 45 von 50 = 90 % → Warnschwelle
    c = _entry(keeper, kasse, "-5.00", "2027-02-01", "Stifte fiktiv").json()
    _split(keeper, c, [("A10.01", "-5.00", prj["id"])])
    pa = s.get(BUD, params={"year": 2027}).json()
    project = next(r for r in pa["rows"] if r["project_id"] is not None)
    assert (project["actual"], project["status"], project["rest"]) == ("45.00", "warn", "5.00")
    assert pa["warn_count"] == 1 and pa["over_count"] == 0
    # Warnschwelle auf 95 %: nicht mehr erreicht
    r = s.put(f"{BUD}/settings", params={"year": 2027}, json={"warn_percent": 95, "version": pa["settings_version"]})
    assert r.status_code == 200 and r.json()["warn_count"] == 0
    assert (
        s.put(f"{BUD}/settings", json={"warn_percent": 40, "version": r.json()["settings_version"]}).status_code == 422
    )
    # Festschreiben: Anteil getrennt
    _finalize_tx(keeper, b)
    pa = s.get(BUD, params={"year": 2027}).json()
    general = next(r for r in pa["rows"] if r["project_id"] is None)
    assert (general["actual"], general["finalized"]) == ("65.00", "60.00")
    # Überschreitung
    d = _entry(keeper, kasse, "-50.00", "2027-03-01", "Drucker fiktiv").json()
    _split(keeper, d, [("A10.01", "-50.00", None)])
    pa = s.get(BUD, params={"year": 2027}).json()
    general = next(r for r in pa["rows"] if r["project_id"] is None)
    assert (general["actual"], general["status"], general["rest"], general["percent"]) == (
        "115.00",
        "over",
        "-15.00",
        115,
    )
    # Ausgabe ohne passendes Budget zählt nur im Ist des Geschäftsjahres insgesamt
    e = _entry(keeper, kasse, "-500.00", "2027-03-02", "Später fiktiv").json()
    _split(keeper, e, [("A10.02", "-500.00", None)])
    # Summen und Ergebnis über die Budgets, Ist im Geschäftsjahr gesamt getrennt
    pa = s.get(BUD, params={"year": 2027}).json()
    assert pa["totals"]["plan_expense"] == "150.00"
    assert (pa["totals"]["actual_expense"], pa["year_expense"]) == ("160.00", "615.00")
    assert pa["closed"] is False


def test_income_budget_never_warns(keeper):  # noqa: ANN001, F811
    s = keeper.client
    kasse = _account(keeper)
    _, t, _ = _ids(keeper, "E10.01")
    _budget(keeper, "10.00", direction="income", type_id=t)
    tx = _entry(keeper, kasse, "40.00", "2027-01-10", "Beitrag bar fiktiv").json()
    _split(keeper, tx, [("E10.01", "40.00", None)])
    row = s.get(BUD).json()["rows"][0]
    assert (row["actual"], row["status"], row["percent"]) == ("40.00", "ok", 400)


def test_update_delete_copy(db, keeper):  # noqa: ANN001, F811
    s = keeper.client
    _, t, _ = _ids(keeper, "A10.01")
    _, t2, _ = _ids(keeper, "A10.02")
    row = _budget(keeper, "100.00", type_id=t).json()["rows"][0]
    _budget(keeper, "20.00", type_id=t2)
    r = s.put(f"{BUD}/{row['id']}", json={"amount": "120.00", "note": " Erhöht ", "version": row["version"]})
    assert r.status_code == 200
    row2 = next(x for x in r.json()["rows"] if x["id"] == row["id"])
    assert (row2["plan"], row2["note"]) == ("120.00", "Erhöht")
    assert s.put(f"{BUD}/{row['id']}", json={"amount": "1.00", "version": row["version"]}).status_code == 409
    # Vorjahr übernehmen: 2028 hat schon A10.02 → nur A10.01 wird kopiert
    _budget(keeper, "99.00", year=2028, type_id=t2)
    r = s.post(f"{BUD}/copy", json={"source_year": 2027, "target_year": 2028})
    assert r.status_code == 200 and r.json()["copied"] == 1
    plans = sorted(x["plan"] for x in r.json()["rows"])
    assert plans == ["120.00", "99.00"]
    assert s.post(f"{BUD}/copy", json={"source_year": 2027, "target_year": 2027}).status_code == 400
    r = s.delete(f"{BUD}/{row['id']}", params={"version": row2["version"]})
    assert r.status_code == 200 and [x["type_id"] for x in r.json()["rows"]] == [t2]
    actions = [e.action for e in db.scalars(select(AuditEntry).where(AuditEntry.action.like("accounting.budget%")))]
    assert actions.count("accounting.budget_created") == 3
    assert {"accounting.budget_changed", "accounting.budget_deleted", "accounting.budgets_copied"} <= set(actions)


def test_funding_project_shows_total_budget(keeper):  # noqa: ANN001, F811
    s = keeper.client
    kasse = _account(keeper)
    fp = _project(keeper, "FP1")
    detail = s.get(f"{FUND}/projects/{fp['id']}").json()
    assert (
        _save(keeper, fp["id"], detail["version"], funder="Stiftung Muster, fiktiv", budget="1000.00").status_code
        == 200
    )
    _budget(keeper, "300.00", project_id=fp["id"])
    tx = _entry(keeper, kasse, "-120.00", "2027-02-01", "Material fiktiv").json()
    _split(keeper, tx, [("A10.01", "-120.00", fp["id"])])
    row = s.get(BUD).json()["rows"][0]
    assert (row["plan"], row["actual"]) == ("300.00", "120.00")
    assert (row["funding_budget"], row["funding_spent"]) == ("1000.00", "120.00")


def test_impact_hint(keeper):  # noqa: ANN001, F811
    """Hinweis beim Zuordnen: zählt die bisherige Zuordnung desselben Umsatzes nicht doppelt; nie eine Sperre."""
    s = keeper.client
    kasse = _account(keeper)
    c, t, p = _ids(keeper, "A10.01")
    _budget(keeper, "100.00", type_id=t)
    a = _entry(keeper, kasse, "-80.00", "2027-01-20", "Papier fiktiv").json()
    _split(keeper, a, [("A10.01", "-80.00", None)])
    b = _entry(keeper, kasse, "-30.00", "2027-01-25", "Toner fiktiv").json()

    def lines(amount: str):  # noqa: ANN202
        return {"transaction_id": b["id"], "lines": [{"type_id": t, "purpose_id": p, "amount": amount}]}

    r = s.post(f"{BUD}/impact", json=lines("-30.00"))
    assert r.status_code == 200
    (hit,) = r.json()
    assert (hit["actual"], hit["after"], hit["status"], hit["percent"]) == ("80.00", "110.00", "over", 110)
    assert s.post(f"{BUD}/impact", json=lines("-12.00")).json()[0]["status"] == "warn"
    assert s.post(f"{BUD}/impact", json=lines("-5.00")).json() == []
    # die Zuordnung selbst wird nicht gesperrt
    _split(keeper, b, [("A10.01", "-30.00", None)])
    # erneute Prüfung derselben Buchung zählt ihre bisherige Zuordnung nicht doppelt
    assert s.post(f"{BUD}/impact", json=lines("-30.00")).json()[0]["after"] == "110.00"
    # Einnahmen lösen keinen Hinweis aus
    income = {"transaction_id": b["id"], "lines": [{"type_id": t, "amount": "30.00"}]}
    assert s.post(f"{BUD}/impact", json=income).json() == []


def test_dashboard_tile_and_exports(keeper):  # noqa: ANN001, F811
    s = keeper.client
    tiles = {t["key"] for t in s.get(DASH).json()["tiles"]}
    assert "budgets" not in tiles
    kasse = _account(keeper)
    _, t, _ = _ids(keeper, "A10.01")
    _budget(keeper, "10.00", type_id=t)
    tx = _entry(keeper, kasse, "-20.00", "2027-01-20", "Papier fiktiv").json()
    _split(keeper, tx, [("A10.01", "-20.00", None)])
    tile = next(t for t in s.get(DASH).json()["tiles"] if t["key"] == "budgets")
    over = tile["metrics"][0]
    assert (over["label"], over["count"], over["attention"]) == ("überschritten", 1, True)
    assert over["link"] == "/finanzen/budgets?year=2027"
    csv = s.get(f"{BUD}/export", params={"format": "csv", "year": 2027})
    assert csv.status_code == 200
    text = csv.content.decode("utf-8-sig").replace('"', "")
    assert "Plan-Ist 2027" in text and "A10.01 Bürobedarf" in text and "überschritten" in text
    assert "10,00;20,00" in text
    xlsx = s.get(f"{BUD}/export", params={"format": "xlsx", "year": 2027})
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    pdf = s.get(f"{BUD}/export", params={"format": "pdf", "year": 2027})
    assert pdf.status_code == 200
    content = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Plan-Ist 2027" in content and "überschritten" in content


def test_amounts_are_decimal(db, keeper):  # noqa: ANN001, F811
    _, t, _ = _ids(keeper, "A10.01")
    _budget(keeper, "0.10", type_id=t)
    b = db.scalars(select(Budget)).one()
    assert b.amount == Decimal("0.10") and isinstance(b.amount, Decimal)
