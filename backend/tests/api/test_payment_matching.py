"""Zuordnungsvorschläge und Umbuchungen (Phase 0.4.3, V-F-07, F-7, docs/KONZEPT_PHASE_0.4.md §7, K-23 bis K-30).

Vorschläge werden nie automatisch übernommen; übernommen wird nur ein Vorschlag, der beim Übernehmen noch genau so
besteht. Umbuchungen zwischen Vereinskonten zählen nicht als Einnahme oder Ausgabe. Ausschließlich erfundene Personen
und Beispiel-IBANs aus Bankdokumentationen (V-X-04); keine Verbindung zu einer Bank.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import AccountTransaction, AuditEntry, Contact, StatementImport
from tests.api.test_finance import FIN, _cash, _entry, _invoice, _receivable, today, treasurer  # noqa: F401
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401
from tests.conftest import login, make_role, make_user

OWN_IBAN = "DE02120300000000202051"  # Beispiel-IBAN, Vereinskonto
SECOND_IBAN = "DE02500105170137075030"  # Beispiel-IBAN, zweites Vereinskonto
MEMBER_IBAN = "DE89370400440532013000"  # Beispiel-IBAN aus Bankdokumentationen


def _bank_account(s, name: str = "Girokonto", iban: str = OWN_IBAN):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": name, "iban": iban, "opening_date": "2027-01-01"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _tx(db, account_id, amount: str, day: date, purpose: str = "", **extra) -> AccountTransaction:  # noqa: ANN001, ANN003
    """Importierter Umsatz (wie nach der Übernahme eines Kontoauszugs)."""
    imp = StatementImport(
        account_id=account_id, format="csv", file_name="test.csv", file_sha256="0" * 64, file_size=1,
        source_data=b"x", status="applied", summary={},
    )  # fmt: skip
    db.add(imp)
    db.flush()
    tx = AccountTransaction(
        account_id=account_id, booking_date=day, value_date=day, amount=Decimal(amount), purpose=purpose,
        source="import", import_id=imp.id, counterparty_name="Erika Probe", **extra,
    )  # fmt: skip
    db.add(tx)
    db.commit()
    return tx


def _suggestions(s, only: str = "with"):  # noqa: ANN001, ANN202
    r = s.client.get(f"{FIN}/suggestions", params={"only": only})
    assert r.status_code == 200, r.text
    return r.json()


def _row(rows, tx):  # noqa: ANN001, ANN202
    return next(r for r in rows if r["transaction_id"] == str(tx.id))


# ------------------------------------------------------------------------------------------------ Vorschläge


def test_invoice_number_suggestion_accept_once_and_audit(db, staff, treasurer, today):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Vorschlag")
    acc = _bank_account(treasurer)
    tx = _tx(db, acc["id"], "40.00", date(2027, 3, 10), f"Beitrag {inv['number']} Erika Vorschlag")
    noise = _tx(db, acc["id"], "40.00", date(2027, 3, 11), "Spende ohne Bezug")

    row = _row(_suggestions(treasurer), tx)
    best = row["suggestions"][0]
    assert best["confidence"] == "sure" and not best["ambiguous"]
    assert best["allocations"][0]["invoice_id"] == inv["id"] and best["total"] == "40.00"
    assert "Rechnungsnummer im Verwendungszweck" in best["reasons"]
    # Betrag allein ist kein Vorschlag; der Umsatz steht unter „ohne Vorschlag“
    assert str(noise.id) not in [r["transaction_id"] for r in _suggestions(treasurer)]
    assert str(noise.id) in [r["transaction_id"] for r in _suggestions(treasurer, "without")]
    assert [r["transaction_id"] for r in _suggestions(treasurer, "sure")] == [str(tx.id)]

    # Vorschläge zu einer Rechnung (Dialog „Zahlung zuordnen“)
    r = treasurer.client.get(f"{FIN}/suggestions/invoice/{inv['id']}")
    assert r.status_code == 200 and [x["transaction_id"] for x in r.json()] == [str(tx.id)]

    r = treasurer.client.post(f"{FIN}/suggestions/accept", json={"keys": [best["key"]]})
    assert r.status_code == 200 and r.json() == {"allocations": 1}
    assert _receivable(treasurer, inv)["payment_status"] == "paid"
    # Ein zweites Übernehmen desselben Vorschlags schlägt fehl (besteht nicht mehr)
    again = treasurer.client.post(f"{FIN}/suggestions/accept", json={"keys": [best["key"]]})
    assert again.status_code == 400 and "neu laden" in again.json()["message"]
    entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "receivables.suggestion_accepted"))
    assert entry is not None and entry.details["confidence"] == "sure"
    assert entry.details["signals"] == ["invoice_number", "amount_exact"]


def test_member_number_iban_partial_and_tampered_key(db, staff, treasurer, today):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Teilzahler")
    contact = db.get(Contact, inv["contact_id"])
    contact.number = "10.081"
    db.commit()
    r = staff.client.post(
        f"/api/internal/v1/members/{inv['contact_id']}/bank-accounts",
        json={"iban": MEMBER_IBAN, "account_holder": "Erika Teilzahler"},
    )
    assert r.status_code == 201, r.text
    acc = _bank_account(treasurer)
    part = _tx(db, acc["id"], "15.00", date(2027, 3, 10), "Mitglied 10081 Rate 1", counterparty_iban=MEMBER_IBAN)

    best = _row(_suggestions(treasurer), part)["suggestions"][0]
    assert best["allocations"][0]["amount"] == "15.00" and best["confidence"] == "likely"
    assert best["reasons"][:2] == [
        "Mitglieds- bzw. Debitorennummer im Verwendungszweck",
        "IBAN des Zahlers ist beim Mitglied hinterlegt",
    ]
    assert _row(_suggestions(treasurer), part)["counterparty_iban_masked"] == "DE89 … 3000"
    # Ein veränderter Vorschlag (anderer Betrag) wird abgelehnt
    tampered = best["key"].replace(":15.00", ":40.00")
    r = treasurer.client.post(f"{FIN}/suggestions/accept", json={"keys": [tampered]})
    assert r.status_code == 400
    assert treasurer.client.post(f"{FIN}/suggestions/accept", json={"keys": [best["key"]]}).status_code == 200
    rec = _receivable(treasurer, inv)
    assert rec["payment_status"] == "partial" and rec["open_amount"] == "25.00"


def test_suggestion_rights(db, admin, staff, client_factory, today):  # noqa: ANN001, F811
    make_role(db, "nur_lesen_op", ["receivables.read", "finance.read"])
    make_user(db, "lesen.op", roles=["nur_lesen_op"])
    reader = login(client_factory(), "lesen.op")
    assert reader.client.get(f"{FIN}/suggestions").status_code == 403
    assert reader.client.post(f"{FIN}/suggestions/accept", json={"keys": ["x"]}).status_code == 403
    # mögliche Umbuchungen darf sehen, wer Konten sehen darf; verknüpfen nicht
    assert reader.client.get(f"{FIN}/transfer-suggestions").status_code == 200
    body = {"out_transaction_id": str(uuid.uuid4()), "in_transaction_id": str(uuid.uuid4())}
    assert reader.client.post(f"{FIN}/transfers", json=body).status_code == 403
    for path in ("/suggestions", "/transfer-suggestions"):
        assert admin.client.get(f"{FIN}{path}").status_code == 403


# ------------------------------------------------------------------------------------------------ Umbuchungen


def test_cash_deposit_suggested_linked_excluded_and_released(db, staff, treasurer, today):  # noqa: ANN001, F811
    bank = _bank_account(treasurer)
    cash = _cash(treasurer, opening="200.00")
    out = _entry(treasurer, cash, "-100.00", "Einzahlung auf das Girokonto", "2027-03-10").json()
    deposit = _tx(db, bank["id"], "100.00", date(2027, 3, 11), "Bareinzahlung")

    r = treasurer.client.get(f"{FIN}/transfer-suggestions")
    assert r.status_code == 200
    [sug] = r.json()
    assert sug["out_tx"]["id"] == out["id"] and sug["in_tx"]["id"] == str(deposit.id)
    assert sug["confidence"] == "possible"
    # Vor dem Verknüpfen ist die Einzahlung ein offener Zahlungseingang
    assert str(deposit.id) in [x["id"] for x in treasurer.client.get(f"{FIN}/open-incoming").json()]

    link = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": out["id"], "in_transaction_id": str(deposit.id)}
    )
    assert link.status_code == 201, link.text
    assert treasurer.client.get(f"{FIN}/transfer-suggestions").json() == []
    assert str(deposit.id) not in [x["id"] for x in treasurer.client.get(f"{FIN}/open-incoming").json()]
    page = treasurer.client.get(f"{FIN}/accounts/{bank['id']}/transactions").json()
    item = next(i for i in page["items"] if i["id"] == str(deposit.id))
    assert item["transfer"]["counterpart_account_name"] == "Barkasse" and item["unallocated"] == "0.00"
    assert page["sum_in"] == "0.00" and page["transfer_in"] == "100.00"
    cash_page = treasurer.client.get(f"{FIN}/accounts/{cash['id']}/transactions").json()
    assert cash_page["sum_out"] == "0.00" and cash_page["transfer_out"] == "-100.00"

    # Verknüpfte Umsätze: keine Zuordnung zu Rechnungen, kein Storno, keine zweite Umbuchung
    inv = _invoice(db, staff, "Umbuchung")
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": str(deposit.id), "invoice_id": inv["id"], "amount": "40.00"}
    )
    assert r.status_code == 400 and "Umbuchung" in r.json()["message"]
    r = treasurer.client.post(f"{FIN}/transactions/{out['id']}/reverse", json={"reason": "Test"})
    assert r.status_code == 400 and "Umbuchung" in r.json()["message"]

    r = treasurer.client.post(f"{FIN}/transfers/{link.json()['id']}/release", json={"reason": "Falsch verknüpft"})
    assert r.status_code == 200
    assert str(deposit.id) in [x["id"] for x in treasurer.client.get(f"{FIN}/open-incoming").json()]
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "finance.transfer_released")) is not None


def test_iban_transfer_validation_and_cash_counterpart(db, client_factory, treasurer, today):  # noqa: ANN001, F811
    giro = _bank_account(treasurer)
    savings = _bank_account(treasurer, "Sparkonto", SECOND_IBAN)
    cash = _cash(treasurer)
    out = _tx(db, giro["id"], "-500.00", date(2027, 3, 1), "Rücklage", counterparty_iban=SECOND_IBAN)
    inc = _tx(db, savings["id"], "500.00", date(2027, 3, 2), "Rücklage", counterparty_iban=OWN_IBAN)
    other = _tx(db, savings["id"], "499.00", date(2027, 3, 2), "Zins")
    [sug] = treasurer.client.get(f"{FIN}/transfer-suggestions").json()
    assert sug["confidence"] == "sure" and "IBAN" in sug["reason"]

    cands = treasurer.client.get(f"{FIN}/transactions/{out.id}/transfer-candidates").json()
    assert [c["id"] for c in cands] == [str(inc.id)]
    bad = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": str(out.id), "in_transaction_id": str(other.id)}
    )
    assert bad.status_code == 400 and "Beträge" in bad.json()["message"]
    wrong_way = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": str(inc.id), "in_transaction_id": str(out.id)}
    )
    assert wrong_way.status_code == 400
    ok = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": str(out.id), "in_transaction_id": str(inc.id)}
    )
    assert ok.status_code == 201
    dup = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": str(out.id), "in_transaction_id": str(inc.id)}
    )
    assert dup.status_code == 400 and "bereits" in dup.json()["message"]

    # Abhebung vom Girokonto in die Kasse: Gegenbuchung im Kassenbuch wird erzeugt und verknüpft
    withdrawal = _tx(db, giro["id"], "-80.00", date(2027, 3, 5), "Bargeld für Kasse")
    make_role(db, "nur_umbuchung", ["finance.read", "finance.transfers.manage"])
    make_user(db, "umbuch.op", roles=["nur_umbuchung"])
    limited = login(client_factory(), "umbuch.op")
    body = {"transaction_id": str(withdrawal.id), "cash_account_id": cash["id"], "note": "Wechselgeld"}
    r = limited.client.post(f"{FIN}/transfers/cash", json=body)
    assert r.status_code == 403 and "Kassenbuchungen" in r.json()["message"]
    r = treasurer.client.post(f"{FIN}/transfers/cash", json={**body, "cash_account_id": savings["id"]})
    assert r.status_code == 400
    r = treasurer.client.post(f"{FIN}/transfers/cash", json=body)
    assert r.status_code == 201, r.text
    cash_page = treasurer.client.get(f"{FIN}/accounts/{cash['id']}/transactions").json()
    [entry] = [i for i in cash_page["items"] if i["transfer"]]
    assert entry["amount"] == "80.00" and entry["purpose"] == "Umbuchung von Girokonto: Wechselgeld"
    assert entry["booking_date"] == "2027-03-05" and cash_page["sum_in"] == "0.00"
    assert cash_page["account"]["balance"] == "130.00"


@pytest.mark.parametrize("amount", ["40.00"])
def test_transfer_blocked_when_allocated(db, staff, treasurer, today, amount):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Belegt")
    giro = _bank_account(treasurer)
    cash = _cash(treasurer)
    inc = _tx(db, giro["id"], amount, date(2027, 3, 10), inv["number"])
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": str(inc.id), "invoice_id": inv["id"], "amount": amount}
    )
    assert r.status_code == 201
    out = _entry(treasurer, cash, f"-{amount}", "Einzahlung", "2027-03-10").json()
    assert treasurer.client.get(f"{FIN}/transfer-suggestions").json() == []
    r = treasurer.client.post(
        f"{FIN}/transfers", json={"out_transaction_id": out["id"], "in_transaction_id": str(inc.id)}
    )
    assert r.status_code == 400 and "zugeordnet" in r.json()["message"]
