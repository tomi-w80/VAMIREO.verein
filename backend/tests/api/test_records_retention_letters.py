"""Löschliste für Buchhaltungsunterlagen: Mahnschreiben und Kontoauszug-Importe (0.9.3, LB-1, LB-2).

Ausschließlich erfundene Personen und Beispiel-IBANs (V-X-04); die Auszugsdatei stammt aus tests/fixtures/bank.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.core.time import to_berlin
from app.models import AccountTransaction, DunningLetter, StatementImport, StatementImportRow
from tests.api.test_dunning import DUN, _draft, _release, day  # noqa: F401 – Fixtures und Hilfen
from tests.api.test_finance import _invoice, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401 – Fixtures
from tests.api.test_records_retention import DEL, _counts, _execute, _records, clock, privacy_users  # noqa: F401
from tests.api.test_statement_import import _apply, _bank, _upload
from tests.conftest import clamav_available


def test_dunning_letter_and_statement_import(db, staff, treasurer, day, clock, privacy_users, monkeypatch):  # noqa: ANN001, F811
    if not clamav_available():
        pytest.skip("ClamAV nicht erreichbar")
    monkeypatch.setattr("app.services.statement_import.berlin_today", lambda: date(2027, 3, 17))
    one, two = privacy_users
    inv = _invoice(db, staff, "Mahnprobe")
    day(date(2027, 3, 17))
    letter = _draft(staff, [inv["recipient_contact_id"]]).json()[0]
    r = _release(staff, letter)
    assert r.status_code == 200, r.text
    released = r.json()
    acc = _bank(treasurer)
    imp = _upload(treasurer, acc).json()
    r = _apply(treasurer, imp)
    assert r.status_code == 200, r.text
    created = to_berlin(db.get(StatementImport, imp["id"]).created_at).year

    # Mahnschreiben und Umsätze aus 2027; der Import zählt nach seinem Anlagejahr
    clock(date(max(created, 2027) + 9, 1, 2))
    cand = _records(one, 2027)
    assert cand is not None
    counts = _counts(cand)
    assert counts["letters"] == 1 and counts["invoices"] == 1 and counts["transactions"] == 4
    if created == 2027:
        assert counts["imports"] == 1
    assert any("offenem Betrag" in b for b in cand["blockers"])  # die gemahnte Rechnung ist noch offen
    settle = {"invoice_id": inv["id"], "kind": "waiver", "amount": "40.00", "settled_on": "2027-03-17",
              "reason": "Härtefall, fiktiv"}  # fmt: skip
    assert treasurer.client.post("/api/internal/v1/finance/settlements", json=settle).status_code == 201
    cand = _records(one, 2027)
    if cand["blockers"]:
        pytest.fail(f"Unerwartete Sperre: {cand['blockers']}")
    done = _execute(one, two, 2027)
    assert done["result"]["letters"] == 1 and done["result"]["transactions"] == 4

    db.expire_all()
    dl = db.get(DunningLetter, letter["id"])
    assert dl.purged_at is not None and dl.contact_id is None and dl.pdf is None and dl.recipient_snapshot is None
    assert dl.number == released["number"] and dl.status == "released"
    assert staff.client.get(f"{DUN}/letters/{letter['id']}").status_code == 404
    txs = db.scalars(select(AccountTransaction).where(AccountTransaction.account_id == acc["id"])).all()
    assert txs and all(t.purged_at is not None and t.counterparty_iban is None for t in txs)
    if created == 2027:
        si = db.get(StatementImport, imp["id"])
        assert si.purged_at is not None and si.source_data is None
        rows = db.scalars(select(StatementImportRow).where(StatementImportRow.import_id == imp["id"])).all()
        assert rows and all(x.values == {} and x.messages == [] for x in rows)
