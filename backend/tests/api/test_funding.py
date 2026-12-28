"""Förderprojekte (Phase 0.5.4, V-D-03, V-D-04, AT-10, P-13).

Ausschließlich erfundene Fördergeber, Gegenparteien, Beträge und erzeugte Dateien (V-X-04). Braucht ClamAV
(Virenprüfung beim Upload der Belege).
"""

import csv
import hashlib
import io
import zipfile
from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AccountTransaction, AuditEntry, Document
from tests.api.test_ledger import (  # noqa: F401 – Fixtures und Hilfen
    ACC,
    _account,
    _entry,
    _tree,
    _type,
    fixed_today,
    keeper,
    today,
)
from tests.conftest import clamav_available, login, make_role, make_user
from tests.unit.test_receipt_files import tiny_png

FUND = f"{ACC}/funding"
DOCS = f"{ACC}/documents"
IBAN = "DE02120300000000202051"


@pytest.fixture(autouse=True)
def _scanner(monkeypatch, today):  # noqa: ANN001, ANN202, F811
    if not clamav_available():
        pytest.skip("ClamAV nicht erreichbar")
    monkeypatch.setattr("app.services.funding.berlin_today", lambda: today)
    monkeypatch.setattr("app.services.reports.berlin_today", lambda: today)


def _pdf(n: int) -> bytes:
    """Unterschiedliche, leere PDF-Dateien (andere Prüfsumme je n)."""
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.add_metadata({"/Title": f"fiktiv {n}"})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _upload(s, data: bytes, name: str, **form):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(DOCS, files={"file": (name, data)}, data={k: str(v) for k, v in form.items()})
    assert r.status_code == 201, r.text
    return r.json()


def _project(s, code: str = "FP1", funding: bool = True):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{ACC}/projects",
        json={"code": code, "name": f"Projekt {code} fiktiv", "is_funding": funding,
              "starts_on": "2027-01-01", "ends_on": "2027-12-31"},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    return next(p for p in r.json()["projects"] if p["code"] == code)


def _save(s, prj_id: str, version: int, **body):  # noqa: ANN001, ANN003, ANN202
    return s.client.put(f"{FUND}/projects/{prj_id}", json={"version": version, **body})


def _book(s, tx_id: str, parts):  # noqa: ANN001, ANN202
    """parts = [(Code, Betrag mit Vorzeichen, Projekt-ID oder None)]."""
    tree = _tree(s)
    splits = []
    for code, amount, prj in parts:
        c, t, p = _type(tree, code)
        splits.append({"amount": amount, "category_id": c["id"], "type_id": t["id"], "purpose_id": p["id"],
                       "project_id": prj})  # fmt: skip
    r = s.client.put(f"{ACC}/bookings/{tx_id}", json={"splits": splits, "version": None})
    assert r.status_code == 200, r.text


def _bank_tx(db, acc_id: str, day: date, amount: str, purpose: str):  # noqa: ANN001, ANN202
    tx = AccountTransaction(
        account_id=acc_id, booking_date=day, amount=Decimal(amount), purpose=purpose,
        counterparty_name="Muster GmbH fiktiv", bank_reference=f"REF-FIKTIV-{purpose[:6]}",
    )  # fmt: skip
    db.add(tx)
    db.commit()
    return str(tx.id)


def _type_id(s, code: str) -> str:  # noqa: ANN001
    return _type(_tree(s), code)[1]["id"]


# ------------------------------------------------------------------------------------------- Stammdaten


def test_master_data_and_rights(db, client_factory, keeper):  # noqa: ANN001, F811
    """Förderangaben nur für Förderprojekte, Pflichtangaben, Versionsprüfung; Rechte für Ansehen und Export."""
    fp = _project(keeper)
    plain = _project(keeper, "PA", funding=False)
    items = keeper.client.get(f"{FUND}/projects").json()
    assert [p["code"] for p in items] == ["FP1"]
    assert keeper.client.get(f"{FUND}/projects/{plain['id']}").status_code == 404

    detail = keeper.client.get(f"{FUND}/projects/{fp['id']}").json()
    r = _save(keeper, fp["id"], detail["version"], funder="")
    assert r.status_code == 400
    assert set(r.json()["field_errors"]) == {"funder", "budget"}
    r = _save(keeper, fp["id"], detail["version"], funder="Stiftung Muster, fiktiv", file_reference="AZ-FIKTIV-1",
              budget="1000.00", own_share="100.00", report_date="2027-03-14",
              eligible_type_ids=[_type_id(keeper, "A10.03")])  # fmt: skip
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["funder"] == "Stiftung Muster, fiktiv"
    assert saved["budget"] == "1000.00"
    assert saved["eligible_type_ids"] == [_type_id(keeper, "A10.03")]
    assert saved["default_to"] == "2027-03-14"
    assert _save(keeper, fp["id"], detail["version"], funder="X", budget="1").status_code == 409
    # Version steigt auch, wenn sich nur die förderfähigen Arten ändern
    r = _save(keeper, fp["id"], saved["version"], funder="Stiftung Muster, fiktiv", file_reference="AZ-FIKTIV-1",
              budget="1000.00", own_share="100.00", report_date="2027-03-14", eligible_type_ids=[])  # fmt: skip
    assert r.status_code == 200 and r.json()["version"] > saved["version"]

    make_role(db, "nur_lesen", ["accounting.read"])
    make_user(db, "lese.foerder", roles=["nur_lesen"])
    reader = login(client_factory(), "lese.foerder")
    assert reader.client.get(f"{FUND}/projects/{fp['id']}/overview").status_code == 200
    assert _save(reader, fp["id"], r.json()["version"], funder="X", budget="1").status_code == 403
    assert reader.client.get(f"{FUND}/projects/{fp['id']}/export").status_code == 403
    make_user(db, "ohne.recht")
    other = login(client_factory(), "ohne.recht")
    assert other.client.get(f"{FUND}/projects").status_code == 403


# ----------------------------------------------------------------------------------------------- AT-10


def _setup(db, keeper):  # noqa: ANN001, ANN202, F811
    """Förderprojekt mit Teilbeträgen aus Kasse und Bank; ein Bankumsatz ohne Kontoauszug (AT-10)."""
    fp = _project(keeper)
    detail = keeper.client.get(f"{FUND}/projects/{fp['id']}").json()
    r = _save(keeper, fp["id"], detail["version"], funder="Stiftung Muster, fiktiv", budget="1000.00",
              own_share="100.00", eligible_type_ids=[_type_id(keeper, "A10.03")])  # fmt: skip
    assert r.status_code == 200, r.text
    kasse = _account(keeper)
    bank = _account(keeper, kind="bank", name="Girokonto fiktiv", iban=IBAN)
    # Kasse: 120 € aufgeteilt, nur 80 € gehören zum Projekt
    cash = _entry(keeper, kasse, "-120.00", "2027-01-20", "Telefon fiktiv").json()
    _book(keeper, cash["id"], [("A10.03", "-80.00", fp["id"]), ("A10.01", "-40.00", None)])
    _upload(keeper, tiny_png() + b"q1", "quittung.png", transaction_id=cash["id"])
    # Bank: Einnahme der Stiftung, zwei Ausgaben; nur Januar hat einen Kontoauszug
    inc = _bank_tx(db, bank["id"], date(2027, 1, 5), "500.00", "Zuschuss fiktiv")
    exp1 = _bank_tx(db, bank["id"], date(2027, 1, 25), "-50.00", "Material fiktiv")
    exp2 = _bank_tx(db, bank["id"], date(2027, 2, 10), "-200.00", "Honorar fiktiv")
    _book(keeper, inc, [("E20.01", "500.00", fp["id"])])
    _book(keeper, exp1, [("A10.03", "-50.00", fp["id"])])
    _book(keeper, exp2, [("A10.02", "-200.00", fp["id"])])
    _upload(keeper, _pdf(1), "zuschuss.pdf", doc_type="payment_proof", transaction_id=inc)
    _upload(keeper, _pdf(2), "rechnung-material.pdf", doc_type="invoice", number="RE-1", transaction_id=exp1)
    _upload(keeper, _pdf(3), "rechnung-honorar.pdf", doc_type="invoice", number="RE-2", transaction_id=exp2)
    jan = _upload(keeper, _pdf(4), "auszug-januar.pdf", doc_type="bank_statement", account_id=bank["id"],
                  statement_number="1", period_from="2027-01-01", period_to="2027-01-31")  # fmt: skip
    return fp, bank, jan, {"cash": cash["id"], "inc": inc, "exp1": exp1, "exp2": exp2}


def test_at10_overview(db, keeper):  # noqa: ANN001, F811
    """Projektbetrag aus Teilpositionen ohne Doppelzählung; fehlender Auszug markiert; Förderfähigkeit als Hinweis."""
    fp, bank, _jan, tx = _setup(db, keeper)
    ov = keeper.client.get(f"{FUND}/projects/{fp['id']}/overview", params={"date_to": "2027-03-14"}).json()
    assert ov["date_from"] == "2027-01-01"
    assert len(ov["rows"]) == 4
    assert ov["income"] == "500.00"
    assert ov["expense"] == "330.00"  # 80 aus der Kasse (nicht 120), 50 und 200 von der Bank
    assert ov["balance"] == "170.00"
    assert ov["budget_remaining"] == "670.00"
    assert ov["complete"] is False
    assert ov["missing_count"] == 1
    by_tx = {r["transaction_id"]: r for r in ov["rows"]}
    assert by_tx[tx["exp2"]]["missing"] == ["Kontoauszug fehlt"]
    assert by_tx[tx["exp1"]]["missing"] == []
    assert by_tx[tx["cash"]]["missing"] == []  # Kasse: Kassenbuch ist der Zahlungsnachweis
    assert by_tx[tx["cash"]]["amount"] == "-80.00" and by_tx[tx["cash"]]["tx_amount"] == "-120.00"
    assert by_tx[tx["exp2"]]["eligible"] is False and by_tx[tx["exp1"]]["eligible"] is True
    assert by_tx[tx["inc"]]["eligible"] is None
    assert ov["not_eligible"] == 1
    assert ov["not_finalized"] == 4
    assert ov["period_closed"] is False
    # Auszug für Februar nachgereicht: vollständig
    _upload(keeper, _pdf(5), "auszug-februar.pdf", doc_type="bank_statement", account_id=bank["id"],
            statement_number="2", period_from="2027-02-01", period_to="2027-02-28")  # fmt: skip
    ov = keeper.client.get(f"{FUND}/projects/{fp['id']}/overview", params={"date_to": "2027-03-14"}).json()
    assert ov["complete"] is True and ov["missing_count"] == 0
    # Zeitraum eingrenzen
    ov = keeper.client.get(
        f"{FUND}/projects/{fp['id']}/overview", params={"date_from": "2027-02-01", "date_to": "2027-02-28"}
    ).json()
    assert [r["amount"] for r in ov["rows"]] == ["-200.00"]
    bad = keeper.client.get(f"{FUND}/projects/{fp['id']}/overview", params={"date_from": "2027-03-01",
                                                                           "date_to": "2027-02-01"})  # fmt: skip
    assert bad.status_code == 400
    summary = keeper.client.get(f"{FUND}/projects").json()[0]
    assert summary["expense"] == "330.00" and summary["missing"] == 0


def test_package_manifest_and_redacted_copy(db, keeper):  # noqa: ANN001, F811
    """Nachweispaket mit Originalen, Manifest und Prüfsummen; unvollständig gekennzeichnet; geschwärzte Kopie."""
    fp, _bank, jan, tx = _setup(db, keeper)
    notice = _upload(keeper, _pdf(6), "bescheid.pdf", doc_type="funding_notice", number="AZ-FIKTIV-1")
    r = keeper.client.post(f"{FUND}/projects/{fp['id']}/documents", json={"document_id": notice["id"]})
    assert r.status_code == 200 and len(r.json()["documents"]) == 1
    # abgelegte Unterlage steht nicht im Belegeingang und lässt sich nicht mehr verwerfen
    inbox = keeper.client.get(DOCS, params={"status": "inbox"}).json()["items"]
    assert notice["id"] not in {d["id"] for d in inbox}
    assert keeper.client.get(f"{DOCS}/{notice['id']}").json()["discardable"] is False
    assert keeper.client.post(f"{FUND}/projects/{fp['id']}/documents",
                              json={"document_id": notice["id"]}).status_code == 400  # fmt: skip

    r = keeper.client.get(f"{FUND}/projects/{fp['id']}/export", params={"date_to": "2027-03-14"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert {"00_Uebersicht.pdf", "01_Belegliste.csv", "MANIFEST.csv"} <= set(names)
    assert sum(n.startswith("Belege/") for n in names) == 4
    assert [n for n in names if n.startswith("Kontoauszuege/")] == ["Kontoauszuege/001_auszug-januar.pdf"]
    assert [n for n in names if n.startswith("Projektunterlagen/")] == ["Projektunterlagen/bescheid.pdf"]
    manifest = list(csv.reader(io.StringIO(zf.read("MANIFEST.csv").decode("utf-8-sig")), delimiter=";"))
    assert any("UNVOLLSTÄNDIG" in " ".join(row) for row in manifest)
    header = manifest.index(["Datei", "Art", "Beleg-ID", "Positionen", "Umsatz-IDs", "SHA-256", "Größe (Byte)",
                             "Hinweis"])  # fmt: skip
    for row in manifest[header + 1 :]:
        assert hashlib.sha256(zf.read(row[0])).hexdigest() == row[5]
    statement_row = next(row for row in manifest if row and row[0].startswith("Kontoauszuege/"))
    assert statement_row[2] == jan["id"] and statement_row[7] == "Original"
    # Original unverändert im Paket
    orig = db.get(Document, jan["id"])
    assert hashlib.sha256(zf.read("Kontoauszuege/001_auszug-januar.pdf")).hexdigest() == orig.sha256
    text_pdf = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(zf.read("00_Uebersicht.pdf"))).pages)
    assert "Nachweise unvollständig" in text_pdf and "Kontoauszug fehlt" in text_pdf
    assert "Stiftung Muster, fiktiv" in text_pdf
    belegliste = zf.read("01_Belegliste.csv").decode("utf-8-sig")
    assert tx["exp2"] in belegliste and "-80,00" in belegliste and "-120,00" in belegliste
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "reports.exported").order_by(
        AuditEntry.id.desc())).first()  # fmt: skip
    assert entry.details["report"] == "funding" and entry.details["complete"] is False

    # Geschwärzte Kopie des Januar-Auszugs: nicht in der Belegliste, nicht verknüpfbar, im Paket gekennzeichnet
    copy = _upload(keeper, _pdf(7), "auszug-januar-geschwaerzt.pdf", redacted_of=jan["id"])
    assert copy["redacted_of_id"] == jan["id"] and copy["doc_type"] == "bank_statement" and copy["link_count"] == 0
    listed = keeper.client.get(DOCS).json()["items"]
    assert copy["id"] not in {d["id"] for d in listed}
    assert [c["id"] for c in keeper.client.get(f"{DOCS}/{jan['id']}").json()["redacted_copies"]] == [copy["id"]]
    r = keeper.client.post(f"{DOCS}/{copy['id']}/links", json={"transaction_id": tx["exp2"]})
    assert r.status_code == 400
    r = keeper.client.get(f"{FUND}/projects/{fp['id']}/export", params={"date_to": "2027-03-14", "redacted": "true"})
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert "Kontoauszuege/001_GESCHWAERZT_auszug-januar-geschwaerzt.pdf" in zf.namelist()
    manifest = zf.read("MANIFEST.csv").decode("utf-8-sig")
    assert "geschwärzte Kopie, Original intern" in manifest
    # Kopie der Kopie und Verweis ändern sind nicht möglich
    r = keeper.client.post(DOCS, files={"file": ("x.pdf", _pdf(8))}, data={"redacted_of": copy["id"]})
    assert r.status_code == 400
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE documents SET redacted_of_id = NULL WHERE id = :i"), {"i": copy["id"]})
        db.flush()
    db.rollback()

    # PDF und CSV einzeln; Unterlage mit Grund entfernen
    assert keeper.client.get(f"{FUND}/projects/{fp['id']}/export", params={"format": "pdf"}).content[:4] == b"%PDF"
    csv_r = keeper.client.get(f"{FUND}/projects/{fp['id']}/export", params={"format": "csv"})
    assert csv_r.headers["content-type"].startswith("text/csv")
    xlsx_r = keeper.client.get(f"{FUND}/projects/{fp['id']}/export", params={"format": "xlsx"})
    assert "spreadsheetml" in xlsx_r.headers["content-type"] and xlsx_r.content[:2] == b"PK"  # 0.7.0
    link_id = keeper.client.get(f"{FUND}/projects/{fp['id']}").json()["documents"][0]["id"]
    assert keeper.client.post(f"{FUND}/projects/{fp['id']}/documents/{link_id}/remove",
                              json={"reason": "x"}).status_code == 422  # fmt: skip
    r = keeper.client.post(f"{FUND}/projects/{fp['id']}/documents/{link_id}/remove", json={"reason": "falsch"})
    assert r.status_code == 200 and r.json()["documents"] == []
