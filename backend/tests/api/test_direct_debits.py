"""SEPA-Mandate und Lastschrift (Phase 0.4.2, V-F-06, Entscheidungen F-1 bis F-8).

Mandate von Hand (F-2) mit Referenz „Mitgliedsnummer-lfd. Nr.“ (F-1), Vorabinformation 5 Tage (F-3), Einzug am
Fälligkeitstag (F-4), Vier-Augen-Prinzip einschaltbar (F-5), Datei pain.008.001.08 mit Schemaprüfung (F-6),
Rücklastschrift ohne Gebühren (F-8). Keine Verbindung zur Bank. Ausschließlich erfundene Personen, Beispiel-IBANs aus
Bankdokumentationen und die Beispiel-Gläubiger-ID der Bundesbank (V-X-04).
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.domain import pain008
from app.models import (
    AccountTransaction,
    DirectDebitBatch,
    Invoice,
    InvoiceDelivery,
    SepaMandate,
    StatementImport,
)
from tests.api.test_billing import API, CONTRIB, MEMBERS, _assign, _drafts, _type
from tests.api.test_invoice_finalize import _finalize, _org
from tests.conftest import login, make_role, make_user

FIN = "/api/internal/v1/finance"
DD = f"{FIN}/direct-debits"
CREDITOR_ID = "DE98ZZZ09999999999"  # Beispiel der Deutschen Bundesbank
OWN_IBAN = "DE02120300000000202051"  # Beispiel-IBAN, Vereinskonto
MEMBER_IBAN = "DE89370400440532013000"  # Beispiel-IBAN aus Bankdokumentationen
OTHER_IBAN = "DE42100000000001234567"
COLLECTION = date(2027, 3, 3)  # Mittwoch, Fälligkeit der Rechnungen (01.02. + 30 Tage)


def _valid_iban(bban: str) -> str:
    """Prüfziffer für eine erfundene deutsche IBAN (gleiche Bankleitzahl wie MEMBER_IBAN)."""
    n = int("".join(str(int(c, 36)) for c in bban + "DE00"))
    return f"DE{98 - n % 97:02d}{bban}"


SAME_BANK_IBAN = _valid_iban("370400440000000001")


@pytest.fixture
def clock(monkeypatch):  # noqa: ANN001, ANN201
    def setter(day: date) -> None:
        for mod in (
            "app.services.billing",
            "app.api.internal.billing",
            "app.services.mandates",
            "app.services.direct_debits",
            "app.api.internal.direct_debits",
            "app.services.finance",
        ):
            monkeypatch.setattr(f"{mod}.berlin_today", lambda d=day: d)

    setter(date(2027, 2, 1))
    return setter


@pytest.fixture
def members(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "mv.sepa", roles=["member_management"], first_name="Mia")
    return login(client_factory(), "mv.sepa")


@pytest.fixture
def staff(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "abr.sepa", roles=["contribution_management", "member_management", "billing"], first_name="Anke")
    return login(client_factory(), "abr.sepa")


@pytest.fixture
def treasurer(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "kasse.sepa", roles=["finance"], first_name="Karla")
    return login(client_factory(), "kasse.sepa")


@pytest.fixture
def second_treasurer(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "kasse.zwei", roles=["finance"], first_name="Kurt")
    return login(client_factory(), "kasse.zwei")


def _member(s, number: str, last_name: str = "Probe"):  # noqa: ANN001, ANN202
    r = s.client.post(
        MEMBERS,
        json={"kind": "person", "is_member": True, "last_name": last_name, "first_name": "Erika", "number": number},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _bank(s, contact, iban: str = MEMBER_IBAN):  # noqa: ANN001, ANN202
    r = s.client.post(f"{MEMBERS}/{contact['id']}/bank-accounts", json={"iban": iban, "account_holder": "Erika Probe"})
    assert r.status_code == 201, r.text
    return r.json()


def _mandate(s, contact, acc, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"bank_account_id": acc["id"], "signed_on": "2027-01-15", **extra}
    return s.client.post(f"{MEMBERS}/{contact['id']}/mandates", json=body)


def _debit_term(s) -> str:  # noqa: ANN001
    terms = s.client.get(f"{CONTRIB}/payment-terms").json()
    found = [t for t in terms if t["name"] == "Lastschrift 30 Tage"]
    if found:
        return found[0]["id"]
    r = s.client.post(
        f"{CONTRIB}/payment-terms", json={"name": "Lastschrift 30 Tage", "due_days": 30, "method": "direct_debit"}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _approved_debit(s, contact):  # noqa: ANN001, ANN202
    t = _type(s, f"Tarif {contact['last_name']}", "40.00")
    _assign(s, contact["id"], t["id"], next_invoice_date="2027-01-01", payment_term_id=_debit_term(s))
    assert s.client.post(f"{API}/generate").json()["created"] == 1
    inv = next(i for i in _drafts(s)["items"] if i["contact_id"] == contact["id"])
    r = s.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200, r.text
    return r.json()


def _mark_sent(db, invoice_id, when: datetime = datetime(2027, 2, 1, 9, 0, tzinfo=UTC)) -> None:  # noqa: ANN001
    db.add(
        InvoiceDelivery(
            invoice_id=invoice_id, kind="invoice", sequence=1, channel="print", status="printed",
            requested_at=when, processed_at=when, printed_at=when, reason="Test",
        )
    )  # fmt: skip
    db.commit()


def _bank_account(s):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": "Girokonto", "iban": OWN_IBAN, "opening_date": "2027-01-01"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _transaction(db, account_id, amount: str, day: date, end_to_end: str | None = None) -> AccountTransaction:  # noqa: ANN001
    imp = StatementImport(
        account_id=account_id, format="csv", file_name="test.csv", file_sha256="0" * 64, file_size=1,
        source_data=b"x", status="applied", summary={},
    )  # fmt: skip
    db.add(imp)
    db.flush()
    tx = AccountTransaction(
        account_id=account_id, booking_date=day, value_date=day, amount=Decimal(amount), purpose="SEPA-Lastschrift",
        source="import", import_id=imp.id, end_to_end_id=end_to_end,
    )  # fmt: skip
    db.add(tx)
    db.commit()
    return tx


def _debit_invoice(db, members, staff, number: str, last_name: str):  # noqa: ANN001, ANN202
    c = _member(members, number, last_name)
    _mandate(members, c, _bank(members, c))
    r = _finalize(staff, _approved_debit(staff, c))
    assert r.status_code == 200, r.text
    return r.json()


# ----------------------------------------------------------------------------------------------- Mandate


def test_mandates_reference_validation_revoke_delete(db, admin, members, clock):  # noqa: ANN001
    c = _member(members, "10.081")
    acc = _bank(members, c)
    r = _mandate(members, c, acc)
    assert r.status_code == 400 and "Gläubiger" in r.json()["message"]
    _org(db, creditor_id=CREDITOR_ID)

    first = _mandate(members, c, acc).json()
    assert first["reference"] == "10.081-01" and first["status"] == "active"
    assert first["creditor_id"] == CREDITOR_ID and first["iban_masked"] == acc["iban_masked"]
    assert first["expires_on"] == "2030-01-15"
    second = _mandate(members, c, acc, mandate_type="one_off").json()
    assert second["reference"] == "10.081-02"

    bad = _mandate(members, c, acc, reference="Mit Leerzeichen")
    assert bad.status_code == 400 and "reference" in bad.json()["field_errors"]
    dup = _mandate(members, c, acc, reference="10.081-01")
    assert dup.status_code == 400 and "vergeben" in dup.json()["field_errors"]["reference"]
    future = _mandate(members, c, acc, signed_on="2027-12-31")
    assert future.status_code == 400 and "signed_on" in future.json()["field_errors"]
    own = _mandate(members, c, acc, reference="WISO-4711")
    assert own.status_code == 201 and own.json()["reference"] == "WISO-4711"

    # Bankverbindung mit Mandat lässt sich nicht löschen
    r = members.client.delete(f"{MEMBERS}/{c['id']}/bank-accounts/{acc['id']}", params={"version": acc["version"]})
    assert r.status_code == 400 and "Mandat" in r.json()["message"]

    base = f"{MEMBERS}/{c['id']}/mandates/{first['id']}"
    r = members.client.post(f"{base}/revoke", json={"version": first["version"], "revoked_on": "2027-02-01",
                                                    "reason": "Widerruf per Brief"})  # fmt: skip
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    r = members.client.put(base, json={"version": r.json()["version"], "bank_account_id": acc["id"],
                                       "signed_on": "2027-01-15"})  # fmt: skip
    assert r.status_code == 400 and "widerrufen" in r.json()["message"]
    r = members.client.delete(f"{MEMBERS}/{c['id']}/mandates/{second['id']}", params={"version": second["version"]})
    assert r.status_code == 204

    # Ansehen mit members.read, pflegen nur mit members.bank.write; Administration ohne fachliche Rechte
    assert admin.client.get(f"{MEMBERS}/{c['id']}/mandates").status_code == 403
    listed = members.client.get(f"{MEMBERS}/{c['id']}/mandates").json()
    assert [m["reference"] for m in listed] == ["WISO-4711", "10.081-01"]


def test_mandate_status_expiry_and_amendment_on_iban_change(db, members, clock):  # noqa: ANN001
    from app.services import mandates as svc

    _org(db, creditor_id=CREDITOR_ID)
    c = _member(members, "10.082")
    acc = _bank(members, c)
    m = db.get(SepaMandate, _mandate(members, c, acc).json()["id"])
    assert svc.status(m, date(2030, 1, 15)) == "active" and svc.status(m, date(2030, 1, 16)) == "expired"
    # Unbenutztes Mandat: IBAN-Wechsel ist keine meldepflichtige Änderung
    r = members.client.put(f"{MEMBERS}/{c['id']}/bank-accounts/{acc['id']}",
                           json={"version": acc["version"], "iban": OTHER_IBAN})  # fmt: skip
    assert r.status_code == 200, r.text
    db.refresh(m)
    assert not m.amendment_pending
    # Nach einem Einzug wird der Wechsel beim nächsten Einzug gemeldet (ursprüngliche IBAN verschlüsselt)
    db.execute(text("UPDATE sepa_mandates SET use_count = 1, last_used_on = '2027-01-20' WHERE id = :i"), {"i": m.id})
    db.commit()
    r = members.client.put(f"{MEMBERS}/{c['id']}/bank-accounts/{acc['id']}",
                           json={"version": r.json()["version"], "iban": MEMBER_IBAN})  # fmt: skip
    assert r.status_code == 200, r.text
    db.refresh(m)
    assert m.amendment_pending and svc.original_iban(m) == OTHER_IBAN
    assert OTHER_IBAN.encode() not in (m.original_iban_encrypted or b"")
    assert svc.expires_on(m) == date(2030, 1, 20)


# ----------------------------------------------------------------------------------- Rechnung mit Lastschrift


def test_finalize_direct_debit_needs_mandate_and_prints_prenotification(db, members, staff, clock):  # noqa: ANN001
    from app.services import document_pdf

    _org(db, iban=OWN_IBAN)
    c = _member(members, "10.090", "Lastschrift")
    inv = _approved_debit(staff, c)
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "Gläubiger" in r.json()["message"]
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID)
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "Kein SEPA-Mandat" in r.json()["message"]
    _mandate(members, c, _bank(members, c))
    r = _finalize(staff, inv)
    assert r.status_code == 200, r.text
    row = db.get(Invoice, r.json()["id"])
    assert row.due_date == COLLECTION
    snap = row.text_snapshot
    assert snap["payment_method"] == "direct_debit" and snap["mandate_reference"] == "10.090-01"
    assert snap["creditor_id"] == CREDITOR_ID and snap["debit_iban_masked"].endswith("3000")
    assert MEMBER_IBAN not in str(snap)
    data, _ = document_pdf.invoice_data(row)
    html = document_pdf.build_html(data, with_letterhead=False)
    assert "SEPA-Lastschrift" in html and "10.090-01" in html and "GiroCode" not in html


def test_prenotification_shifts_due_date_to_business_day(db, members, staff, clock):  # noqa: ANN001
    """Zahlungsziel kürzer als die Vorabinformation: Einzug frühestens nach 5 Tagen, nächster Bankarbeitstag."""
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID)
    r = staff.client.post(f"{CONTRIB}/payment-terms", json={"name": "Sofort", "due_days": 0, "method": "direct_debit"})
    c = _member(members, "10.091", "Sofort")
    _mandate(members, c, _bank(members, c))
    t = _type(staff, "Tarif Sofort", "10.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01", payment_term_id=r.json()["id"])
    staff.client.post(f"{API}/generate")
    inv = next(i for i in _drafts(staff)["items"] if i["contact_id"] == c["id"])
    inv = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]}).json()
    clock(date(2027, 3, 21))  # + 5 Tage = Karfreitag 26.03.2027, Ostermontag 29.03. (TARGET2) → Dienstag
    assert db.get(Invoice, _finalize(staff, inv).json()["id"]).due_date == date(2027, 3, 30)


# ---------------------------------------------------------------------------------------------- Stapel


def test_batch_candidates_four_eyes_export_book_and_return(
    db, client_factory, members, staff, treasurer, second_treasurer, clock
):  # noqa: ANN001, E501
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID, name="Förderverein Müller & Söhne e. V.")
    a = _debit_invoice(db, members, staff, "10.101", "Anders")
    b = _debit_invoice(db, members, staff, "10.102", "Böhm")
    giro = _bank_account(treasurer)
    clock(date(2027, 2, 20))
    s = treasurer.client

    cand = {c["number"]: c for c in s.get(f"{DD}/candidates", params={"collection_date": "2027-03-03"}).json()}
    assert "noch nicht versendet" in cand[a["number"]]["problem"]
    _mark_sent(db, a["id"])
    _mark_sent(db, b["id"], datetime(2027, 3, 1, 9, 0, tzinfo=UTC))
    cand = {c["number"]: c for c in s.get(f"{DD}/candidates", params={"collection_date": "2027-03-03"}).json()}
    assert cand[a["number"]]["problem"] is None and cand[a["number"]]["mandate_reference"] == "10.101-01"
    assert "frühestens am 08.03.2027" in cand[b["number"]]["problem"]
    early = s.get(f"{DD}/candidates", params={"collection_date": "2027-03-02"}).json()
    assert all("Erst fällig" in c["problem"] for c in early)

    body = {"creditor_account_id": giro["id"], "collection_date": "2027-03-06", "invoice_ids": [a["id"]]}
    r = s.post(f"{DD}/batches", json=body)
    assert r.status_code == 400 and "Bankarbeitstag" in r.json()["message"]
    r = s.post(f"{DD}/batches", json={**body, "collection_date": "2027-03-03", "invoice_ids": [a["id"], b["id"]]})
    assert r.status_code == 400 and "Vorabinformation" in r.json()["message"]
    r = s.post(f"{DD}/batches", json={**body, "collection_date": "2027-03-03"})
    assert r.status_code == 201, r.text
    batch = r.json()
    assert batch["status"] == "prepared" and batch["count"] == 1 and batch["total"] == "40.00"
    assert s.post(f"{DD}/batches", json={**body, "collection_date": "2027-03-03"}).status_code == 400  # schon im Stapel

    # Vier-Augen-Prinzip (F-5) einschalten (Recht billing.settings): wer vorbereitet, gibt nicht frei
    make_role(db, "vorstand_test", ["billing.settings"])
    make_user(db, "vorstand.sepa", roles=["vorstand_test"], first_name="Vera")
    board = login(client_factory(), "vorstand.sepa")
    settings = board.client.get(f"{API}/settings").json()
    assert settings["debit_four_eyes"] is False and settings["prenotification_days"] == 5
    r = board.client.put(f"{API}/settings", json={**{k: v for k, v in settings.items() if k != "can_manage"},
                                                  "debit_four_eyes": True})  # fmt: skip
    assert r.status_code == 200, r.text
    r = s.post(f"{DD}/batches/{batch['id']}/approve", json={"version": batch["version"]})
    assert r.status_code == 400 and r.json()["code"] == "four_eyes"
    assert s.get(f"{DD}/batches/{batch['id']}").json()["approval_blocked"] is True
    r = second_treasurer.client.post(f"{DD}/batches/{batch['id']}/approve", json={"version": batch["version"]})
    assert r.status_code == 200 and r.json()["status"] == "approved", r.text

    # Export: gültige pain.008.001.08, verschlüsselt abgelegt, Mandat gilt als genutzt
    r = s.post(f"{DD}/batches/{batch['id']}/export", json={"version": r.json()["version"]})
    assert r.status_code == 200, r.text
    batch = r.json()
    assert batch["status"] == "exported" and batch["message_id"].startswith("VAM20270303")
    f = s.get(f"{DD}/batches/{batch['id']}/file")
    assert f.status_code == 200 and f.headers["content-type"].startswith("application/xml")
    xml = f.content
    assert pain008.validate(xml) == []
    for part in (b"<MndtId>10.101-01</MndtId>", b"<SeqTp>RCUR</SeqTp>", b"<ReqdColltnDt>2027-03-03</ReqdColltnDt>",
                 f"<Id>{CREDITOR_ID}</Id>".encode(), MEMBER_IBAN.encode(), b"Foerderverein Mueller + Soehne",
                 b"<CtrlSum>40.00</CtrlSum>", b"<AmdmntInd>false</AmdmntInd>"):  # fmt: skip
        assert part in xml, part
    row = db.get(DirectDebitBatch, batch["id"])
    assert MEMBER_IBAN.encode() not in (row.file_encrypted or b"")
    m = db.scalar(select(SepaMandate).where(SepaMandate.reference == "10.101-01"))
    assert m.use_count == 1 and m.last_used_on == COLLECTION
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE direct_debit_batches SET control_sum = 1 WHERE id = :i"), {"i": row.id})
    db.rollback()
    r = s.post(f"{DD}/batches/{batch['id']}/cancel", json={"version": batch["version"], "reason": "Fehler"})
    assert r.status_code == 400 and "Rücklastschrift" in r.json()["message"]

    # Sammelgutschrift zuordnen: Rechnung bezahlt
    credit = _transaction(db, giro["id"], "40.00", COLLECTION)
    credits = s.get(f"{DD}/batches/{batch['id']}/credits").json()
    assert [c["id"] for c in credits] == [str(credit.id)]
    r = s.post(f"{DD}/batches/{batch['id']}/book", json={"version": batch["version"], "transaction_id": str(credit.id)})
    assert r.status_code == 200 and r.json()["status"] == "booked", r.text
    batch = r.json()
    assert batch["items"][0]["status"] == "paid"
    assert s.get(f"{FIN}/receivables/{a['id']}").json()["open_amount"] == "0.00"

    # Rücklastschrift mit Gebühr (F-8): Forderung wieder offen über 40 €, Gutschrift bleibt verbraucht
    ret = _transaction(db, giro["id"], "-43.00", date(2027, 3, 8))
    assert [d["id"] for d in s.get(f"{DD}/batches/{batch['id']}/return-debits").json()] == [str(ret.id)]
    item = batch["items"][0]
    body = {"version": batch["version"], "reason_code": "AM04", "return_transaction_id": str(ret.id)}
    r = s.post(f"{DD}/batches/{batch['id']}/items/{item['id']}/return", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["status"] == "returned" and r.json()["items"][0]["return_reason_code"] == "AM04"
    rec = s.get(f"{FIN}/receivables/{a['id']}").json()
    assert rec["open_amount"] == "40.00"
    from app.services import finance

    assert finance.allocated_sum(db, credit.id) == Decimal("40.00")
    # Die Rechnung kann erneut eingezogen werden
    cand = {c["number"]: c for c in s.get(f"{DD}/candidates", params={"collection_date": "2027-03-10"}).json()}
    assert cand[a["number"]]["problem"] is None


def test_single_credits_match_by_end_to_end_and_return_before_booking(db, members, staff, treasurer, clock):  # noqa: ANN001
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID)
    a = _debit_invoice(db, members, staff, "10.201", "Einzel")
    b = _debit_invoice(db, members, staff, "10.202", "Zurueck")
    for inv in (a, b):
        _mark_sent(db, inv["id"])
    giro = _bank_account(treasurer)
    clock(date(2027, 2, 20))
    s = treasurer.client
    batch = s.post(f"{DD}/batches", json={"creditor_account_id": giro["id"], "collection_date": "2027-03-03",
                                          "invoice_ids": [a["id"], b["id"]]}).json()  # fmt: skip
    # ohne Vier-Augen-Prinzip (Voreinstellung F-5) gibt die vorbereitende Person selbst frei
    batch = s.post(f"{DD}/batches/{batch['id']}/approve", json={"version": batch["version"]}).json()
    batch = s.post(f"{DD}/batches/{batch['id']}/export", json={"version": batch["version"]}).json()
    items = {i["invoice_number"]: i for i in batch["items"]}

    # b wurde nicht eingelöst, bevor eine Gutschrift gebucht ist
    r = s.post(f"{DD}/batches/{batch['id']}/items/{items[b['number']]['id']}/return",
               json={"version": batch["version"], "reason_code": "AC04"})  # fmt: skip
    assert r.status_code == 200, r.text
    batch = r.json()
    _transaction(db, giro["id"], "40.00", COLLECTION, end_to_end=items[a["number"]]["end_to_end_id"])
    r = s.post(f"{DD}/batches/{batch['id']}/match", json={"version": batch["version"]})
    assert r.status_code == 200 and r.json()["matched"] == 1 and r.json()["status"] == "booked", r.text
    assert s.get(f"{FIN}/receivables/{a['id']}").json()["open_amount"] == "0.00"
    assert s.get(f"{FIN}/receivables/{b['id']}").json()["open_amount"] == "40.00"


def test_debit_rights_and_cancel_of_prepared_batch(db, members, staff, treasurer, clock):  # noqa: ANN001
    _org(db, iban=OWN_IBAN, creditor_id=CREDITOR_ID)
    a = _debit_invoice(db, members, staff, "10.301", "Recht")
    _mark_sent(db, a["id"])
    giro = _bank_account(treasurer)
    clock(date(2027, 2, 20))
    assert staff.client.get(f"{DD}/batches").status_code == 403
    assert staff.client.get(f"{DD}/candidates", params={"collection_date": "2027-03-03"}).status_code == 403
    batch = treasurer.client.post(f"{DD}/batches", json={"creditor_account_id": giro["id"],
                                                         "collection_date": "2027-03-03",
                                                         "invoice_ids": [a["id"]]}).json()  # fmt: skip
    # Rechnung im Stapel lässt sich nicht stornieren
    r = staff.client.post(f"{API}/invoices/{a['id']}/cancel", json={"version": a["version"], "reason": "Doppelt"})
    assert r.status_code == 400 and "Lastschriftstapel" in r.json()["message"]
    r = treasurer.client.post(f"{DD}/batches/{batch['id']}/cancel", json={"version": batch["version"], "reason": "x"})
    assert r.status_code == 400
    r = treasurer.client.post(f"{DD}/batches/{batch['id']}/cancel",
                              json={"version": batch["version"], "reason": "Falscher Termin"})  # fmt: skip
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert r.json()["items"][0]["status"] == "cancelled"
    cand = treasurer.client.get(f"{DD}/candidates", params={"collection_date": "2027-03-03"}).json()
    assert [c["number"] for c in cand] == [a["number"]]


# --------------------------------------------------------------------------------------------- Datei (Einheit)


def test_pain008_amendment_one_off_and_calendar() -> None:
    doc = pain008.Pain008(
        message_id="VAM-TEST",
        created=datetime(2027, 3, 1, 10, 0, tzinfo=UTC),
        collection_date=date(2027, 3, 3),
        creditor=pain008.Creditor("Beispielverein e. V.", OWN_IBAN, None, CREDITOR_ID),
        debits=[
            pain008.Debit(
                "E1",
                Decimal("15.50"),
                "10.001-01",
                date(2026, 1, 5),
                "Jürgen Groß",
                MEMBER_IBAN,
                "COBADEFFXXX",
                "BR-2027-00001",
                "OOFF",
            ),  # fmt: skip
            pain008.Debit(
                "E2",
                Decimal("10.00"),
                "10.002-01",
                date(2026, 1, 5),
                "Max",
                OTHER_IBAN,
                None,
                "x",
                amendment=pain008.Amendment(new_debtor_agent=True),
            ),  # fmt: skip
            pain008.Debit(
                "E3",
                Decimal("10.00"),
                "10.003-01",
                date(2026, 1, 5),
                "Eva",
                MEMBER_IBAN,
                None,
                "y",
                amendment=pain008.Amendment(original_iban=SAME_BANK_IBAN, original_creditor_id="DE98ZZZ09999999998"),
            ),  # fmt: skip
        ],
    )
    xml = pain008.build(doc)
    assert pain008.validate(xml) == []
    assert xml.count(b"<PmtInf>") == 2 and b"<SeqTp>OOFF</SeqTp>" in xml and b"<Id>SMNDA</Id>" in xml
    assert b"Juergen Gross" in xml and b"<CtrlSum>35.50</CtrlSum>" in xml and b"NOTPROVIDED" in xml
    assert pain008.validate(b"<Document/>") != []
    with pytest.raises(pain008.Pain008Error):
        pain008.build(pain008.Pain008("X", doc.created, doc.collection_date, doc.creditor, []))
    assert pain008.next_business_day(date(2027, 12, 24)) == date(2027, 12, 24)
    assert pain008.next_business_day(date(2027, 12, 25)) == date(2027, 12, 27)
    assert pain008.next_business_day(date(2028, 4, 14)) == date(2028, 4, 18)  # Karfreitag 2028 → Dienstag
    assert pain008.sepa_text("Ä & ö – ß", 70) == "Ae + oe . ss"
