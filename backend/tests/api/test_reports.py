"""Auswertungen, interne Umsatzübersicht, Kassenbericht und Export für die Kassenprüfung (Phase 0.5.3).

V-A-01, V-A-02, V-D-02, V-K-05, AT-09, AT-11, P-7, P-12, P-14. Ausschließlich erfundene Gegenparteien und Beträge;
Umsätze entstehen als Kassenbuchungen bzw. als direkt angelegte Bankumsätze eines erfundenen Kontos (V-X-04).
"""

import io
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AccountTransaction, AuditEntry, FinanceAccount, StatementImport
from tests.api.test_ledger import (  # noqa: F401 – Fixtures und Hilfen
    ACC,
    FIN,
    _account,
    _book,
    _entry,
    _finalize_tx,
    _tree,
    _type,
    fixed_today,
    keeper,
    today,
)
from tests.conftest import login, make_role, make_user

REP = f"{ACC}/reports"


@pytest.fixture(autouse=True)
def _report_today(monkeypatch, today):  # noqa: ANN001, ANN202, F811
    monkeypatch.setattr("app.services.reports.berlin_today", lambda: today)


def _split(s, tx, parts):  # noqa: ANN001, ANN202
    """Buchung mit mehreren Teilpositionen: parts = [(Code, Betrag mit Vorzeichen)]."""
    tree = _tree(s)
    splits = []
    for code, amount in parts:
        c, t, p = _type(tree, code)
        splits.append({"amount": amount, "category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"]})
    r = s.client.put(f"{ACC}/bookings/{tx['id']}", json={"splits": splits, "version": None})
    assert r.status_code == 200, r.text


def _q(**kw):  # noqa: ANN003, ANN202
    return {"date_from": "2027-01-01", "date_to": "2027-03-14", **kw}


def _pdf_text(data: bytes) -> str:
    assert data[:4] == b"%PDF"
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)


def _setup_cash(keeper):  # noqa: ANN001, ANN202, F811
    """Barkasse (Anfangsbestand 100,00 am 01.01.2027) mit klassifizierten, offenen und neutralen Buchungen."""
    kasse = _account(keeper)
    phone = _entry(keeper, kasse, "-120.00", "2027-01-20", "Telefon fiktiv").json()
    _split(keeper, phone, [("A10.01", "-50.00"), ("A10.02", "-40.00"), ("A10.03", "-30.00")])
    fee = _entry(keeper, kasse, "40.00", "2027-01-10", "Beitrag bar fiktiv").json()
    assert _book(keeper, fee, "E10.01").status_code == 200
    _entry(keeper, kasse, "-20.00", "2027-02-05", "Ohne Zuordnung").json()
    part = _entry(keeper, kasse, "-15.00", "2027-02-06", "Teilweise").json()
    assert _book(keeper, part, "A10.03", "10.00").status_code == 200
    wrong = _entry(keeper, kasse, "-99.00", "2027-02-07", "Doppelt erfasst").json()
    r = keeper.client.post(f"{FIN}/transactions/{wrong['id']}/reverse", json={"reason": "Doppelt erfasst"})
    assert r.status_code in (200, 201), r.text
    return kasse, {"phone": phone, "fee": fee, "part": part}


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights_and_role(db, client_factory, keeper):  # noqa: ANN001, F811
    """Ansehen mit Lesen, Herunterladen nur mit accounting.export; Rolle „Kassenprüfung“ liest und exportiert."""
    _setup_cash(keeper)
    make_role(db, "nur_lesen", ["accounting.read"])
    make_user(db, "lese.eins", roles=["nur_lesen"])
    make_user(db, "pruef.zwei", roles=["cash_audit"])
    make_user(db, "fremd.eins", roles=["finance"])
    reader = login(client_factory(), "lese.eins").client
    auditor = login(client_factory(), "pruef.zwei").client
    other = login(client_factory(), "fremd.eins").client
    assert reader.get(f"{REP}/evaluation", params=_q()).status_code == 200
    assert [x["name"] for x in auditor.get(f"{REP}/accounts").json()] == ["Barkasse"]
    assert other.get(f"{REP}/accounts").status_code == 403
    assert reader.get(f"{REP}/evaluation/export", params=_q(format="csv")).status_code == 403
    assert other.get(f"{REP}/evaluation", params=_q()).status_code == 403
    r = auditor.get(f"{REP}/evaluation/export", params=_q(format="csv"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith("\ufeff".encode())
    # Kassenprüfung ändert nichts
    assert auditor.post(f"{ACC}/bookings/finalize", json={"transaction_ids": []}).status_code == 403
    # Buchhaltung exportiert (Recht über das Präfix der Rolle)
    assert keeper.client.get(f"{REP}/evaluation/export", params=_q(format="pdf")).status_code == 200
    actions = [
        e.details.get("report") for e in db.scalars(select(AuditEntry).where(AuditEntry.action == "reports.exported"))
    ]
    assert actions == ["evaluation", "evaluation"]


# -------------------------------------------------------------------------------- Auswertung (V-A-01, AT-11)


def test_evaluation_sums_without_double_counting(keeper):  # noqa: ANN001, F811
    _setup_cash(keeper)
    s = keeper.client
    ev = s.get(f"{REP}/evaluation", params=_q()).json()
    # Teilpositionen: Ausgaben 50 + 40 + 30 + 10, Einnahme 40; nicht zugeordnet 20 + 5; Storno-Paar neutral
    assert (ev["classified"]["income"], ev["classified"]["expense"]) == ("40.00", "130.00")
    assert (ev["unassigned"]["expense"], ev["unassigned"]["count"]) == ("25.00", 2)
    # Storno-Paar neutral: Original im Zeitraum, Storno-Buchung am 15.03. (heute) danach
    assert ev["neutral_count"] == 1
    assert s.get(f"{REP}/evaluation", params=_q(date_to="2027-03-15")).json()["neutral_count"] == 2
    # Gesamtsaldo entspricht der Summe aller nicht neutralen Umsätze (−120 + 40 − 20 − 15)
    assert ev["total"]["balance"] == "-115.00"
    codes = [n["code"] for n in ev["nodes"]]
    assert codes == ["E10", "A10"]
    a10 = ev["nodes"][1]
    assert [t["code"] for t in a10["children"]] == ["A10.01", "A10.02", "A10.03"]
    assert a10["children"][2]["sums"] == {"income": "0.00", "expense": "40.00", "balance": "-40.00", "count": 2}
    assert ev["report_basis"].startswith("Teilpositionen") and "Buchungstag" in ev["date_basis"]

    # Filter auf Klassifikation: nicht zugeordnete Beträge passen nie
    t = a10["children"][2]
    by_type = s.get(f"{REP}/evaluation", params=_q(type_id=t["id"])).json()
    assert by_type["unassigned"] is None and by_type["classified"]["expense"] == "40.00"
    income = s.get(f"{REP}/evaluation", params=_q(direction="income")).json()
    assert (income["total"]["income"], income["total"]["expense"]) == ("40.00", "0.00")
    # Zeitraum: nur Februar
    feb = s.get(f"{REP}/evaluation", params=_q(date_from="2027-02-01")).json()
    assert (feb["classified"]["expense"], feb["unassigned"]["expense"]) == ("10.00", "25.00")

    # Aufklappen bis zur Teilposition
    purpose = t["children"][0]
    rows = s.get(f"{REP}/evaluation/rows", params=_q(purpose_id=purpose["id"])).json()
    assert sorted(r["amount"] for r in rows["rows"]) == ["-10.00", "-30.00"] and rows["truncated"] is False
    assert {r["position"] for r in rows["rows"]} == {1, 3}
    rest = s.get(f"{REP}/evaluation/rows", params=_q(unassigned="true")).json()["rows"]
    assert sorted(r["amount"] for r in rest) == ["-20.00", "-5.00"]
    assert s.get(f"{REP}/evaluation", params=_q(date_to="2026-12-31")).status_code == 400


def test_evaluation_status_and_receipt_filters(keeper):  # noqa: ANN001, F811
    _, txs = _setup_cash(keeper)
    s = keeper.client
    _finalize_tx(keeper, txs["fee"])
    fin = s.get(f"{REP}/evaluation", params=_q(status="finalized")).json()
    assert (fin["total"]["income"], fin["total"]["expense"]) == ("40.00", "0.00")
    partial = s.get(f"{REP}/evaluation", params=_q(status="partial")).json()
    assert (partial["classified"]["expense"], partial["unassigned"]["expense"]) == ("10.00", "5.00")
    missing = s.get(f"{REP}/missing-receipts", params=_q()).json()
    # Storno-Paar braucht keinen Beleg
    assert len(missing) == 4 and all(r["amount"] != "-99.00" for r in missing)
    r = s.get(f"{REP}/missing-receipts/export", params=_q(format="csv"))
    assert r.status_code == 200 and "Fehlende Belege" in r.content.decode("utf-8-sig")
    assert _pdf_text(s.get(f"{REP}/missing-receipts/export", params=_q(format="pdf")).content).count("Fehlende Belege")


# ---------------------------------------------------------------------------------- Jahresübersicht (V-A-02)


def test_year_overview(keeper):  # noqa: ANN001, F811
    _setup_cash(keeper)
    s = keeper.client
    years = s.get(f"{REP}/fiscal-years").json()
    assert years[0] == {"year": 2027, "date_from": "2027-01-01", "date_to": "2027-12-31", "closed": False}
    yo = s.get(f"{REP}/year", params={"year": 2027}).json()
    assert len(yo["months"]) == 12 and yo["months"][0] == "2027-01-01"
    assert [x["label"] for x in yo["income"]] == ["E10 Mitgliedsbeiträge"]
    labels = [x["label"] for x in yo["expense"]]
    assert labels == ["A10 Verwaltung", "nicht zugeordnet"]
    assert yo["expense"][0]["months"][:2] == ["120.00", "10.00"]
    assert yo["expense"][1]["months"][:2] == ["0.00", "25.00"]
    assert yo["balance"][:3] == ["-80.00", "-35.00", "0.00"]
    csv_text = s.get(f"{REP}/year/export", params={"year": 2027, "format": "csv"}).content.decode("utf-8-sig")
    assert "Summe Ausgaben" in csv_text and "120,00" in csv_text
    assert "Jahresübersicht" in _pdf_text(s.get(f"{REP}/year/export", params={"year": 2027, "format": "pdf"}).content)


# ----------------------------------------------------------------------- interne Umsatzübersicht (V-D-02, AT-09)


def test_account_overview_day_month_and_gaps(keeper):  # noqa: ANN001, F811
    kasse = _account(keeper)
    s = keeper.client
    _entry(keeper, kasse, "50.00", "2027-01-10", "Einnahme fiktiv")
    _entry(keeper, kasse, "-30.00", "2027-01-20", "Ausgabe fiktiv")
    _entry(keeper, kasse, "-10.00", "2027-02-05", "Ausgabe Februar")
    url = f"{REP}/account-overview"
    day = s.get(url, params={"account_id": kasse["id"], "date_from": "2027-01-20", "date_to": "2027-01-20"}).json()
    assert (day["opening"], day["closing"], len(day["rows"])) == ("150.00", "120.00", 1)
    jan = s.get(url, params={"account_id": kasse["id"], "date_from": "2027-01-01", "date_to": "2027-01-31"}).json()
    assert (jan["opening"], jan["income"], jan["expense"], jan["closing"]) == ("100.00", "50.00", "30.00", "120.00")
    assert [r["balance"] for r in jan["rows"]] == ["150.00", "120.00"] and jan["warnings"] == []
    # Zeitraum vor dem Anfangsdatum: deutlicher Hinweis, Übersicht beginnt am Anfangsdatum
    early = s.get(url, params={"account_id": kasse["id"], "date_from": "2026-12-15", "date_to": "2027-01-15"}).json()
    assert early["effective_from"] == "2027-01-01" and early["opening"] == "100.00"
    assert "Anfangssaldo vor dem 01.01.2027 unbekannt" in early["warnings"][0]
    future = s.get(url, params={"account_id": kasse["id"], "date_from": "2027-03-01", "date_to": "2027-03-31"}).json()
    assert any("über heute" in w for w in future["warnings"])
    before = s.get(url, params={"account_id": kasse["id"], "date_from": "2026-01-01", "date_to": "2026-06-30"}).json()
    assert before["opening"] is None and before["rows"] == []

    exp = f"{url}/export"
    params = {"account_id": kasse["id"], "date_from": "2027-01-01", "date_to": "2027-01-31"}
    text = _pdf_text(s.get(exp, params={**params, "format": "pdf"}).content)
    assert "Interne Umsatzübersicht – kein Bank-Original" in text and "Seite 1 von 1" in text
    csv_text = s.get(exp, params={**params, "format": "csv"}).content.decode("utf-8-sig")
    assert csv_text.splitlines()[0] == '"Interne Umsatzübersicht – kein Bank-Original"'


def test_bank_overview_statement_gaps_and_balances(db, keeper):  # noqa: ANN001, F811
    acc_json = _account(keeper, kind="bank", name="Girokonto fiktiv", iban="DE02120300000000202051")
    acc = db.get(FinanceAccount, acc_json["id"])
    url = f"{REP}/account-overview"
    params = {"account_id": acc.id, "date_from": "2027-01-01", "date_to": "2027-02-28"}
    none = keeper.client.get(url, params=params).json()
    assert any("noch kein Kontoauszug" in w for w in none["warnings"])
    imp = StatementImport(
        account_id=acc.id,
        format="camt.053",
        file_name="fiktiv.xml",
        source_data=b"fiktiv",
        file_sha256="0" * 64,
        file_size=1,
        status="applied",
        applied_at=datetime(2027, 2, 2, tzinfo=UTC),
        summary={
            "statements": [
                {
                    "opening_date": "2027-01-01",
                    "closing_date": "2027-01-31",
                    "opening_balance": "100.00",
                    "closing_balance": "125.00",
                },
                {"opening_date": "2027-01-01", "closing_date": "2027-01-15", "closing_balance": "999.00"},
            ]
        },
    )
    db.add(imp)
    db.flush()
    db.add(
        AccountTransaction(
            account_id=acc.id,
            booking_date=date(2027, 1, 12),
            amount=Decimal("25.00"),
            counterparty_name="Erika Probe",
            purpose="Beitrag fiktiv",
            source="import",
            import_id=imp.id,
            end_to_end_id="E2E-FIKTIV-1",
        )
    )
    db.commit()
    ov = keeper.client.get(url, params=params).json()
    assert ov["rows"][0]["reference"] == "E2E-FIKTIV-1" and ov["closing"] == "125.00"
    assert any("Kein übernommener Kontoauszug für: 01.02.2027 bis 28.02.2027" in w for w in ov["warnings"])
    assert any("Saldo laut Kontoauszug zum 15.01.2027: 999,00 €, berechnet: 125,00 €" in w for w in ov["warnings"])
    assert ov["confirmed"] == ["Saldo zum 31.01.2027 stimmt mit dem Kontoauszug überein (125,00 €)."]
    # Kassenbericht nur für Barkassen
    cash = keeper.client.get(f"{REP}/cash-report", params=params)
    assert cash.status_code == 400


# ------------------------------------------------------------------------------------ Kassenbericht (P-14)


def test_cash_report_pdf(keeper):  # noqa: ANN001, F811
    kasse = _account(keeper)
    tx = _entry(keeper, kasse, "-12.50", "2027-01-10", "Briefmarken fiktiv").json()
    assert _book(keeper, tx, "A10.01").status_code == 200
    _finalize_tx(keeper, tx)
    params = {"account_id": kasse["id"], "date_from": "2027-01-01", "date_to": "2027-01-31"}
    rep = keeper.client.get(f"{REP}/cash-report", params=params).json()
    assert rep["rows"][0]["receipt_number"] == "2027-KASSE-0001" and rep["closing"] == "87.50"
    text = _pdf_text(keeper.client.get(f"{REP}/cash-report/export", params=params).content)
    flat = text.replace("\n", "")  # Zeilenumbrüche in schmalen Spalten
    for needle in ("Kassenbericht", "2027-KASSE-0001", "Kassenwart/in", "Kassenprüfer/in", "87,50"):
        assert needle in flat


# --------------------------------------------------------------------- Export für die Kassenprüfung (P-7, P-12)


def test_audit_export_requires_closed_year(db, keeper):  # noqa: ANN001, F811
    s = keeper.client
    r = s.post(
        f"{FIN}/accounts",
        json={"kind": "cash", "name": "Kasse 2026", "opening_balance": "50.00", "opening_date": "2026-01-01"},
    )
    kasse = r.json()
    a = _entry(keeper, kasse, "-20.00", "2026-03-10", "Material fiktiv").json()
    b = _entry(keeper, kasse, "30.00", "2026-09-10", "Spende fiktiv").json()
    _split(keeper, a, [("A10.01", "-15.00"), ("A10.02", "-5.00")])
    assert _book(keeper, b, "E20.01").status_code == 200
    _finalize_tx(keeper, a, b)

    status = s.get(f"{REP}/audit-export", params={"year": 2026}).json()
    assert status["closed"] is False
    blocked = s.get(f"{REP}/audit-export/export", params={"year": 2026, "format": "csv"})
    assert blocked.status_code == 400 and blocked.json()["code"] == "fiscal_year_open"
    # Zwei lückenlose Teilzeiträume gelten als Abschluss des Geschäftsjahres
    for span in (("2026-01-01", "2026-06-30"), ("2026-07-01", "2026-12-31")):
        r = s.post(f"{ACC}/periods", json={"date_from": span[0], "date_to": span[1], "balances_confirmed": True})
        assert r.status_code == 201, r.text
        if span[0] == "2026-01-01":
            assert s.get(f"{REP}/audit-export", params={"year": 2026}).json()["closed"] is False
    assert s.get(f"{REP}/audit-export", params={"year": 2026}).json()["closed"] is True

    csv_text = s.get(f"{REP}/audit-export/export", params={"year": 2026, "format": "csv"}).content.decode("utf-8-sig")
    lines = csv_text.splitlines()
    header = next(i for i, ln in enumerate(lines) if ln.startswith('"Konto";"Buchungstag"'))
    body = lines[header + 1 :]
    assert len(body) == 3  # zwei Teilpositionen + eine
    assert '"2026-KASSE-0001"' in body[0] and '"-15,00"' in body[0] and '"festgeschrieben"' in body[0]
    assert a["id"] in body[0] and '"2026-KASSE-0002"' in body[2]
    text = _pdf_text(s.get(f"{REP}/audit-export/export", params={"year": 2026, "format": "pdf"}).content)
    assert "Export für die Kassenprüfung" in text and "Kasse 2026" in text and "60,00" in text
