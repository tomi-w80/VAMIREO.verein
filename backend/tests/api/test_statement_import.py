"""Dateiimport von Kontoauszügen (Phase 0.4.1, V-F-05): Probelauf, Dubletten, Vormerkungen, Kontoprüfung, Übernahme.

Nur erfundene Auszüge (tests/fixtures/bank) und Beispiel-IBAN aus Bankdokumentationen (V-X-04). Keine Verbindung zu
einer Bank. Hochgeladene Dateien laufen durch die Virenprüfung (TA-X02); ohne ClamAV werden die Tests übersprungen,
in der CI ist ClamAV Pflicht.
"""

from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AccountTransaction, AuditEntry, FinanceAccount
from tests.api.test_finance import FIN, _invoice, _receivable, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import EICAR, clamav_available, login, make_role, make_user

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "bank"
OWN = "DE02120300000000202051"


@pytest.fixture(autouse=True)
def _scanner(monkeypatch, today):  # noqa: ANN001, ANN202, F811
    if not clamav_available():
        pytest.skip("ClamAV nicht erreichbar")
    monkeypatch.setattr("app.services.statement_import.berlin_today", lambda: today)


def _read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _bank(s, iban: str = OWN, opening_date: str = "2027-03-01", name: str = "Girokonto"):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts",
        json={"kind": "bank", "name": name, "iban": iban, "opening_balance": "1000.00", "opening_date": opening_date},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _upload(s, acc, name: str = "camt053_beispiel.xml", data: bytes | None = None):  # noqa: ANN001, ANN202
    return s.client.post(
        f"{FIN}/accounts/{acc['id']}/statement-imports",
        files={"file": (name, data if data is not None else _read(name), "application/octet-stream")},
    )


def _rows(s, imp, *actions: str) -> list[dict]:  # noqa: ANN001
    query = "&".join(f"action={a}" for a in actions)
    r = s.client.get(f"{FIN}/statement-imports/{imp['id']}/rows?{query}")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _apply(s, imp):  # noqa: ANN001, ANN202
    return s.client.post(f"{FIN}/statement-imports/{imp['id']}/apply", json={"version": imp["version"]})


def test_camt_import_preview_apply_and_duplicates(db, treasurer):  # noqa: ANN001, F811
    acc = _bank(treasurer)
    r = _upload(treasurer, acc)
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["format"] == "camt.053" and imp["status"] == "analyzed" and imp["errors"] == []
    assert imp["counts"]["new"] == 4 and imp["counts"]["pending"] == 1 and imp["counts"]["to_import"] == 4
    assert imp["statements"][0]["balance_ok"] is True and imp["statements"][0]["closing_balance"] == "1067.50"
    assert imp["balance_now"] == "1000.00" and imp["balance_after"] == "1067.50"
    assert imp["period"] == ["2027-03-02", "2027-03-05"]
    # Probelauf bucht nichts
    assert db.scalar(select(AccountTransaction).where(AccountTransaction.account_id == acc["id"])) is None
    pending = _rows(treasurer, imp, "pending")
    assert len(pending) == 1 and "Vormerkung" in pending[0]["messages"][0]
    assert "fingerprint" not in pending[0]["values"]

    r = _apply(treasurer, imp)
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "applied" and done["imported"] == 4 and done["has_source"] is True
    txs = treasurer.client.get(f"{FIN}/accounts/{acc['id']}/transactions").json()
    assert txs["account"]["balance"] == "1067.50"
    first = txs["items"][0]
    assert first["source"] == "import" and first["import_id"] == imp["id"]
    assert first["bank_reference"] == "2027030200001" and first["end_to_end_id"] == "R-2027-00001"
    assert first["counterparty_iban"] == "DE89370400440532013000" and first["booking_text"] == "GUTSCHR. UEBERWEISUNG"
    assert _apply(treasurer, done).status_code == 400  # abgeschlossen
    listed = treasurer.client.get(f"{FIN}/accounts/{acc['id']}/statement-imports").json()
    assert [i["status"] for i in listed] == ["applied"]
    # Original unverändert herunterladbar
    src = treasurer.client.get(f"{FIN}/statement-imports/{imp['id']}/source")
    assert src.status_code == 200 and src.content == _read("camt053_beispiel.xml")

    # Dieselbe Datei erneut: alles Dubletten über die Bankreferenz, Hinweis auf die frühere Übernahme
    again = _upload(treasurer, acc).json()
    assert again["counts"]["duplicate"] == 4 and again["counts"]["to_import"] == 0
    assert any("bereits übernommen" in w for w in again["warnings"])
    assert "Bankreferenz 2027030200001" in _rows(treasurer, again, "duplicate")[0]["messages"][0]
    assert _apply(treasurer, again).json()["imported"] == 0

    # Derselbe Zeitraum als MT940 (ohne Bankreferenz): Fingerabdruck bzw. Tag und Betrag → vermutliche Dubletten
    mt = _upload(treasurer, acc, "mt940_beispiel.sta").json()
    assert mt["format"] == "mt940" and mt["errors"] == []
    assert mt["counts"]["possible_duplicate"] == 2 and mt["counts"]["new"] == 0
    rows = _rows(treasurer, mt, "possible_duplicate")
    assert "Verwendungszweck" in rows[0]["messages"][0]
    assert "Tag und Betrag" in rows[1]["messages"][0]
    # Einzeln freigeben: zählt dann zur Übernahme
    r = treasurer.client.put(
        f"{FIN}/statement-imports/{mt['id']}/rows/{rows[1]['id']}", json={"version": mt["version"], "include": True}
    )
    assert r.status_code == 200, r.text
    mt = r.json()
    assert mt["counts"]["to_import"] == 1 and mt["balance_after"] == "1055.00"
    assert _apply(treasurer, mt).json()["imported"] == 1
    actions = {e.action for e in db.scalars(select(AuditEntry))}
    assert {"finance.statement_uploaded", "finance.statement_applied", "finance.statement_downloaded"} <= actions


def test_account_checks_dates_and_virus(db, treasurer):  # noqa: ANN001, F811
    other = _bank(treasurer, iban="DE89370400440532013000", name="Sparkonto")
    wrong = _upload(treasurer, other).json()
    assert wrong["errors"] and "DE02 1203 0000 0000 2020 51" in wrong["errors"][0]
    r = _apply(treasurer, wrong)
    assert r.status_code == 400 and "Fehler" in r.json()["message"]
    # MT940 mit Bankleitzahl/Konto statt IBAN wird ebenfalls geprüft
    assert "12030000/202051" in _upload(treasurer, other, "mt940_beispiel.sta").json()["errors"][0]

    late = _bank(treasurer, opening_date="2027-03-04", name="Giro neu")
    imp = _upload(treasurer, late).json()
    assert imp["counts"]["outside"] == 3 and imp["counts"]["new"] == 1
    assert "Anfangsdatum" in _rows(treasurer, imp, "outside")[0]["messages"][0]

    cash = treasurer.client.post(
        f"{FIN}/accounts", json={"kind": "cash", "name": "Kasse", "opening_date": "2027-01-01"}
    ).json()
    r = _upload(treasurer, cash)
    assert r.status_code == 400 and "Bankkonten" in r.json()["message"]
    r = _upload(treasurer, late, "virus.xml", EICAR)
    assert r.status_code == 400 and r.json()["code"] == "virus_found"
    r = _upload(treasurer, late, "leer.xml", b"<Document><Unbekannt/></Document>")
    assert r.status_code == 400 and "CAMT" in r.json()["message"]
    assert "finance.statement_rejected" in {e.action for e in db.scalars(select(AuditEntry))}


def test_csv_mapping_profile_and_discard(db, treasurer):  # noqa: ANN001, F811
    acc = _bank(treasurer)
    imp = _upload(treasurer, acc, "csv_beispiel.csv").json()
    assert imp["format"] == "csv" and imp["needs_mapping"] is False
    assert imp["csv_mapping"]["columns"]["booking_date"] == "Buchungstag"
    assert "Betrag" in imp["headers"] and imp["csv_fields"]["amount"].startswith("Betrag")
    assert imp["counts"]["new"] == 2 and imp["counts"]["pending"] == 1

    # Unbrauchbare Zuordnung: keine Vorschau, Übernahme gesperrt
    mapping = {**imp["csv_mapping"], "columns": {"purpose": "Verwendungszweck"}}
    r = treasurer.client.put(
        f"{FIN}/statement-imports/{imp['id']}/mapping", json={"version": imp["version"], "mapping": mapping}
    )
    assert r.status_code == 200, r.text
    imp = r.json()
    assert imp["needs_mapping"] is True and imp["counts"]["total"] == 0
    assert _apply(treasurer, imp).status_code == 400
    bad = {**mapping, "columns": {"booking_date": "Gibt es nicht", "amount": "Betrag"}}
    r = treasurer.client.put(
        f"{FIN}/statement-imports/{imp['id']}/mapping", json={"version": imp["version"], "mapping": bad}
    )
    assert "Gibt es nicht" in r.json()["errors"][0]
    imp = r.json()
    unknown = {**mapping, "columns": {"erfunden": "Betrag"}}
    assert (
        treasurer.client.put(
            f"{FIN}/statement-imports/{imp['id']}/mapping", json={"version": imp["version"], "mapping": unknown}
        ).status_code
        == 422
    )
    good = {**mapping, "columns": {"booking_date": "Buchungstag", "amount": "Betrag", "purpose": "Verwendungszweck",
                                   "status": "Info", "own_iban": "Auftragskonto"}}  # fmt: skip
    imp = treasurer.client.put(
        f"{FIN}/statement-imports/{imp['id']}/mapping", json={"version": imp["version"], "mapping": good}
    ).json()
    assert imp["counts"]["new"] == 2 and imp["errors"] == []
    stale = imp["version"] - 1
    assert treasurer.client.post(
        f"{FIN}/statement-imports/{imp['id']}/apply", json={"version": stale}
    ).status_code == 409  # fmt: skip
    assert _apply(treasurer, imp).json()["imported"] == 2
    # Zuordnung wird als Profil des Kontos gemerkt und beim nächsten Import vorgeschlagen
    profile = db.get(FinanceAccount, acc["id"]).csv_profile
    assert profile["columns"] == good["columns"]
    nxt = _upload(treasurer, acc, "csv_beispiel.csv").json()
    assert nxt["csv_mapping"]["columns"] == good["columns"]
    assert nxt["counts"]["duplicate"] == 0 and nxt["counts"]["possible_duplicate"] == 2

    # Verwerfen löscht Vorschau und Original; gebucht wird nichts
    r = treasurer.client.post(f"{FIN}/statement-imports/{nxt['id']}/discard", json={"version": nxt["version"]})
    assert r.status_code == 200 and r.json()["status"] == "discarded" and r.json()["has_source"] is False
    assert _rows(treasurer, nxt) == []
    assert treasurer.client.get(f"{FIN}/statement-imports/{nxt['id']}/source").status_code == 400


def test_stale_preview_is_recalculated(db, treasurer):  # noqa: ANN001, F811
    acc = _bank(treasurer)
    first = _upload(treasurer, acc).json()
    second = _upload(treasurer, acc).json()
    assert second["counts"]["new"] == 4
    assert _apply(treasurer, first).status_code == 200
    r = _apply(treasurer, second)
    assert r.status_code == 400 and r.json()["code"] == "stale_analysis"
    second = treasurer.client.get(f"{FIN}/statement-imports/{second['id']}").json()
    assert second["counts"]["duplicate"] == 4 and second["counts"]["to_import"] == 0
    assert _apply(treasurer, second).json()["imported"] == 0


def test_imported_payment_allocation_reversal_and_immutability(db, client_factory, treasurer, staff):  # noqa: ANN001, F811
    inv = _invoice(db, staff)
    acc = _bank(treasurer)
    imp = _upload(treasurer, acc).json()
    _apply(treasurer, imp)
    txs = treasurer.client.get(f"{FIN}/accounts/{acc['id']}/transactions").json()["items"]
    credit = next(t for t in txs if t["amount"] == "50.00")
    incoming = {o["id"] for o in treasurer.client.get(f"{FIN}/open-incoming").json()}
    assert credit["id"] in incoming
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": credit["id"], "invoice_id": inv["id"], "amount": "40.00"}
    )
    assert r.status_code == 201, r.text
    assert _receivable(treasurer, inv)["payment_status"] == "paid"

    # Importierte Umsätze sind unveränderlich; Korrektur nur per Storno (nicht bei zugeordneter Zahlung)
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE account_transactions SET purpose = 'x' WHERE id = :id"), {"id": credit["id"]})
    db.rollback()
    r = treasurer.client.post(f"{FIN}/transactions/{credit['id']}/reverse", json={"reason": "Falsches Konto"})
    assert r.status_code == 400 and "Zuordnung" in r.json()["message"]
    fee = next(t for t in txs if t["amount"] == "-12.50")
    # Kasse allein darf importierte Umsätze nicht stornieren
    make_role(db, "nur_kasse", ["finance.read", "finance.cash.write"])
    make_user(db, "kasse.nur", roles=["nur_kasse"], first_name="Klara")
    cashier = login(client_factory(), "kasse.nur")
    assert cashier.client.post(f"{FIN}/transactions/{fee['id']}/reverse", json={"reason": "x"}).status_code == 404
    r = treasurer.client.post(f"{FIN}/transactions/{fee['id']}/reverse", json={"reason": "Doppelt gebucht"})
    assert r.status_code == 201, r.text
    assert r.json()["amount"] == "12.50" and r.json()["counterparty_iban"] == "DE07200505500009876543"
    assert "finance.imported_transaction_reversed" in {e.action for e in db.scalars(select(AuditEntry))}


def test_rights(db, client_factory, staff, treasurer):  # noqa: ANN001, F811
    acc = _bank(treasurer)
    imp = _upload(treasurer, acc).json()
    assert staff.client.get(f"{FIN}/statement-imports/{imp['id']}").status_code == 403
    assert _upload(staff, acc).status_code == 403
    make_role(db, "pruefung_konten", ["finance.read"])
    make_user(db, "pruef.konto", roles=["pruefung_konten"], first_name="Paula")
    reader = login(client_factory(), "pruef.konto")
    detail = reader.client.get(f"{FIN}/statement-imports/{imp['id']}")
    assert detail.status_code == 200 and detail.json()["can_import"] is False
    assert reader.client.get(f"{FIN}/accounts/{acc['id']}/statement-imports").status_code == 200
    assert _upload(reader, acc).status_code == 403
    assert _apply(reader, imp).status_code == 403
    assert reader.client.post(
        f"{FIN}/statement-imports/{imp['id']}/discard", json={"version": imp["version"]}
    ).status_code == 403  # fmt: skip


def test_apply_blocked_in_closed_period(db, treasurer):  # noqa: ANN001, F811
    """Umsätze mit Buchungstag in einem abgeschlossenen Zeitraum werden nicht übernommen (0.5.1, P-7)."""
    from datetime import date

    from app.models import PeriodLock

    acc = _bank(treasurer)
    db.add(PeriodLock(date_from=date(2027, 3, 1), date_to=date(2027, 3, 3), balances=[]))
    db.commit()
    imp = _upload(treasurer, acc).json()
    r = _apply(treasurer, imp)
    assert r.status_code == 400 and r.json()["code"] == "period_locked"
    assert "2 Buchungstage" in r.json()["message"]
    assert db.scalar(select(AccountTransaction).where(AccountTransaction.account_id == acc["id"])) is None
