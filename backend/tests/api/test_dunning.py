"""Mahnwesen und Stundung (Phase 0.7.1, V-B-07, Entscheidungen C-1 bis C-8).

Ausschließlich erfundene Personen und Beträge (V-X-04). Die Beitragsrechnungen sind am 01.02.2027 festgeschrieben
und am 03.03.2027 fällig; die Zahlungserinnerung ist damit frühestens am 17.03.2027 fällig (C-1: 14 Tage).
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.domain import dunning as dom
from app.models import AuditEntry, DunningLetter, Invoice
from app.services import billing
from tests.api.test_finance import FIN, _cash, _entry, _invoice, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import login, make_role, make_user

DUN = "/api/internal/v1/finance/dunning"


@pytest.fixture
def day(monkeypatch, today):  # noqa: ANN001, ANN201, F811
    """Stellt „heute“ für Mahnwesen und offene Posten um."""

    def setter(d: date) -> None:
        for target in (
            "app.services.dunning.berlin_today",
            "app.services.finance.berlin_today",
            "app.api.internal.finance.berlin_today",
        ):
            monkeypatch.setattr(target, lambda d=d: d)

    setter(date(2027, 3, 15))
    return setter


def _proposals(s):  # noqa: ANN001, ANN202
    r = s.client.get(f"{DUN}/proposals")
    assert r.status_code == 200, r.text
    return r.json()


def _draft(s, payer_ids, **extra):  # noqa: ANN001, ANN003, ANN202
    return s.client.post(f"{DUN}/drafts", json={"payer_ids": payer_ids, **extra})


def _release(s, letter):  # noqa: ANN001, ANN202
    return s.client.post(f"{DUN}/letters/{letter['id']}/release", json={"version": letter["version"]})


def _actions(db, prefix: str) -> list[str]:  # noqa: ANN001
    return [a for (a,) in db.execute(select(AuditEntry.action).where(AuditEntry.action.like(f"{prefix}%")))]


# ------------------------------------------------------------------------------------------------ Regeln


def _state(**kw):  # noqa: ANN003, ANN202
    base = {
        "id": uuid.uuid4(),
        "number": "BR-2027-00001",
        "payer_id": uuid.UUID(int=1),
        "invoice_date": date(2027, 2, 1),
        "total": Decimal("40.00"),
        "open_amount": Decimal("40.00"),
        "due_date": date(2027, 3, 3),
    }
    return dom.InvoiceState(**{**base, **kw})


def test_assess_levels_deferral_debit_and_blocks() -> None:
    t = dom.Timing()
    a = dom.assess(_state(), date(2027, 3, 16), t)
    assert a.next_level == 1 and a.eligible_on == date(2027, 3, 17) and a.blocked == "nächste Stufe ab 17.03.2027"
    assert dom.assess(_state(), date(2027, 3, 17), t).blocked is None
    # Stufe 2: 14 Tage nach dem Schreiben und erst nach Ablauf der Frist
    s2 = _state(level=1, last_letter_date=date(2027, 3, 17), last_deadline=date(2027, 3, 31))
    assert dom.assess(s2, date(2027, 3, 31), t).eligible_on == date(2027, 4, 1)
    assert dom.assess(s2, date(2027, 4, 1), t).next_level == 2
    assert dom.assess(_state(level=3), date(2028, 1, 1), t).blocked == "alle Stufen ausgeschöpft"
    # Stundung (C-5): gesperrt bis einschließlich Stundungsende, danach gilt es als neue Fälligkeit
    d = _state(deferred_until=date(2027, 4, 30))
    assert dom.assess(d, date(2027, 4, 30), t).blocked == "gestundet bis 30.04.2027"
    assert dom.assess(d, date(2027, 5, 14), t).blocked == "nächste Stufe ab 15.05.2027"
    assert dom.assess(d, date(2027, 5, 15), t).blocked is None
    # Lastschrift (C-6): erst nach der Rückbuchung, Frist ab dem Tag der Rückbuchung
    debit = _state(debit_collectable=True)
    assert dom.assess(debit, date(2027, 6, 1), t).blocked == "wird per Lastschrift eingezogen"
    returned = _state(debit_collectable=True, returned_on=date(2027, 3, 10))
    assert dom.assess(returned, date(2027, 3, 23), t).blocked == "nächste Stufe ab 24.03.2027"
    assert (
        dom.assess(
            _state(debit_collectable=True, in_open_batch=True, returned_on=date(2027, 3, 1)), date(2027, 6, 1), t
        ).blocked
        == "liegt in einem offenen Lastschriftstapel"
    )  # noqa: E501
    # Zuordnungsvorschlag (C-4) und Entwurf
    assert "Zuordnungsvorschlag" in (dom.assess(_state(has_suggestion=True), date(2027, 6, 1), t).blocked or "")
    assert dom.assess(_state(in_draft=True), date(2027, 6, 1), t).blocked == "steht bereits in einem Entwurf"


def test_proposals_group_by_payer_level_and_min_amount() -> None:
    t, day_ = dom.Timing(), date(2027, 6, 1)
    payer, other = uuid.UUID(int=1), uuid.UUID(int=2)
    items = [
        dom.assess(_state(number="A1"), day_, t),
        dom.assess(
            _state(number="A2", level=1, last_letter_date=date(2027, 5, 1), last_deadline=date(2027, 5, 15)), day_, t
        ),  # noqa: E501
        dom.assess(_state(number="A3", deferred_until=date(2027, 7, 1)), day_, t),
        dom.assess(_state(number="B1", payer_id=other, open_amount=Decimal("0.50")), day_, t),
    ]
    ready, small = dom.proposals(items, Decimal("1.00"))
    assert [p.payer_id for p in ready] == [payer] and [p.payer_id for p in small] == [other]
    p = ready[0]
    assert p.level == 2 and p.total == Decimal("80.00")  # Stufe nach der weitesten Rechnung (C-3)
    assert [a.invoice.number for a in p.due] == ["A1", "A2"] and [a.invoice.number for a in p.held] == ["A3"]


def test_text_placeholders() -> None:
    assert dom.text_problems("Hallo {name}, bitte bis {frist}.") == []
    assert dom.text_problems("{iban}") == ["Unbekannter Platzhalter {iban}"]
    assert dom.text_problems("Klammer { offen")
    assert dom.render("{name}: {summe}", {"name": "Erika", "summe": "40,00 €"}) == "Erika: 40,00 €"


# ------------------------------------------------------------------------------------------------ Ablauf


def test_flow_reminder_release_pdf_print_and_next_level(db, staff, treasurer, day):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Mahnprobe")
    payer = inv["recipient_contact_id"]
    day(date(2027, 3, 16))
    p = _proposals(staff)
    assert p["ready"] == []
    assert [h["blocked"] for h in p["held"] if h["invoice_id"] == inv["id"]] == ["nächste Stufe ab 17.03.2027"]

    day(date(2027, 3, 17))
    p = _proposals(staff)
    assert [x["payer_id"] for x in p["ready"]] == [payer]
    assert p["ready"][0]["level_label"] == "Zahlungserinnerung" and Decimal(p["ready"][0]["total"]) == Decimal("40")
    r = _draft(staff, [payer])
    assert r.status_code == 201, r.text
    letter = r.json()[0]
    assert letter["status"] == "draft" and letter["number"] is None and letter["invoice_count"] == 1
    assert _proposals(staff)["ready"] == []  # steht jetzt im Entwurf
    assert _draft(staff, [payer]).status_code == 400
    preview = staff.client.get(f"{DUN}/letters/{letter['id']}/pdf")
    assert preview.status_code == 200 and preview.content.startswith(b"%PDF")

    r = _release(staff, letter)
    assert r.status_code == 200, r.text
    rel = r.json()
    assert rel["status"] == "released" and rel["number"] == "MA-2027-00001"
    assert rel["letter_date"] == "2027-03-17" and rel["deadline"] == "2027-03-31"
    assert rel["items"][0]["invoice_number"] == inv["number"] and rel["items"][0]["level"] == 1
    pdf = staff.client.get(f"{DUN}/letters/{letter['id']}/pdf").content
    assert pdf.startswith(b"%PDF") and staff.client.get(f"{DUN}/letters/{letter['id']}/pdf").content == pdf
    # Mahnstufe an den offenen Posten
    rec = treasurer.client.get(f"{FIN}/receivables/{inv['id']}").json()
    assert rec["dunning_level"] == 1 and rec["dunning_label"] == "Zahlungserinnerung"
    assert [x["number"] for x in rec["dunning_letters"]] == ["MA-2027-00001"]
    # freigegebene Schreiben sind unveränderlich (Trigger)
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE dunning_letters SET total = 1 WHERE id = :i"), {"i": letter["id"]})
    db.rollback()

    # Versand: ohne E-Mail-Adresse auf die Druckliste (C-8)
    r = staff.client.post(f"{DUN}/letters/{letter['id']}/send", json={})
    assert r.status_code == 200, r.text
    assert r.json()["deliveries"][0]["channel"] == "print"
    assert staff.client.post(f"{DUN}/letters/{letter['id']}/send", json={}).status_code == 409
    entries = staff.client.get(f"{DUN}/print-list").json()
    assert [e["number"] for e in entries] == ["MA-2027-00001"]
    combined = staff.client.get(f"{DUN}/print-list/pdf")
    assert combined.status_code == 200 and combined.content.startswith(b"%PDF")
    r = staff.client.post(f"{DUN}/print-list/printed", json={"ids": [entries[0]["delivery_id"]]})
    assert r.json() == {"count": 1}
    assert staff.client.get(f"{DUN}/print-list").json() == []

    # nächste Stufe frühestens nach Ablauf der Frist
    day(date(2027, 3, 31))
    assert _proposals(staff)["ready"] == []
    day(date(2027, 4, 1))
    p = _proposals(staff)
    assert p["ready"][0]["level_label"] == "1. Mahnung"
    assert {"dunning.drafted", "dunning.released", "dunning.delivery.requested", "dunning.delivery.printed"} <= set(
        _actions(db, "dunning.")
    )


def test_deferral_blocks_until_end_and_rights(db, staff, treasurer, day):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Stundung")
    day(date(2027, 3, 20))
    r = staff.client.post(f"{FIN}/receivables/{inv['id']}/deferral", json={"until": "2027-04-30", "reason": "x"})
    assert r.status_code == 403  # Abrechnung hat kein receivables.manage
    bad = treasurer.client.post(f"{FIN}/receivables/{inv['id']}/deferral", json={"until": "2027-03-01", "reason": "x"})
    assert bad.status_code == 400
    r = treasurer.client.post(
        f"{FIN}/receivables/{inv['id']}/deferral", json={"until": "2027-04-30", "reason": "Ratenzahlung vereinbart"}
    )
    assert r.status_code == 201, r.text
    assert r.json()["deferred_until"] == "2027-04-30" and len(r.json()["deferrals"]) == 1
    listed = treasurer.client.get(f"{FIN}/receivables").json()["items"]
    assert next(x for x in listed if x["invoice_id"] == inv["id"])["deferred_until"] == "2027-04-30"
    held = [h for h in _proposals(staff)["held"] if h["invoice_id"] == inv["id"]]
    assert held[0]["blocked"] == "gestundet bis 30.04.2027"
    # neue Stundung ersetzt die bisherige
    r = treasurer.client.post(
        f"{FIN}/receivables/{inv['id']}/deferral", json={"until": "2027-05-31", "reason": "länger"}
    )
    deferrals = r.json()["deferrals"]
    assert [d["revoke_reason"] for d in deferrals] == ["ersetzt durch Stundung bis 31.05.2027", None]
    day(date(2027, 6, 14))
    assert _proposals(staff)["ready"] == []
    day(date(2027, 6, 15))
    assert len(_proposals(staff)["ready"]) == 1
    # Aufheben mit Grund
    active = deferrals[-1]["id"]
    assert treasurer.client.post(f"{FIN}/deferrals/{active}/revoke", json={"reason": " "}).status_code == 400
    r = treasurer.client.post(f"{FIN}/deferrals/{active}/revoke", json={"reason": "Zahlung zugesagt"})
    assert r.status_code == 200 and r.json()["deferred_until"] is None
    assert {"receivables.deferred", "receivables.deferral_revoked"} <= set(_actions(db, "receivables.defer"))


def test_release_rechecks_payment_discard_and_four_eyes(db, staff, treasurer, client_factory, day):  # noqa: ANN001, F811
    a = _invoice(db, staff, "Teilzahler")
    b = _invoice(db, staff, "Vieraugen")
    day(date(2027, 3, 17))
    letters = {x["contact_id"]: x for x in _draft(staff, [a["recipient_contact_id"], b["recipient_contact_id"]]).json()}
    la, lb = letters[a["recipient_contact_id"]], letters[b["recipient_contact_id"]]
    # Teilzahlung nach dem Entwurf: Freigabe abgelehnt (C-4)
    cash = _cash(treasurer)
    tx = _entry(treasurer, cash, "10.00", purpose="Teilzahlung").json()
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": tx["id"], "invoice_id": a["id"], "amount": "10.00"}
    )  # noqa: E501
    assert r.status_code == 201, r.text
    r = _release(staff, la)
    assert r.status_code == 400 and r.json()["code"] == "changed"
    assert (
        staff.client.post(
            f"{DUN}/letters/{la['id']}/discard", json={"version": la["version"], "reason": ""}
        ).status_code
        == 422
    )  # noqa: E501
    r = staff.client.post(f"{DUN}/letters/{la['id']}/discard", json={"version": la["version"], "reason": "Teilzahlung"})
    assert r.status_code == 200 and r.json()["status"] == "discarded"
    p = next(x for x in _proposals(staff)["ready"] if x["payer_id"] == a["recipient_contact_id"])
    assert Decimal(p["total"]) == Decimal("30.00")
    # Vier-Augen-Prinzip (B-11)
    from app.models import Setting

    db.merge(Setting(key="billing", value={**billing.get_settings(db).model_dump(mode="json"), "four_eyes": True}))
    db.commit()
    assert staff.client.get(f"{DUN}/letters/{lb['id']}").json()["approval_blocked"] is True
    r = _release(staff, lb)
    assert r.status_code == 400 and r.json()["code"] == "four_eyes"
    make_user(db, "zweite.freigabe", roles=["billing"])
    other = login(client_factory(), "zweite.freigabe")
    assert _release(other, lb).status_code == 200


def test_suggestion_blocks_and_stale_bank_statement(db, staff, treasurer, day):  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Vorschlag")
    day(date(2027, 3, 20))
    cash = _cash(treasurer)
    _entry(treasurer, cash, "40.00", purpose=f"Beitrag {inv['number']}")
    held = [h for h in _proposals(staff)["held"] if h["invoice_id"] == inv["id"]]
    assert held and "Zuordnungsvorschlag" in held[0]["blocked"]
    # Bankkonto ohne Kontoauszug: Warnung und Bestätigung (C-4)
    other = _invoice(db, staff, "Ohneauszug")
    r = treasurer.client.post(
        f"{FIN}/accounts",
        json={"kind": "bank", "name": "Giro", "iban": "DE02120300000000202051", "opening_date": "2027-01-01"},
    )
    assert r.status_code == 201, r.text
    p = _proposals(staff)
    assert p["freshness"]["stale"] is True
    r = _draft(staff, [other["recipient_contact_id"]])
    assert r.status_code == 400 and r.json()["code"] == "stale"
    r = _draft(staff, [other["recipient_contact_id"]], confirm_stale=True)
    assert r.status_code == 201
    letter = staff.client.get(f"{DUN}/letters/{r.json()[0]['id']}").json()
    assert letter["stale_confirmed"] is True
    assert _release(staff, letter).status_code == 200


def test_settings_min_amount_fee_and_rights(db, staff, treasurer, client_factory, day):  # noqa: ANN001, F811
    from tests.api.test_revenue_invoices import _item

    inv = _invoice(db, staff, "Gebuehr")
    day(date(2027, 3, 17))
    # Finanzen ohne Abrechnungsrechte: kein Zugriff auf das Mahnwesen
    assert treasurer.client.get(f"{DUN}/proposals").status_code == 403
    assert staff.client.get(f"{DUN}/meta").json()["can_settings"] is False
    assert staff.client.put(f"{DUN}/settings", json={}).status_code in (403, 422)
    make_role(db, "mahn_einstellungen", ["billing.settings"])
    make_user(db, "mahn.einst", roles=["billing", "mahn_einstellungen"])
    boss = login(client_factory(), "mahn.einst")
    cfg = boss.client.get(f"{DUN}/settings").json()
    body = {
        k: cfg[k] for k in ("waits", "deadline_days", "min_amount", "fees", "fee_revenue_item_id", "texts", "closing")
    }
    texts = [{"subject": "x", "body": "{iban}"}] + body["texts"][1:]
    bad = boss.client.put(f"{DUN}/settings", json={**body, "version": cfg["version"], "texts": texts})
    assert bad.status_code == 400 and "texts.0.body" in bad.json()["field_errors"]
    bad = boss.client.put(f"{DUN}/settings", json={**body, "version": cfg["version"], "fees": ["2.50", "0", "0"]})
    assert bad.status_code == 400 and "fee_revenue_item_id" in bad.json()["field_errors"]
    # Mindestbetrag über dem offenen Betrag: Vorschlag unter „zu klein“
    r = boss.client.put(f"{DUN}/settings", json={**body, "version": cfg["version"], "min_amount": "50.00"})
    assert r.status_code == 200, r.text
    p = _proposals(staff)
    assert p["ready"] == [] and [x["payer_id"] for x in p["small"]] == [inv["recipient_contact_id"]]
    # Mahngebühr mit Erlös: Rechnungsentwurf bei der Freigabe (C-2)
    item = _item(staff, "Mahngebühr", "2.50", category="E", rate="0", note="Nicht steuerbar")
    cfg = boss.client.get(f"{DUN}/settings").json()
    r = boss.client.put(f"{DUN}/settings", json={**body, "version": cfg["version"], "fees": ["2.50", "5.00", "5.00"],
                                                 "fee_revenue_item_id": item["id"]})  # fmt: skip
    assert r.status_code == 200, r.text
    letter = _draft(staff, [inv["recipient_contact_id"]]).json()[0]
    assert Decimal(letter["fee"]) == Decimal("2.50")
    rel = _release(staff, letter).json()
    fee_inv = db.get(Invoice, uuid.UUID(rel["fee_invoice_id"]))
    assert fee_inv is not None and fee_inv.status == "draft" and fee_inv.total == Decimal("2.50")
    assert db.scalar(select(DunningLetter.fee).where(DunningLetter.id == uuid.UUID(letter["id"]))) == Decimal("2.50")
    assert "dunning.settings_changed" in _actions(db, "dunning.")


def test_send_by_email_with_archived_pdf(db, staff, day, tmp_path):  # noqa: ANN001, F811
    from email import message_from_bytes

    from app.models import Contact, EmailMessage
    from app.services.outbox import dispatch_due
    from tests.api.test_mail import configure
    from tests.smtp_server import SmtpTestServer

    inv = _invoice(db, staff, "Mailmahnung")
    contact = db.get(Contact, uuid.UUID(inv["recipient_contact_id"]))
    contact.email = "erika.mahnung@example.invalid"
    db.commit()
    day(date(2027, 3, 17))
    letter = _release(staff, _draft(staff, [inv["recipient_contact_id"]]).json()[0]).json()
    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        r = staff.client.post(f"{DUN}/send-unsent")
        assert r.status_code == 200 and r.json() == {"email": 1, "print": 0}
        msg = db.execute(select(EmailMessage).where(EmailMessage.template_key == "mahnung_versand")).scalar_one()
        assert msg.to_address == "erika.mahnung@example.invalid" and "MA-2027-00001" in msg.subject
        assert "Zahlungserinnerung" in msg.subject and "40,00 €" in msg.body_text and "31.03.2027" in msg.body_text
        assert dispatch_due(db)["sent"] == 1
        [received] = server.messages
    part = next(p for p in message_from_bytes(received.content).walk() if p.get_content_type() == "application/pdf")
    assert part.get_payload(decode=True) == staff.client.get(f"{DUN}/letters/{letter['id']}/pdf").content
    detail = staff.client.get(f"{DUN}/letters/{letter['id']}").json()
    assert detail["deliveries"][0]["channel"] == "email" and detail["delivery_state"] is not None
    assert staff.client.post(f"{DUN}/send-unsent").json() == {"email": 0, "print": 0}
