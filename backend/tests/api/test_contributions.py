"""Beiträge und Spenden: Rechte, Pool mit Betragsversionen, Zahlungsarten, Textbausteine, Zuordnungen
(V-B-01–V-B-03, AT-02).

Die Beispiele bilden die vom Verein genannten Modelle nach (Normaltarif/ermäßigt, Grundbetrag zuzüglich eines
persönlichen Betrags). Ausschließlich frei erfundene Personen (V-X-04).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.time import berlin_today
from app.domain.contributions import add_months
from app.models import AuditEntry, Role
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1/contributions"
MEMBERS = "/api/internal/v1/members"
ADMIN = "/api/internal/v1/admin"


@pytest.fixture
def bv(db, client_factory):  # noqa: ANN001, ANN201
    """Angemeldete Person mit der Standardrolle Beitragsverwaltung (enthält members.read)."""
    make_user(db, "bv.test", roles=["contribution_management", "member_management"], first_name="Bea")
    return login(client_factory(), "bv.test")


def _contact(s, last_name: str = "Probe", first_name: str = "Erika", **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "person", "is_member": True, "last_name": last_name, "first_name": first_name, **extra}
    r = s.client.post(MEMBERS, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _type(s, name: str, amount: str, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"name": name, "amount": amount, "valid_from": "2020-01-01", "default_interval": "yearly", **extra}
    r = s.client.post(f"{API}/types", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _term(s, name: str = "Test 30 Tage", due_days: int = 30, **extra):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(f"{API}/payment-terms", json={"name": name, "due_days": due_days, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _assign(s, contact_id: str, type_id: str, expect: int = 201, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"contribution_type_id": type_id, "valid_from": "2026-01-01", **extra}
    r = s.client.post(f"{API}/members/{contact_id}", json=body)
    assert r.status_code == expect, r.text
    return r.json()


# ------------------------------------------------------------------------------------------- Rechte


def test_without_contribution_rights_everything_is_forbidden(db, client_factory, admin):  # noqa: ANN001
    """Neue Konten, Administration und reine Mitgliederverwaltung sehen keine Beiträge (TA-A03, TA-A04)."""
    make_user(db, "ohne.rechte")
    make_user(db, "nur.mitglieder", roles=["member_management"])
    sessions = [login(client_factory(), "ohne.rechte"), login(client_factory(), "nur.mitglieder"), admin]
    some_id = "00000000-0000-7000-8000-000000000000"
    for s in sessions:
        assert s.client.get(f"{API}/meta").status_code == 403
        assert s.client.get(f"{API}/types").status_code == 403
        assert (
            s.client.post(f"{API}/types", json={"name": "X", "amount": "1", "valid_from": "2027-01-01"}).status_code
            == 403
        )
        assert s.client.get(f"{API}/payment-terms").status_code == 403
        assert s.client.get(f"{API}/text-templates").status_code == 403
        assert s.client.get(f"{API}/members/{some_id}").status_code == 403
        assert s.client.delete(f"{API}/assignments/{some_id}").status_code == 403


def test_read_only_role_cannot_change(db, client_factory, bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    a = _assign(bv, c["id"], t["id"])
    make_role(db, "beitrag_lesen", ["contributions.read", "members.read"])
    make_user(db, "lese.person", roles=["beitrag_lesen"])
    s = login(client_factory(), "lese.person")
    assert s.client.get(f"{API}/meta").json()["can_write"] is False
    assert s.client.get(f"{API}/types").status_code == 200
    listing = s.client.get(f"{API}/members/{c['id']}").json()
    assert listing["can_write"] is False and len(listing["items"]) == 1
    assert (
        s.client.post(f"{API}/types", json={"name": "Y", "amount": "1", "valid_from": "2027-01-01"}).status_code == 403
    )
    assert s.client.post(f"{API}/members/{c['id']}", json={"contribution_type_id": t["id"]}).status_code == 403
    assert (
        s.client.post(f"{API}/assignments/{a['id']}/end", json={"valid_to": "2026-12-31", "version": 1}).status_code
        == 403
    )
    assert s.client.post(f"{API}/payment-terms", json={"name": "Z"}).status_code == 403


def test_unknown_contact_is_404(bv):  # noqa: ANN001
    assert bv.client.get(f"{API}/members/00000000-0000-7000-8000-000000000000").status_code == 404


def test_granting_contribution_rights_requires_reason(db, admin):  # noqa: ANN001
    """Beitragsrechte eröffnen Mitgliederdaten: Vergabe nur mit Begründung (V-R-02)."""
    user = make_user(db, "neu.bv")
    role_id = str(db.execute(select(Role.id).where(Role.key == "contribution_management")).scalar_one())
    r = admin.client.post(f"{ADMIN}/users/{user.id}/roles", json={"role_id": role_id, "reason": ""})
    assert r.status_code == 400
    r = admin.client.post(f"{ADMIN}/users/{user.id}/roles", json={"role_id": role_id, "reason": "Kassenwart"})
    assert r.status_code in (200, 201), r.text


# ------------------------------------------------------------------------------------------- Pool


def test_pool_is_freely_extensible_and_names_unique(bv):  # noqa: ANN001
    """Verein A: Normaltarif 40 €, ermäßigt 20 € (Rentner, Arbeitslose, Schüler, Studenten); Spende frei."""
    _type(bv, "Normaltarif", "40.00", exclusive_group="Grundbeitrag")
    _type(bv, "Ermäßigt", "20.00", exclusive_group="Grundbeitrag", description="Rentner, Schüler, Studenten")
    _type(bv, "Spende", "0.00", kind="donation", default_interval="once")
    types = {t["name"]: t for t in bv.client.get(f"{API}/types").json()}
    assert types["Normaltarif"]["current_amount"] == "40.00"
    assert types["Ermäßigt"]["exclusive_group"] == "Grundbeitrag"
    assert types["Spende"]["kind"] == "donation"
    r = bv.client.post(f"{API}/types", json={"name": "normaltarif", "amount": "1", "valid_from": "2027-01-01"})
    assert r.status_code == 400 and "name" in r.json()["field_errors"]
    r = bv.client.post(f"{API}/types", json={"name": "Minus", "amount": "-1.00", "valid_from": "2027-01-01"})
    assert r.status_code == 400 and "amount" in r.json()["field_errors"]


def test_rates_change_only_from_a_date_and_never_retroactively(bv):  # noqa: ANN001
    """Betragsänderung wirkt erst ab dem Gültigkeitsdatum (AT-02)."""
    t = _type(bv, "Normaltarif", "30.00")
    today = berlin_today()
    future = today + timedelta(days=30)
    r = bv.client.post(
        f"{API}/types/{t['id']}/rates", json={"valid_from": str(today - timedelta(days=1)), "amount": "35.00"}
    )
    assert r.status_code == 400 and "valid_from" in r.json()["field_errors"]
    r = bv.client.post(f"{API}/types/{t['id']}/rates", json={"valid_from": str(future), "amount": "40.00"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["current_amount"] == "30.00"
    assert body["next_rate"]["amount"] == "40.00"
    # Bereits gültige Versionen bleiben, künftige lassen sich löschen
    current = next(x for x in body["rates"] if x["valid_from"] == "2020-01-01")
    assert current["deletable"] is False
    assert bv.client.delete(f"{API}/types/{t['id']}/rates/{current['id']}").status_code == 400
    future_rate = next(x for x in body["rates"] if x["valid_from"] == str(future))
    r = bv.client.delete(f"{API}/types/{t['id']}/rates/{future_rate['id']}")
    assert r.status_code == 200 and r.json()["next_rate"] is None


def test_type_in_use_can_only_be_deactivated(bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    unused = _type(bv, "Alt", "10.00")
    _assign(bv, c["id"], t["id"])
    assert bv.client.delete(f"{API}/types/{t['id']}").status_code == 400
    assert bv.client.delete(f"{API}/types/{unused['id']}").status_code == 204
    body = {k: t[k] for k in ("name", "kind", "description", "default_interval", "exclusive_group")}
    r = bv.client.put(f"{API}/types/{t['id']}", json={**body, "active": False, "version": t["version"]})
    assert r.status_code == 200 and r.json()["active"] is False
    # Deaktivierte Einträge lassen sich nicht neu zuordnen
    other = _contact(bv, last_name="Muster", first_name="Max")
    _assign(bv, other["id"], t["id"], expect=400)


# ------------------------------------------------------------------------------------------- Zahlungsarten


def test_payment_terms_single_default_and_in_use(bv):  # noqa: ANN001
    a = _term(bv, "Test 14 Tage", 14, is_default=True)
    b = _term(bv, "Test bar", 0, method="cash", is_default=True)
    terms = {t["name"]: t for t in bv.client.get(f"{API}/payment-terms").json()}
    assert terms["Test bar"]["is_default"] is True
    assert terms["Test 14 Tage"]["is_default"] is False
    assert sum(1 for t in terms.values() if t["is_default"]) == 1
    r = bv.client.post(f"{API}/payment-terms", json={"name": "Unsinn", "method": "bitcoin"})
    assert r.status_code == 400
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    _assign(bv, c["id"], t["id"], payment_term_id=a["id"])
    assert bv.client.delete(f"{API}/payment-terms/{a['id']}").status_code == 400
    assert bv.client.delete(f"{API}/payment-terms/{b['id']}").status_code == 204


# ------------------------------------------------------------------------------------------- Textbausteine


def _template(**extra):  # noqa: ANN003, ANN202
    return {
        "name": "Test-Vorlage",
        "title": "Beitrag {tarif}",
        "line_label": "{tarif} {zeitraum_von}–{zeitraum_bis}",
        "intro": "Guten Tag {name},",
        "closing": "Ihr {vereinsname}",
        "payment_note": "Bitte {betrag} bis {faelligkeit} überweisen.",
        **extra,
    }


def test_text_templates_only_allow_known_placeholders(bv):  # noqa: ANN001
    r = bv.client.post(f"{API}/text-templates", json=_template(intro="Hallo {name.__class__} {{x}}"))
    assert r.status_code == 400 and "intro" in r.json()["field_errors"]
    # Seit 0.4.2 hat {mandatsreferenz} einen Wert (bei Zahlungsart Lastschrift)
    r = bv.client.post(f"{API}/text-templates", json=_template(payment_note="Mandat {mandatsreferenz}"))
    assert r.status_code == 201, r.text
    assert r.json()["problems"] == []


def test_text_template_preview_uses_invented_sample_values(bv):  # noqa: ANN001
    r = bv.client.post(f"{API}/text-templates/preview", json=_template())
    assert r.status_code == 200
    body = r.json()
    assert "{" not in body["intro"] and body["problems"] == []
    assert body["closing"] == "Ihr Beispielverein e. V."


# ------------------------------------------------------------------------------------------- Zuordnungen


def test_base_amount_plus_personal_amount_and_next_invoice(bv):  # noqa: ANN001
    """Verein C: Grundbetrag 18 € zuzüglich persönlichem Betrag; Rechnungsdatum, Zeitraum und Fälligkeit."""
    c = _contact(bv)
    term = _term(bv, "Test 30 Tage", 30)
    t = _type(bv, "Grundbetrag", "18.00", default_payment_term_id=term["id"])
    a = _assign(bv, c["id"], t["id"], additional_amount="7.50", valid_from="2026-01-01", next_invoice_date="2027-01-01")
    assert a["interval"] == "yearly"  # Vorgabe des Pooleintrags
    assert a["payment_term_name"] == "Test 30 Tage"
    nxt = a["next_invoice"]
    assert nxt["invoice_date"] == "2027-01-01"
    assert (nxt["period_from"], nxt["period_to"]) == ("2027-01-01", "2027-12-31")
    assert (nxt["base_amount"], nxt["additional_amount"], nxt["total"]) == ("18.00", "7.50", "25.50")
    assert nxt["due_date"] == "2027-01-31"


def test_next_invoice_uses_rate_valid_on_invoice_date(bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "30.00")
    future = add_months(berlin_today(), 2, 1)
    bv.client.post(f"{API}/types/{t['id']}/rates", json={"valid_from": str(future), "amount": "40.00"})
    a = _assign(bv, c["id"], t["id"], additional_amount="10.00", next_invoice_date=str(future))
    assert a["next_invoice"]["total"] == "50.00"


def test_same_entry_must_not_overlap_and_group_needs_reason(bv):  # noqa: ANN001
    """Doppelte Beitragszuordnung nur mit Begründung (V-B-02)."""
    c = _contact(bv)
    normal = _type(bv, "Normaltarif", "40.00", exclusive_group="Grundbeitrag")
    reduced = _type(bv, "Ermäßigt", "20.00", exclusive_group="Grundbeitrag")
    donation = _type(bv, "Spende", "0.00", kind="donation")
    _assign(bv, c["id"], normal["id"])
    r = bv.client.post(
        f"{API}/members/{c['id']}", json={"contribution_type_id": normal["id"], "valid_from": "2026-06-01"}
    )
    assert r.status_code == 400 and "valid_from" in r.json()["field_errors"]
    r = bv.client.post(
        f"{API}/members/{c['id']}", json={"contribution_type_id": reduced["id"], "valid_from": "2026-06-01"}
    )
    assert r.status_code == 400 and r.json()["code"] == "overlap_reason_required"
    _assign(bv, c["id"], reduced["id"], valid_from="2026-06-01", overlap_reason="Vorstandsbeschluss Härtefall")
    # Eine Spende gehört zu keiner Gruppe und darf parallel bestehen
    _assign(bv, c["id"], donation["id"], additional_amount="25.00")


def test_change_from_date_keeps_previous_state(bv):  # noqa: ANN001
    """Wechsel von Normaltarif auf ermäßigt ab einem Datum; der frühere Stand bleibt erhalten."""
    c = _contact(bv)
    normal = _type(bv, "Normaltarif", "40.00", exclusive_group="Grundbeitrag")
    reduced = _type(bv, "Ermäßigt", "20.00", exclusive_group="Grundbeitrag")
    a = _assign(bv, c["id"], normal["id"], valid_from="2025-01-01", next_invoice_date="2027-01-01")
    change = {"contribution_type_id": reduced["id"], "valid_from": "2026-07-01", "version": a["version"]}
    r = bv.client.post(f"{API}/assignments/{a['id']}/change", json=change)
    assert r.status_code == 201, r.text
    successor = r.json()
    assert successor["previous_id"] == a["id"]
    assert successor["next_invoice_date"] == "2027-01-01"  # übernommen, da nach dem Wechsel
    items = bv.client.get(f"{API}/members/{c['id']}").json()["items"]
    old = next(x for x in items if x["id"] == a["id"])
    assert old["valid_to"] == "2026-06-30" and old["next_invoice_date"] is None
    assert old["contribution_type_name"] == "Normaltarif"
    # Vorgänger mit Nachfolger lässt sich nicht löschen
    assert bv.client.delete(f"{API}/assignments/{a['id']}").status_code == 400
    # Datum vor dem Beginn ist eine Korrektur, kein Wechsel
    bad = {**change, "valid_from": "2024-01-01", "version": old["version"]}
    assert bv.client.post(f"{API}/assignments/{a['id']}/change", json=bad).status_code == 400


def test_end_assignment_stops_further_invoices(bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    a = _assign(bv, c["id"], t["id"], next_invoice_date="2027-01-01")
    r = bv.client.post(f"{API}/assignments/{a['id']}/end", json={"valid_to": "2026-12-31", "version": a["version"]})
    assert r.status_code == 200, r.text
    assert r.json()["valid_to"] == "2026-12-31" and r.json()["next_invoice"] is None
    r = bv.client.post(
        f"{API}/assignments/{a['id']}/end", json={"valid_to": "2025-01-01", "version": r.json()["version"]}
    )
    assert r.status_code == 400


def test_payer_and_correction(bv):  # noqa: ANN001
    """Abweichender Zahler, z. B. ein Elternteil für ein Kind."""
    child = _contact(bv, first_name="Paul")
    parent = _contact(bv, first_name="Petra", number="9.001")
    t = _type(bv, "Jugend", "15.00")
    _assign(bv, child["id"], t["id"], payer_contact_id=child["id"], expect=400)
    a = _assign(bv, child["id"], t["id"], payer_contact_id=parent["id"])
    assert a["payer_name"] == "Petra Probe (9.001)"
    body = {
        "contribution_type_id": t["id"],
        "valid_from": "2026-01-01",
        "additional_amount": "5.00",
        "interval": "half_yearly",
        "payer_contact_id": parent["id"],
        "version": a["version"],
    }
    r = bv.client.put(f"{API}/assignments/{a['id']}", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["interval"] == "half_yearly" and r.json()["next_invoice"]["total"] == "20.00"
    # Veralteter Stand wird abgewiesen
    assert bv.client.put(f"{API}/assignments/{a['id']}", json=body).status_code == 409


def test_validation_of_dates_and_archived_contact(bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    r = bv.client.post(
        f"{API}/members/{c['id']}",
        json={"contribution_type_id": t["id"], "valid_from": "2026-01-01", "valid_to": "2025-01-01"},
    )
    assert r.status_code == 400 and "valid_to" in r.json()["field_errors"]
    r = bv.client.post(
        f"{API}/members/{c['id']}",
        json={"contribution_type_id": t["id"], "valid_from": "2026-01-01", "next_invoice_date": "2025-12-31"},
    )
    assert r.status_code == 400 and "next_invoice_date" in r.json()["field_errors"]
    r = bv.client.post(f"{MEMBERS}/{c['id']}/archive", json={"version": c["version"], "reason": "Test"})
    assert r.status_code == 200, r.text
    _assign(bv, c["id"], t["id"], expect=400)


def test_actions_are_audited(db, bv):  # noqa: ANN001
    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    a = _assign(bv, c["id"], t["id"])
    bv.client.post(
        f"{API}/assignments/{a['id']}/end", json={"valid_to": str(date(2026, 12, 31)), "version": a["version"]}
    )
    actions = set(db.execute(select(AuditEntry.action)).scalars())
    assert {"contribution_type.created", "member_contribution.created", "member_contribution.ended"} <= actions


def test_database_rejects_overlapping_assignments_even_without_service(db, bv):  # noqa: ANN001
    """Zweite Sicherung neben der Prüfung im Dienst: Exclusion-Constraint (gleichzeitige Anfragen)."""
    import uuid

    from sqlalchemy.exc import IntegrityError

    from app.models import MemberContribution

    c = _contact(bv)
    t = _type(bv, "Normaltarif", "40.00")
    _assign(bv, c["id"], t["id"], valid_from="2026-01-01")
    db.add(
        MemberContribution(
            contact_id=uuid.UUID(c["id"]),
            contribution_type_id=uuid.UUID(t["id"]),
            interval="yearly",
            valid_from=date(2026, 6, 1),
            anchor_day=1,
        )
    )
    with pytest.raises(IntegrityError, match="ex_member_contributions_no_overlap"):
        db.flush()
    db.rollback()
