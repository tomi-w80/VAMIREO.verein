"""Löschliste für Buchhaltungsunterlagen: Lastschriftstapel (0.9.3, LB-1, LB-2).

Ausschließlich erfundene Personen, die Beispiel-Gläubiger-ID der Bundesbank und Beispiel-IBANs (V-X-04).
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.models import DirectDebitBatch, DirectDebitItem
from tests.api.test_direct_debits import (  # noqa: F401 – Fixtures und Hilfen
    CREDITOR_ID,
    DD,
    FIN,
    OWN_IBAN,
    _bank_account,
    _debit_invoice,
    _mark_sent,
    clock,
    members,
    staff,
    treasurer,
)
from tests.api.test_invoice_finalize import _org
from tests.api.test_records_retention import _counts, _execute, _records, privacy_users  # noqa: F401


@pytest.fixture
def privacy_day(monkeypatch):  # noqa: ANN001, ANN201
    def setter(d: date) -> None:
        monkeypatch.setattr("app.services.privacy.berlin_today", lambda: d)
        monkeypatch.setattr("app.api.internal.privacy.berlin_today", lambda: d)

    return setter


def test_cancelled_batch(db, members, staff, treasurer, clock, privacy_day, privacy_users):  # noqa: ANN001, F811
    one, two = privacy_users
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID)
    a = _debit_invoice(db, members, staff, "10.401", "Einzug")
    _mark_sent(db, a["id"])
    giro = _bank_account(treasurer)
    clock(date(2027, 2, 20))
    batch = treasurer.client.post(f"{DD}/batches", json={"creditor_account_id": giro["id"],
                                                         "collection_date": "2027-03-03",
                                                         "invoice_ids": [a["id"]]}).json()  # fmt: skip

    # Ein vorbereiteter Stapel sperrt das Jahr
    privacy_day(date(2036, 1, 2))
    cand = _records(one, 2027)
    assert any("Lastschriftstapel" in b for b in cand["blockers"])
    r = treasurer.client.post(f"{DD}/batches/{batch['id']}/cancel",
                              json={"version": batch["version"], "reason": "Falscher Termin, fiktiv"})  # fmt: skip
    assert r.status_code == 200, r.text
    settle = {"invoice_id": a["id"], "kind": "write_off", "amount": "40.00", "settled_on": "2027-02-20",
              "reason": "Uneinbringlich, fiktiv"}  # fmt: skip
    assert treasurer.client.post(f"{FIN}/settlements", json=settle).status_code == 201
    cand = _records(one, 2027)
    assert cand["blockers"] == [] and _counts(cand)["batches"] == 1

    done = _execute(one, two, 2027)
    assert done["result"]["batches"] == 1 and done["result"]["invoices"] == 1
    db.expire_all()
    b = db.get(DirectDebitBatch, batch["id"])
    assert b.purged_at is not None and b.file_encrypted is None and b.cancel_reason == "Bereinigt nach dem Löschkonzept"
    items = db.scalars(select(DirectDebitItem).where(DirectDebitItem.batch_id == batch["id"])).all()
    assert items and all(i.debtor_name == "" and i.iban_masked == "" and i.remittance == "" for i in items)
    assert str(items[0].amount) == "40.00"
