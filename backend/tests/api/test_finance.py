"""Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md, K-1 bis K-8).

Ausschließlich erfundene Personen und die Beispiel-IBAN aus der Dokumentation der Banken (V-X-04). Es gibt keine
Verbindung zu einer Bank; Umsätze entstehen hier nur als Kassenbuchungen.
"""

from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AccountTransaction, AuditEntry, Role
from tests.api.test_billing import API
from tests.api.test_invoice_finalize import (  # noqa: F401 – Fixtures
    EXAMPLE_IBAN,
    _approved,
    _cancel,
    _finalize,
    _org,
    fixed_today,
    staff,
)
from tests.conftest import login, make_user

FIN = "/api/internal/v1/finance"
#: Finanzseite rechnet am 15.03.2027; die Rechnungen sind am 01.02.2027 festgeschrieben, fällig 03.03.2027
FIN_TODAY = date(2027, 3, 15)


@pytest.fixture
def today(monkeypatch, fixed_today):  # noqa: ANN001, ANN201, F811
    monkeypatch.setattr("app.services.finance.berlin_today", lambda: FIN_TODAY)
    monkeypatch.setattr("app.api.internal.finance.berlin_today", lambda: FIN_TODAY)
    return FIN_TODAY


@pytest.fixture
def treasurer(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "kasse.test", roles=["finance"], first_name="Karla")
    return login(client_factory(), "kasse.test")


def _cash(s, name: str = "Barkasse", opening: str = "50.00"):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts", json={"kind": "cash", "name": name, "opening_balance": opening, "opening_date": "2027-01-01"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _entry(s, acc, amount: str, purpose: str = "Beitrag bar", day: str = "2027-01-15"):  # noqa: ANN001, ANN202
    return s.client.post(
        f"{FIN}/accounts/{acc['id']}/cash-entries",
        json={"booking_date": day, "amount": amount, "purpose": purpose, "counterparty_name": "Erika Probe"},
    )


def _invoice(db, staff, last_name: str = "Zahler"):  # noqa: ANN001, ANN202, F811
    """Festgeschriebene Beitragsrechnung über 40 €, fällig 03.03.2027 (Zahlungsart 30 Tage)."""
    _org(db)
    r = _finalize(staff, _approved(staff, last_name))
    assert r.status_code == 200, r.text
    return r.json()


def _receivable(s, inv):  # noqa: ANN001, ANN202
    r = s.client.get(f"{FIN}/receivables/{inv['id']}")
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights_finance_role_only(db, admin, staff, treasurer, today):  # noqa: ANN001, F811
    """Administration und Abrechnung sehen keine Konten; die Rolle „Finanzen“ hat alle Finanzrechte."""
    for s in (admin, staff):
        assert s.client.get(f"{FIN}/accounts").status_code == 403
        assert s.client.get(f"{FIN}/receivables").status_code == 403
    assert treasurer.client.get(f"{FIN}/accounts").status_code == 200
    assert treasurer.client.get(f"{FIN}/receivables").status_code == 200
    role = db.execute(select(Role).where(Role.key == "finance")).scalar_one()
    assert role.name == "Finanzen"


# ------------------------------------------------------------------------------------------------ Konten


def test_accounts_validation_and_balance(treasurer, today):  # noqa: ANN001
    s = treasurer.client
    bad = s.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": "Giro", "iban": "DE00 1234", "opening_date": "2027-01-01"}
    )
    assert bad.status_code == 400 and "iban" in bad.json()["field_errors"]
    missing = s.post(f"{FIN}/accounts", json={"kind": "bank", "name": "Giro", "opening_date": "2027-01-01"})
    assert missing.json()["field_errors"]["iban"].startswith("Pflichtfeld")
    cash_iban = s.post(
        f"{FIN}/accounts", json={"kind": "cash", "name": "Kasse", "iban": EXAMPLE_IBAN, "opening_date": "2027-01-01"}
    )
    assert cash_iban.status_code == 400
    giro = s.post(
        f"{FIN}/accounts",
        json={
            "kind": "bank",
            "name": "Girokonto",
            "iban": "de89 3704 0044 0532 0130 00",
            "bic": "cobadeffxxx",
            "opening_balance": "1000.00",
            "opening_date": "2027-01-01",
        },
    )
    assert giro.status_code == 201, giro.text
    g = giro.json()
    assert (
        g["iban"] == EXAMPLE_IBAN and g["iban_formatted"] == "DE89 3704 0044 0532 0130 00" and g["bic"] == "COBADEFFXXX"
    )
    assert g["balance"] == "1000.00" and g["has_transactions"] is False
    dup = s.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": "Zweites", "iban": EXAMPLE_IBAN, "opening_date": "2027-01-01"}
    )
    assert dup.status_code == 400 and dup.json()["field_errors"] == {"iban": "Bereits erfasst"}
    same_name = s.post(f"{FIN}/accounts", json={"kind": "cash", "name": "girokonto", "opening_date": "2027-01-01"})
    assert same_name.json()["field_errors"] == {"name": "Bereits vergeben"}
    # Deaktivieren über Ändern; Version wird geprüft
    upd = s.put(
        f"{FIN}/accounts/{g['id']}",
        json={
            **{
                k: g[k]
                for k in (
                    "kind",
                    "name",
                    "iban",
                    "bic",
                    "bank_name",
                    "holder",
                    "opening_balance",
                    "opening_date",
                    "note",
                )
            },
            "active": False,
            "version": g["version"],
        },
    )
    assert upd.status_code == 200 and upd.json()["active"] is False
    stale = s.put(
        f"{FIN}/accounts/{g['id']}",
        json={
            **{
                k: g[k]
                for k in (
                    "kind",
                    "name",
                    "iban",
                    "bic",
                    "bank_name",
                    "holder",
                    "opening_balance",
                    "opening_date",
                    "note",
                )
            },
            "active": True,
            "version": g["version"],
        },
    )
    assert stale.status_code == 409


# ------------------------------------------------------------------------------------------------ Kassenbuch


def test_cash_book_entries_reversal_and_immutability(db, treasurer, today):  # noqa: ANN001
    s = treasurer.client
    giro = s.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": "Giro", "iban": EXAMPLE_IBAN, "opening_date": "2027-01-01"}
    ).json()
    assert _entry(treasurer, giro, "10.00").status_code == 400  # K-1: kein fiktiver Bankumsatz
    kasse = _cash(treasurer)
    assert (
        _entry(treasurer, kasse, "5.00", day="2026-12-31")
        .json()["field_errors"]["booking_date"]
        .startswith("Frühestens")
    )
    assert (
        _entry(treasurer, kasse, "5.00", day="2027-03-16").json()["field_errors"]["booking_date"]
        == "Nicht in der Zukunft"
    )
    assert _entry(treasurer, kasse, "0").status_code == 422
    assert _entry(treasurer, kasse, "1.005").status_code == 422
    a = _entry(treasurer, kasse, "40.00", "Beitrag bar Probe", "2027-01-10").json()
    b = _entry(treasurer, kasse, "-12.50", "Briefmarken", "2027-01-20").json()
    page = s.get(f"{FIN}/accounts/{kasse['id']}/transactions").json()
    assert [t["running_balance"] for t in page["items"]] == ["90.00", "77.50"]
    assert page["account"]["balance"] == "77.50" and page["sum_in"] == "40.00" and page["sum_out"] == "-12.50"
    # Storno nur mit Grund, genau einmal, nicht für Storno-Buchungen
    assert s.post(f"{FIN}/transactions/{b['id']}/reverse", json={"reason": " "}).status_code == 400
    rev = s.post(f"{FIN}/transactions/{b['id']}/reverse", json={"reason": "Falscher Betrag"})
    assert rev.status_code == 201 and rev.json()["amount"] == "12.50" and rev.json()["reverses_id"] == b["id"]
    assert s.post(f"{FIN}/transactions/{b['id']}/reverse", json={"reason": "Nochmal"}).status_code == 400
    assert s.post(f"{FIN}/transactions/{rev.json()['id']}/reverse", json={"reason": "x"}).status_code == 400
    page = s.get(f"{FIN}/accounts/{kasse['id']}/transactions").json()
    assert page["account"]["balance"] == "90.00"
    assert [t["reversed"] for t in page["items"]] == [False, True, False]
    # Datenbank: Buchungen sind unveränderlich (K-2)
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE account_transactions SET amount = 1 WHERE id = :i"), {"i": a["id"]})
    db.rollback()
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("DELETE FROM account_transactions WHERE id = :i"), {"i": a["id"]})
    db.rollback()
    actions = set(db.scalars(select(AuditEntry.action).where(AuditEntry.action.like("finance.%"))))
    assert {"finance.account_created", "finance.cash_entry_created", "finance.cash_entry_reversed"} <= actions


# ------------------------------------------------------------------------------------------------ offene Posten


def test_allocation_partial_paid_overpayment_and_release(db, staff, treasurer, today):  # noqa: ANN001, F811
    inv = _invoice(db, staff)
    s = treasurer.client
    rec = _receivable(treasurer, inv)
    assert (rec["payment_status"], rec["open_amount"], rec["overdue"], rec["days_overdue"]) == (
        "open",
        "40.00",
        True,
        12,
    )
    kasse = _cash(treasurer)
    t1 = _entry(treasurer, kasse, "25.00").json()
    t2 = _entry(treasurer, kasse, "30.00").json()
    out = _entry(treasurer, kasse, "-5.00", "Ausgabe").json()

    def alloc(tx, amount: str):  # noqa: ANN001, ANN202
        return s.post(
            f"{FIN}/allocations", json={"transaction_id": tx["id"], "invoice_id": inv["id"], "amount": amount}
        )

    assert alloc(out, "5.00").status_code == 400  # nur Zahlungseingänge
    assert alloc(t1, "25.01").json()["field_errors"]["amount"].startswith("Höchstens der nicht zugeordnete Rest")
    r = alloc(t1, "25.00")
    assert r.status_code == 201 and (r.json()["payment_status"], r.json()["open_amount"]) == ("partial", "15.00")
    assert alloc(t2, "20.00").json()["field_errors"]["amount"].startswith("Höchstens der offene Betrag")
    r = alloc(t2, "15.00")
    assert (r.json()["payment_status"], r.json()["open_amount"], r.json()["overdue"]) == ("paid", "0.00", False)
    # K-6: Überzahlung bleibt als Rest am Umsatz
    rest = {o["id"]: o["unallocated"] for o in s.get(f"{FIN}/open-incoming").json()}
    assert rest == {t2["id"]: "15.00"}
    # Rechnungsliste zeigt den Zahlungsstatus
    listed = staff.client.get(f"{API}/invoices", params={"status": "finalized"}).json()["items"]
    assert next(i for i in listed if i["id"] == inv["id"])["payment_status"] == "paid"
    # K-5: kein Storno mit Zuordnung; K-2: keine Storno-Buchung eines zugeordneten Umsatzes
    blocked = _cancel(staff, staff.client.get(f"{API}/invoices/{inv['id']}").json())
    assert blocked.status_code == 400 and "zuerst lösen" in blocked.json()["message"]
    assert s.post(f"{FIN}/transactions/{t1['id']}/reverse", json={"reason": "x"}).status_code == 400
    # Lösen mit Grund
    first = r.json()["allocations"][0]
    assert s.post(f"{FIN}/allocations/{first['id']}/release", json={"reason": ""}).status_code == 422
    r = s.post(f"{FIN}/allocations/{first['id']}/release", json={"reason": "Falsche Rechnung"})
    assert (r.json()["payment_status"], r.json()["open_amount"]) == ("partial", "25.00")
    assert s.post(f"{FIN}/allocations/{first['id']}/release", json={"reason": "Nochmal"}).status_code == 400
    with pytest.raises(DBAPIError, match="nur gelöst"):
        db.execute(text("DELETE FROM payment_allocations WHERE id = :i"), {"i": first["id"]})
    db.rollback()


def test_settlements_list_filters_and_aging(db, staff, treasurer, today):  # noqa: ANN001, F811
    a = _invoice(db, staff, "Erlass")
    b = _invoice(db, staff, "Ueberweisung")
    s = treasurer.client
    # Ausgleich ohne Umsatz: Begründung Pflicht, nicht über den offenen Betrag
    body = {"invoice_id": a["id"], "kind": "waiver", "amount": "40.00", "settled_on": "2027-01-31", "reason": " "}
    assert s.post(f"{FIN}/settlements", json=body).status_code == 400
    assert s.post(f"{FIN}/settlements", json={**body, "amount": "40.01", "reason": "Härtefall"}).status_code == 400
    assert s.post(f"{FIN}/settlements", json={**body, "settled_on": "2027-03-16", "reason": "x"}).status_code == 400
    r = s.post(f"{FIN}/settlements", json={**body, "reason": "Härtefall, Vorstandsbeschluss vom 20.01.2027"})
    assert r.status_code == 201 and r.json()["payment_status"] == "paid"
    assert r.json()["settlements"][0]["kind_label"] == "Erlass"
    r = s.post(
        f"{FIN}/settlements",
        json={
            **body,
            "invoice_id": b["id"],
            "kind": "external_payment",
            "amount": "10.00",
            "reason": "Überweisung vom 20.01.2027, Kontoauszug 1",
        },
    )
    assert r.json()["payment_status"] == "partial"
    # Filter und Altersstruktur (heute 15.03.2027, fällig 03.03.2027 → 1–30 Tage)
    listing = s.get(f"{FIN}/receivables", params={"state": "open"}).json()
    assert [i["invoice_id"] for i in listing["items"]] == [b["id"]] and listing["open_sum"] == "30.00"
    assert {x["key"]: x["amount"] for x in listing["aging"]}["d1_30"] == "30.00"
    assert [i["invoice_id"] for i in s.get(f"{FIN}/receivables", params={"state": "paid"}).json()["items"]] == [a["id"]]
    assert s.get(f"{FIN}/receivables", params={"state": "partial"}).json()["total_count"] == 1
    assert s.get(f"{FIN}/receivables", params={"state": "overdue"}).json()["total_count"] == 1
    assert s.get(f"{FIN}/receivables", params={"state": "all", "search": "erlass"}).json()["total_count"] == 1
    # Zurücknehmen öffnet die Forderung wieder; danach ist Storno möglich (K-5)
    sid = s.get(f"{FIN}/receivables/{a['id']}").json()["settlements"][0]["id"]
    r = s.post(f"{FIN}/settlements/{sid}/revoke", json={"reason": "Beschluss aufgehoben"})
    assert r.json()["payment_status"] == "open"
    assert _cancel(staff, staff.client.get(f"{API}/invoices/{a['id']}").json()).status_code == 200
    # Stornierte Rechnungen nehmen keine Zahlungen mehr an
    assert s.post(f"{FIN}/settlements", json={**body, "reason": "x"}).status_code == 400
    assert db.scalar(select(AccountTransaction).limit(1)) is None  # keine Buchung entstanden


def test_receivables_read_only_role(db, client_factory, staff, today):  # noqa: ANN001, F811
    """Kassenprüfung: ansehen ja, zuordnen nein."""
    from tests.conftest import make_role

    inv = _invoice(db, staff, "Pruefung")
    make_role(db, "pruefung", ["finance.read", "receivables.read"])
    make_user(db, "pruef.test", roles=["pruefung"])
    auditor = login(client_factory(), "pruef.test")
    assert auditor.client.get(f"{FIN}/receivables/{inv['id']}").status_code == 200
    body = {"invoice_id": inv["id"], "kind": "waiver", "amount": "1.00", "settled_on": "2027-01-31", "reason": "x"}
    assert auditor.client.post(f"{FIN}/settlements", json=body).status_code == 403
    assert (
        auditor.client.post(
            f"{FIN}/accounts", json={"kind": "cash", "name": "K", "opening_date": "2027-01-01"}
        ).status_code
        == 403
    )
