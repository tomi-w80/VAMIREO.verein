"""Zuordnungsvorschläge (Phase 0.4.3, V-F-07, F-7, K-23 bis K-26) – reine Logik, erfundene Nummern."""

import uuid
from decimal import Decimal

from app.domain import payment_matching as pm

D = Decimal


def _inv(number: str, open_amount: str, contact: uuid.UUID, payer: uuid.UUID | None = None) -> pm.OpenInvoice:
    return pm.OpenInvoice(uuid.uuid4(), number, D(open_amount), (contact,), payer or contact)


def _pay(purpose: str, rest: str, **extra) -> pm.Payment:  # noqa: ANN003
    return pm.Payment(uuid.uuid4(), D(rest), purpose, **extra)


def test_invoice_number_with_bank_line_breaks_and_boundaries():
    c = uuid.uuid4()
    a = _inv("BR-2027-00001", "40.00", c)
    b = _inv("BR-2027-00012", "40.00", uuid.uuid4())
    idx = pm.build_index([a, b], {})
    # Zeilenumbruch der Bank mitten in der Nummer, andere Trennzeichen
    for purpose in ("Beitrag BR-2027-000 01 Erika", "br 2027 00001", "RE:BR/2027/00001."):
        s = pm.suggest(_pay(purpose, "40.00"), idx)
        assert [x.allocations for x in s] == [[(a.id, D("40.00"))]], purpose
        assert s[0].confidence == "sure" and s[0].signals == ["invoice_number", "amount_exact"]
    # Ziffer direkt dahinter: keine Rechnungsnummer (00001 ist nicht 000012)
    assert pm.suggest(_pay("BR-2027-000012", "40.00"), idx) == []


def test_member_number_with_and_without_thousands_separator():
    c = uuid.uuid4()
    inv = _inv("BR-2027-00001", "30.00", c)
    idx = pm.build_index([inv], {c: ["10.081"]})
    for purpose in ("Mitglied 10.081 Beitrag", "Mitgliedsnr 10081"):
        s = pm.suggest(_pay(purpose, "30.00"), idx)
        assert s and s[0].signals == ["member_number", "amount_exact"], purpose
        assert s[0].confidence == "likely"
    for purpose in ("Betrag 100,81 Euro", "Kunde 10.0812", "Ref 210081"):
        assert pm.suggest(_pay(purpose, "30.00"), idx) == [], purpose


def test_amount_alone_never_suggests():
    idx = pm.build_index([_inv("BR-2027-00001", "40.00", uuid.uuid4())], {})
    assert pm.suggest(_pay("Mitgliedsbeitrag", "40.00"), idx) == []


def test_iban_and_mandate_signals():
    c = uuid.uuid4()
    inv = _inv("BR-2027-00007", "25.00", c)
    idx = pm.build_index([inv], {})
    s = pm.suggest(_pay("Beitrag", "25.00", iban_contacts=(c,)), idx)
    assert s[0].signals == ["iban", "amount_exact"] and s[0].confidence == "likely"
    s = pm.suggest(_pay("", "25.00", mandate_contacts=(c,)), idx)
    assert s[0].signals == ["mandate", "amount_exact"] and s[0].confidence == "sure"


def test_partial_payment_and_overpayment():
    c = uuid.uuid4()
    inv = _inv("BR-2027-00003", "40.00", c)
    idx = pm.build_index([inv], {})
    partial = pm.suggest(_pay("BR-2027-00003", "15.00"), idx)[0]
    assert partial.allocations == [(inv.id, D("15.00"))] and "partial" in partial.signals
    assert partial.confidence == "likely"  # Rechnungsnummer, aber nicht der volle Betrag
    over = pm.suggest(_pay("BR-2027-00003", "50.00"), idx)[0]
    assert over.allocations == [(inv.id, D("40.00"))] and "overpaid" in over.signals


def test_collective_payment_of_one_payer():
    c = uuid.uuid4()
    a, b = _inv("BR-2026-00010", "40.00", c), _inv("BR-2027-00011", "40.00", c)
    other = _inv("BR-2027-00099", "80.00", uuid.uuid4())
    idx = pm.build_index([a, b, other], {c: ["10.200"]})
    s = pm.suggest(_pay("Mitglied 10.200 Beiträge 2026 und 2027", "80.00"), idx)
    assert s[0].allocations == [(a.id, D("40.00")), (b.id, D("40.00"))]
    assert "sum_exact" in s[0].signals
    assert all(other.id not in [i for i, _ in x.allocations] for x in s)


def test_ambiguity_is_never_sure():
    c1, c2 = uuid.uuid4(), uuid.uuid4()
    # Dieselbe IBAN bei zwei Mitgliedern (z. B. Eheleute), gleicher offener Betrag
    a, b = _inv("BR-2027-00020", "40.00", c1), _inv("BR-2027-00021", "40.00", c2)
    idx = pm.build_index([a, b], {})
    s = pm.suggest(_pay("Beitrag", "40.00", iban_contacts=(c1, c2)), idx)
    assert len(s) == 2 and all(x.ambiguous for x in s)
    assert all(x.confidence != "sure" for x in s)
    # Zwei Rechnungsnummern im Verwendungszweck, jede mit vollem Betrag: mehrdeutig, kein „sicher“
    s = pm.suggest(_pay("BR-2027-00020 BR-2027-00021", "40.00"), idx)
    assert len(s) == 2 and all(x.ambiguous and x.confidence == "likely" for x in s)


def test_key_changes_with_allocation():
    c = uuid.uuid4()
    inv = _inv("BR-2027-00030", "40.00", c)
    idx = pm.build_index([inv], {})
    p = _pay("BR-2027-00030", "40.00")
    k1 = pm.suggest(p, idx)[0].key
    k2 = pm.suggest(pm.Payment(p.id, D("20.00"), p.purpose), idx)[0].key
    assert k1 != k2 and k1.startswith(str(p.id))
