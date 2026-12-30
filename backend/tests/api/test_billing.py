"""Rechnungsentwürfe (Phase 0.3.1, V-B-04, AT-02, AT-03; Entscheidung B-12 „Entwurf mit Freigabe“).

Das Datum „heute“ wird für die Erzeugung festgesetzt, damit die Zeiträume unabhängig vom Testtag sind.
Ausschließlich frei erfundene Personen (V-X-04).
"""

import threading
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.time import berlin_today
from app.domain.contributions import add_months
from app.models import AuditEntry, Invoice, MemberContribution, Notification
from app.services import billing, organization
from app.services.audit import SYSTEM
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1/billing"
CONTRIB = "/api/internal/v1/contributions"
MEMBERS = "/api/internal/v1/members"

TODAY = date(2027, 2, 1)


@pytest.fixture
def fixed_today(monkeypatch):  # noqa: ANN001, ANN201
    def setter(day: date) -> None:
        monkeypatch.setattr("app.services.billing.berlin_today", lambda: day)
        monkeypatch.setattr("app.api.internal.billing.berlin_today", lambda: day)

    setter(TODAY)
    return setter


@pytest.fixture
def staff(db, client_factory):  # noqa: ANN001, ANN201
    """Beitragsverwaltung (Zuordnungen pflegen) und Abrechnung (Entwürfe prüfen und freigeben) in einer Person."""
    make_user(db, "abr.test", roles=["contribution_management", "member_management", "billing"], first_name="Anke")
    return login(client_factory(), "abr.test")


def _contact(s, last_name: str = "Probe", first_name: str = "Erika"):  # noqa: ANN001, ANN202
    r = s.client.post(
        MEMBERS, json={"kind": "person", "is_member": True, "last_name": last_name, "first_name": first_name}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _type(s, name: str, amount: str, valid_from: str = "2020-01-01", **extra):  # noqa: ANN001, ANN003, ANN202
    r = s.client.post(
        f"{CONTRIB}/types",
        json={"name": name, "amount": amount, "valid_from": valid_from, "default_interval": "yearly", **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _term(s, due_days: int = 30):  # noqa: ANN001, ANN202
    r = s.client.post(f"{CONTRIB}/payment-terms", json={"name": f"Test {due_days} Tage", "due_days": due_days})
    assert r.status_code == 201, r.text
    return r.json()


def _assign(s, contact_id: str, type_id: str, **extra):  # noqa: ANN001, ANN003, ANN202
    body = {"contribution_type_id": type_id, "valid_from": "2025-01-01", "next_invoice_date": "2026-01-01", **extra}
    r = s.client.post(f"{CONTRIB}/members/{contact_id}", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _drafts(s, status: str = "draft"):  # noqa: ANN001, ANN202
    r = s.client.get(API + "/invoices", params={"status": status})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------- Rechte


def test_billing_requires_billing_rights(db, client_factory, admin):  # noqa: ANN001
    """Ohne billing.*: auch Administration und Beitragsverwaltung sehen keine Rechnungen (TA-A04)."""
    make_user(db, "nur.beitrag", roles=["contribution_management", "member_management"])
    some = "00000000-0000-7000-8000-000000000000"
    for s in (admin, login(client_factory(), "nur.beitrag")):
        assert s.client.get(f"{API}/meta").status_code == 403
        assert s.client.get(f"{API}/invoices").status_code == 403
        assert s.client.get(f"{API}/due").status_code == 403
        assert s.client.post(f"{API}/generate").status_code == 403
        assert s.client.post(f"{API}/invoices/{some}/approve", json={"version": 1}).status_code == 403
        assert s.client.get(f"{API}/members/{some}").status_code == 403


def test_prepare_and_approve_can_be_split(db, client_factory, staff, fixed_today):  # noqa: ANN001
    """Vier-Augen-Prinzip über getrennte Rollen: wer vorbereitet, gibt nicht frei, und umgekehrt."""
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    make_role(db, "vorbereiten", ["billing.prepare", "members.read"])
    make_role(db, "freigeben", ["billing.approve", "members.read"])
    make_user(db, "vorbereitung", roles=["vorbereiten"])
    make_user(db, "freigabe", roles=["freigeben"])
    prep = login(client_factory(), "vorbereitung")
    appr = login(client_factory(), "freigabe")

    assert prep.client.get(f"{API}/meta").json()["can_approve"] is False
    assert prep.client.post(f"{API}/generate").json()["created"] == 1
    inv = _drafts(prep)["items"][0]
    assert prep.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]}).status_code == 403

    assert appr.client.get(f"{API}/meta").json()["can_prepare"] is False
    assert appr.client.post(f"{API}/generate").status_code == 403
    assert appr.client.get(f"{API}/members/{c['id']}").status_code == 200
    r = appr.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_granting_billing_role_requires_reason(db, admin):  # noqa: ANN001
    from app.models import Role

    user = make_user(db, "neu.abr")
    role_id = str(db.execute(select(Role.id).where(Role.key == "billing")).scalar_one())
    r = admin.client.post(f"/api/internal/v1/admin/users/{user.id}/roles", json={"role_id": role_id, "reason": ""})
    assert r.status_code == 400


# ------------------------------------------------------------------------------------------- Erzeugung


def test_generate_creates_drafts_for_due_periods_and_advances(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    term = _term(staff, 30)
    a = _assign(staff, c["id"], t["id"], additional_amount="10.00", payment_term_id=term["id"])

    due = staff.client.get(f"{API}/due").json()
    assert due["due_count"] == 2 and Decimal(due["due_sum"]) == Decimal("100.00") and due["issues"] == []
    assert db.execute(select(func.count()).select_from(Invoice)).scalar() == 0  # Vorschau ändert nichts

    r = staff.client.post(f"{API}/generate")
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 2
    page = _drafts(staff)
    assert page["total_count"] == 2 and Decimal(page["sum_total"]) == Decimal("100.00")
    first, second = page["items"]
    assert (first["period_start"], first["period_end"]) == ("2026-01-01", "2026-12-31")
    assert (second["period_start"], second["period_end"]) == ("2027-01-01", "2027-12-31")
    assert first["due_date"] == "2026-01-31" and first["origin"] == "manual"
    assert Decimal(first["base_amount"]) == Decimal("40.00") and Decimal(first["total"]) == Decimal("50.00")
    assert first["contact_name"] == "Erika Probe" == first["recipient_name"]

    listing = staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"][0]
    assert listing["id"] == a["id"] and listing["next_invoice_date"] == "2028-01-01"

    # Wiederholung erzeugt nichts doppelt (AT-03)
    again = staff.client.post(f"{API}/generate").json()
    assert again["created"] == 0
    assert db.execute(select(func.count()).select_from(Invoice)).scalar() == 2
    actions = db.execute(select(AuditEntry.action)).scalars().all()
    assert actions.count("billing.drafts_generated") == 1


def test_amount_follows_rate_at_invoice_date(db, staff, fixed_today):  # noqa: ANN001
    """AT-02: Ein ab einem Datum gültiger neuer Betrag wirkt nur auf Rechnungen ab diesem Datum."""
    change = berlin_today() + timedelta(days=1)
    if change.day > 28:
        # Ein Monat vor dem 29. bis 31. endet am Monatsende davor; der Folgetermin läge dann vor der Änderung.
        change = add_months(change.replace(day=1), 1)
    c = _contact(staff)
    t = _type(staff, "Grundbetrag", "30.00")
    r = staff.client.post(
        f"{CONTRIB}/types/{t['id']}/rates", json={"valid_from": change.isoformat(), "amount": "50.00"}
    )
    assert r.status_code == 201, r.text
    start = add_months(change, -1)
    _assign(
        staff,
        c["id"],
        t["id"],
        interval="monthly",
        valid_from=start.isoformat(),
        next_invoice_date=start.isoformat(),
    )
    fixed_today(change + timedelta(days=1))
    assert staff.client.post(f"{API}/generate").json()["created"] == 2
    totals = [Decimal(i["total"]) for i in _drafts(staff)["items"]]
    assert totals == [Decimal("30.00"), Decimal("50.00")]


def test_invoice_goes_to_payer(db, staff, fixed_today):  # noqa: ANN001
    child = _contact(staff, "Muster", "Mia")
    parent = _contact(staff, "Muster", "Max")
    t = _type(staff, "Jugend", "20.00")
    _assign(staff, child["id"], t["id"], payer_contact_id=parent["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    inv = _drafts(staff)["items"][0]
    assert inv["contact_name"] == "Mia Muster" and inv["recipient_name"] == "Max Muster"
    # Die Rechnung erscheint bei beiden Kontakten
    assert len(staff.client.get(f"{API}/members/{parent['id']}").json()) == 1
    assert len(staff.client.get(f"{API}/members/{child['id']}").json()) == 1


def test_once_interval_is_billed_once(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Aufnahmegebühr", "15.00")
    _assign(staff, c["id"], t["id"], interval="once", next_invoice_date="2027-01-15")
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    inv = _drafts(staff)["items"][0]
    assert inv["period_start"] == inv["period_end"] == "2027-01-15"
    a = db.execute(select(MemberContribution)).scalar_one()
    assert a.next_invoice_date is None


def test_ended_assignment_stops_billing(db, staff, fixed_today):  # noqa: ANN001
    """B-5 (abgeleitet): Nach dem Ende der Zuordnung entstehen keine Rechnungen mehr."""
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"], interval="monthly", valid_to="2026-12-31", next_invoice_date="2026-11-01")
    assert staff.client.post(f"{API}/generate").json()["created"] == 2
    a = db.execute(select(MemberContribution)).scalar_one()
    assert a.next_invoice_date is None


def test_cases_without_rule_are_reported_not_billed(db, staff, fixed_today):  # noqa: ANN001
    """Nichts wird stillschweigend entschieden: fehlender Betrag, Rückstand (B-15), Archiv."""
    future = _type(staff, "Neu ab 2030", "10.00", valid_from="2030-01-01")
    normal = _type(staff, "Normaltarif", "40.00")
    c1, c3, c4 = (_contact(staff, f"Fall{i}") for i in (1, 3, 4))
    _assign(staff, c1["id"], future["id"], next_invoice_date="2027-01-01")
    _assign(staff, c3["id"], normal["id"], interval="monthly", valid_from="2025-06-01", next_invoice_date="2025-06-01")
    _assign(staff, c4["id"], normal["id"], next_invoice_date="2027-01-01")
    r = staff.client.post(f"{MEMBERS}/{c4['id']}/archive", json={"version": c4["version"], "reason": "Testfall"})
    assert r.status_code == 200, r.text

    due = staff.client.get(f"{API}/due").json()
    assert due["due_count"] == 0
    assert sorted(i["code"] for i in due["issues"]) == ["archived", "backlog", "missing_rate"]
    result = staff.client.post(f"{API}/generate").json()
    assert result["created"] == 0 and len(result["issues"]) == 3
    # „Nächste Rechnung“ bleibt stehen, damit nach der Klärung nichts verloren geht
    dates = sorted(str(d) for d in db.execute(select(MemberContribution.next_invoice_date)).scalars())
    assert dates == ["2025-06-01", "2027-01-01", "2027-01-01"]


def test_free_periods_create_no_invoice(db, staff, fixed_today):  # noqa: ANN001
    """B-10 (Festlegung 21.12.2026): keine Rechnung über 0,00 €; das Datum rückt trotzdem weiter."""
    free = _type(staff, "Ehrenmitglied", "0.00")
    c = _contact(staff, "Ehrenfeld")
    _assign(staff, c["id"], free["id"], next_invoice_date="2026-01-01")
    due = staff.client.get(f"{API}/due").json()
    assert due["due_count"] == 0 and due["free_count"] == 2 and due["issues"] == []
    result = staff.client.post(f"{API}/generate").json()
    assert result["created"] == 0 and result["free_periods"] == 2 and result["issues"] == []
    assert db.execute(select(func.count()).select_from(Invoice)).scalar() == 0
    a = db.execute(select(MemberContribution)).scalar_one()
    assert str(a.next_invoice_date) == "2028-01-01"
    # Mit persönlichem Betrag ist der Zeitraum nicht mehr beitragsfrei
    c2 = _contact(staff, "Spendabel")
    _assign(staff, c2["id"], free["id"], additional_amount="5.00", next_invoice_date="2027-01-01")
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    assert Decimal(_drafts(staff)["items"][0]["total"]) == Decimal("5.00")


def test_parallel_runs_create_each_period_once(db, staff, fixed_today):  # noqa: ANN001
    """AT-03: zwei gleichzeitige Läufe gegen echte PostgreSQL erzeugen jeden Zeitraum genau einmal."""
    from app.db.session import get_sessionmaker

    t = _type(staff, "Normaltarif", "40.00")
    for i in range(8):
        c = _contact(staff, f"Parallel{i}")
        _assign(staff, c["id"], t["id"], interval="monthly", next_invoice_date="2026-11-01")
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def run() -> None:
        try:
            with get_sessionmaker()() as s:
                barrier.wait()
                billing.generate(s, SYSTEM, origin="automatic", today=TODAY)
                s.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert not errors
    # je Mitglied 01.11., 01.12., 01.01. und 01.02.2027
    assert db.execute(select(func.count()).select_from(Invoice)).scalar() == 32
    dup = db.execute(
        select(Invoice.member_contribution_id, Invoice.period_start)
        .group_by(Invoice.member_contribution_id, Invoice.period_start)
        .having(func.count() > 1)
    ).all()
    assert dup == []


def test_unique_index_blocks_second_active_invoice(db, staff, fixed_today):  # noqa: ANN001
    from sqlalchemy.exc import IntegrityError

    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    inv = db.execute(select(Invoice)).scalar_one()
    copy = Invoice(
        **{
            k: getattr(inv, k)
            for k in (
                "member_contribution_id",
                "contact_id",
                "recipient_contact_id",
                "contribution_type_id",
                "interval",
                "period_start",
                "period_end",
                "invoice_date",
                "base_amount",
                "additional_amount",
                "total",
            )
        },
        status="draft",
        origin="manual",
    )
    db.add(copy)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_daily_task_and_notification(db, staff, monkeypatch, fixed_today):  # noqa: ANN001
    from app.workers import tasks

    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    counts = tasks.invoice_drafts_generate()
    assert counts["created"] == 1
    inv = _drafts(staff)["items"][0]
    assert inv["origin"] == "automatic"
    stored = db.execute(select(Invoice)).scalar_one()
    assert stored.created_by is None
    note = db.execute(select(Notification).where(Notification.type == "billing.drafts")).scalar_one()
    assert note.link == "/abrechnung" and "1 neue Rechnungsentwürfe" in note.text
    assert tasks.invoice_drafts_generate()["created"] == 0


# ------------------------------------------------------------------------------------------- Bearbeitung


def _one_draft(s, c, t, **extra):  # noqa: ANN001, ANN003, ANN202
    _assign(s, c["id"], t["id"], next_invoice_date="2027-01-01", **extra)
    assert s.client.post(f"{API}/generate").json()["created"] == 1
    return _drafts(s)["items"][0]


def test_approve_revoke_and_bulk(db, staff, fixed_today):  # noqa: ANN001
    t = _type(staff, "Normaltarif", "40.00")
    inv = _one_draft(staff, _contact(staff, "Eins"), t)
    r = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["approved_at"]
    # veraltete Version
    assert staff.client.post(f"{API}/invoices/{inv['id']}/revoke", json={"version": inv["version"]}).status_code == 409
    r = staff.client.post(f"{API}/invoices/{inv['id']}/revoke", json={"version": r.json()["version"]})
    assert r.status_code == 200 and r.json()["status"] == "draft"

    _assign(staff, _contact(staff, "Zwei")["id"], t["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    items = _drafts(staff)["items"]
    assert len(items) == 2
    body = {
        "items": [{"id": i["id"], "version": i["version"]} for i in items] + [{"id": items[0]["id"], "version": 99}]
    }
    r = staff.client.post(f"{API}/invoices/approve", json=body)
    assert r.status_code == 200 and r.json() == {"approved": 2, "skipped": 1, "blocked": 0}
    assert _drafts(staff, "approved")["total_count"] == 2
    assert _drafts(staff)["total_count"] == 0


def test_recalculate_draft_after_correction(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Grundbetrag", "18.00")
    inv = _one_draft(staff, c, t, additional_amount="2.00")
    a = staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"][0]
    body = {
        "contribution_type_id": t["id"],
        "valid_from": a["valid_from"],
        "interval": a["interval"],
        "additional_amount": "12.00",
        "next_invoice_date": a["next_invoice_date"],
        "version": a["version"],
    }
    assert staff.client.put(f"{CONTRIB}/assignments/{a['id']}", json=body).status_code == 200
    r = staff.client.post(f"{API}/invoices/{inv['id']}/recalculate", json={"version": inv["version"]})
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["total"]) == Decimal("30.00")
    # freigegebene Rechnungen werden nicht neu berechnet
    approved = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": r.json()["version"]}).json()
    r = staff.client.post(f"{API}/invoices/{inv['id']}/recalculate", json={"version": approved["version"]})
    assert r.status_code == 400


def test_discard_requires_reason_and_can_rebill(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    inv = _one_draft(staff, c, t)
    r = staff.client.post(f"{API}/invoices/{inv['id']}/discard", json={"version": inv["version"], "reason": " "})
    assert r.status_code == 400
    r = staff.client.post(
        f"{API}/invoices/{inv['id']}/discard",
        json={"version": inv["version"], "reason": "Falscher Tarif erfasst", "rebill": True},
    )
    assert r.status_code == 200 and r.json()["status"] == "discarded"
    assert r.json()["discard_reason"] == "Falscher Tarif erfasst"
    a = db.execute(select(MemberContribution)).scalar_one()
    assert str(a.next_invoice_date) == "2027-01-01"
    # Der Zeitraum ist wieder fällig und entsteht neu; der verworfene Entwurf bleibt erhalten
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    assert _drafts(staff, "all")["total_count"] == 2


def test_rebill_only_for_latest_invoice(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"])
    staff.client.post(f"{API}/generate")
    first = _drafts(staff)["items"][0]
    r = staff.client.post(
        f"{API}/invoices/{first['id']}/discard", json={"version": first["version"], "reason": "Test", "rebill": True}
    )
    assert r.status_code == 400 and "spätere" in r.json()["message"]
    # ohne erneute Abrechnung geht es; der Zeitraum bleibt dann unberechnet
    r = staff.client.post(f"{API}/invoices/{first['id']}/discard", json={"version": first["version"], "reason": "Test"})
    assert r.status_code == 200
    assert staff.client.post(f"{API}/generate").json()["created"] == 0


# ------------------------------------------------------------------------------------------- Zuordnungen schützen


def test_billed_assignment_is_protected(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    other = _type(staff, "ermäßigt", "20.00")
    _one_draft(staff, c, t)
    a = staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"][0]
    assert staff.client.delete(f"{CONTRIB}/assignments/{a['id']}").status_code == 400
    body = {
        "contribution_type_id": other["id"],
        "valid_from": a["valid_from"],
        "next_invoice_date": a["next_invoice_date"],
        "version": a["version"],
    }
    r = staff.client.put(f"{CONTRIB}/assignments/{a['id']}", json=body)
    assert r.status_code == 400 and "contribution_type_id" in r.json()["field_errors"]
    r = staff.client.post(
        f"{CONTRIB}/assignments/{a['id']}/end", json={"valid_to": "2026-12-31", "version": a["version"]}
    )
    assert r.status_code == 400 and "valid_to" in r.json()["field_errors"]
    # Ende nach dem abgerechneten Zeitraumbeginn ist möglich (B-5: abgerechnete Zeiträume bleiben)
    r = staff.client.post(
        f"{CONTRIB}/assignments/{a['id']}/end", json={"valid_to": "2027-06-30", "version": a["version"]}
    )
    assert r.status_code == 200, r.text


def test_list_search_and_paging(db, staff, fixed_today):  # noqa: ANN001
    t = _type(staff, "Normaltarif", "40.00")
    for name in ("Albrecht", "Berger", "Conrad"):
        _assign(staff, _contact(staff, name)["id"], t["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    r = staff.client.get(f"{API}/invoices", params={"q": "berg"}).json()
    assert r["total_count"] == 1 and r["items"][0]["contact_name"].endswith("Berger")
    r = staff.client.get(f"{API}/invoices", params={"page_size": 2, "page": 2}).json()
    assert r["total_count"] == 3 and len(r["items"]) == 1
    assert staff.client.get(f"{API}/invoices", params={"status": "unbekannt"}).status_code == 422


# --------------------------------------------------------------- Geschäftsjahr, anteilige Berechnung (B-4, B-5)


def _fiscal_year_start(db, month: int) -> None:  # noqa: ANN001
    org = organization.get_organization(db).model_copy(update={"fiscal_year_start_month": month})
    organization.save_organization(db, org, None)
    db.commit()


def test_fiscal_year_entry_is_prorated(db, staff, fixed_today):  # noqa: ANN001
    """Eintritt am 15.08.: 5 von 12 Monaten bis Jahresende, danach volle Geschäftsjahre ab 01.01."""
    meta = staff.client.get(f"{CONTRIB}/meta").json()
    assert meta["fiscal_year_start_month"] == 1 and "fiscal_year" in meta["billing_bases"]
    assert "month_started" in meta["prorations"]
    c = _contact(staff)
    t = _type(staff, "Jahresbeitrag", "40.00", billing_basis="fiscal_year", proration="month_started")
    assert (t["billing_basis"], t["proration"], t["prorate_additional"]) == ("fiscal_year", "month_started", True)
    a = _assign(
        staff, c["id"], t["id"], valid_from="2026-08-15", next_invoice_date="2026-08-15", additional_amount="12.00"
    )
    nxt = a["next_invoice"]
    assert (nxt["period_to"], nxt["share_label"]) == ("2026-12-31", "anteilig 5 von 12 Monaten")
    assert (Decimal(nxt["base_amount"]), Decimal(nxt["additional_amount"]), Decimal(nxt["total"])) == (
        Decimal("16.67"),
        Decimal("5.00"),
        Decimal("21.67"),
    )

    assert staff.client.post(f"{API}/generate").json()["created"] == 2
    items = sorted(_drafts(staff)["items"], key=lambda i: i["period_start"])
    first, second = items
    assert (first["period_start"], first["period_end"], Decimal(first["total"])) == (
        "2026-08-15",
        "2026-12-31",
        Decimal("21.67"),
    )
    assert first["share_label"] == "anteilig 5 von 12 Monaten"
    assert (second["period_start"], second["period_end"], Decimal(second["total"])) == (
        "2027-01-01",
        "2027-12-31",
        Decimal("52.00"),
    )
    assert second["share_label"] is None
    assert db.get(MemberContribution, a["id"]).next_invoice_date == date(2028, 1, 1)

    # Regel geändert (zzgl. Betrag voll): Neu berechnen übernimmt sie in den Entwurf
    body = {k: t[k] for k in ("name", "kind", "default_interval", "billing_basis", "proration", "version")}
    r = staff.client.put(f"{CONTRIB}/types/{t['id']}", json={**body, "prorate_additional": False})
    assert r.status_code == 200, r.text
    r = staff.client.post(f"{API}/invoices/{first['id']}/recalculate", json={"version": first["version"]})
    assert r.status_code == 200, r.text
    assert (Decimal(r.json()["additional_amount"]), Decimal(r.json()["total"])) == (Decimal("12.00"), Decimal("28.67"))


def test_fiscal_year_free_last_months_and_other_start(db, staff, fixed_today):  # noqa: ANN001
    """Geschäftsjahr ab 01.07.; Eintritt im Mai (letzte drei Monate): beitragsfrei, ab 01.07. voller Betrag."""
    _fiscal_year_start(db, 7)
    c = _contact(staff)
    t = _type(
        staff, "Beitrag GJ", "30.00", billing_basis="fiscal_year", proration="month_following", free_last_months=3
    )
    a = _assign(staff, c["id"], t["id"], valid_from="2026-05-10", next_invoice_date="2026-05-10")
    assert a["next_invoice"]["total"] == "0.00"
    r = staff.client.post(f"{API}/generate").json()
    assert (r["created"], r["free_periods"]) == (1, 1)
    inv = _drafts(staff)["items"][0]
    assert (inv["period_start"], inv["period_end"], inv["total"]) == ("2026-07-01", "2027-06-30", "30.00")
    assert db.get(MemberContribution, a["id"]).next_invoice_date == date(2027, 7, 1)


def test_proration_requires_fiscal_year_basis(db, staff):  # noqa: ANN001
    body = {"name": "Falsch", "amount": "10.00", "valid_from": "2027-01-01", "proration": "month_started"}
    r = staff.client.post(f"{CONTRIB}/types", json=body)
    assert r.status_code == 400 and "proration" in r.json()["field_errors"]
    r = staff.client.post(f"{CONTRIB}/types", json={**body, "proration": "none", "free_last_months": 2})
    assert r.status_code == 400 and "free_last_months" in r.json()["field_errors"]
    r = staff.client.post(f"{CONTRIB}/types", json={**body, "billing_basis": "quartal"})
    assert r.status_code == 400


# ------------------------------------------------- „Ändern ab“ ohne doppelt abgerechnete Zeiträume (B-5, B-6)


def test_change_from_date_does_not_bill_period_twice(db, staff, fixed_today):  # noqa: ANN001
    """Wechsel ab 01.07. bei noch nicht abgerechnetem Jahr: Die bisherige Zuordnung rechnet 2027 ganz ab (keine
    Erstattung), die neue erst ab 01.01.2028 – sonst wären Juli bis Dezember doppelt abgerechnet."""
    c = _contact(staff)
    normal = _type(staff, "Normaltarif", "40.00", exclusive_group="Grundbeitrag")
    reduced = _type(staff, "Ermäßigt", "20.00", exclusive_group="Grundbeitrag")
    a = _assign(staff, c["id"], normal["id"], valid_from="2026-01-01", next_invoice_date="2027-01-01")
    change = {"contribution_type_id": reduced["id"], "valid_from": "2027-07-01", "version": a["version"]}

    # ausdrücklich zu frühe erste Rechnung und ein Ende vor dem frühestmöglichen Beginn werden abgewiesen
    r = staff.client.post(f"{CONTRIB}/assignments/{a['id']}/change", json={**change, "next_invoice_date": "2027-07-01"})
    assert r.status_code == 400 and r.json()["field_errors"]["next_invoice_date"] == "Frühestens 01.01.2028"
    r = staff.client.post(f"{CONTRIB}/assignments/{a['id']}/change", json={**change, "valid_to": "2027-09-30"})
    assert r.status_code == 400 and "valid_to" in r.json()["field_errors"]

    r = staff.client.post(f"{CONTRIB}/assignments/{a['id']}/change", json=change)
    assert r.status_code == 201, r.text
    successor = r.json()
    assert successor["next_invoice_date"] == "2028-01-01"

    fixed_today(date(2028, 1, 5))
    assert staff.client.post(f"{API}/generate").json()["created"] == 2
    periods = sorted((i["contribution_type_name"], i["period_start"], i["period_end"]) for i in _drafts(staff)["items"])
    assert periods == [("Ermäßigt", "2028-01-01", "2028-12-31"), ("Normaltarif", "2027-01-01", "2027-12-31")]

    # Korrektur der neuen Zuordnung auf eine Rechnung im bereits abgerechneten Zeitraum: abgewiesen
    s = next(x for x in staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"] if x["id"] == successor["id"])
    body = {
        "contribution_type_id": reduced["id"],
        "valid_from": s["valid_from"],
        "interval": s["interval"],
        "next_invoice_date": "2027-07-01",
        "version": s["version"],
    }
    r = staff.client.put(f"{CONTRIB}/assignments/{s['id']}", json=body)
    assert r.status_code == 400 and r.json()["field_errors"]["next_invoice_date"] == "Frühestens 01.01.2028"


def test_correcting_predecessor_must_not_reach_into_successor(db, staff, fixed_today):  # noqa: ANN001
    c = _contact(staff)
    normal = _type(staff, "Normaltarif", "40.00", exclusive_group="Grundbeitrag")
    reduced = _type(staff, "Ermäßigt", "20.00", exclusive_group="Grundbeitrag")
    a = _assign(staff, c["id"], normal["id"], valid_from="2026-01-01", next_invoice_date="2026-01-01")
    change = {"contribution_type_id": reduced["id"], "valid_from": "2026-07-01", "version": a["version"]}
    r = staff.client.post(f"{CONTRIB}/assignments/{a['id']}/change", json=change)
    assert r.status_code == 201, r.text
    assert r.json()["next_invoice_date"] == "2027-01-01"
    old = next(x for x in staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"] if x["id"] == a["id"])
    body = {
        "contribution_type_id": normal["id"],
        "valid_from": old["valid_from"],
        "valid_to": old["valid_to"],
        "interval": "yearly",
        "next_invoice_date": old["next_invoice_date"],
        "version": old["version"],
    }
    # unveränderte Korrektur (z. B. Notiz) bleibt möglich
    r = staff.client.put(f"{CONTRIB}/assignments/{a['id']}", json={**body, "note": "Hinweis"})
    assert r.status_code == 200, r.text
    # „Nächste Rechnung“ 30.06.2026 hieße Zeitraum bis 29.06.2027 – über den Beginn der neuen Zuordnung hinaus
    body["version"] = r.json()["version"]
    r = staff.client.put(f"{CONTRIB}/assignments/{a['id']}", json={**body, "next_invoice_date": "2026-06-30"})
    assert r.status_code == 400 and "next_invoice_date" in r.json()["field_errors"]


# ---------------------------------------------------------------------------- Vier-Augen-Prinzip (B-11)


def test_four_eyes_settings_need_own_right(db, client_factory, admin, staff):  # noqa: ANN001
    """Einschaltbar, zunächst aus; schalten darf nur, wer billing.settings hat (nicht Abrechnung, nicht Admin)."""
    r = staff.client.get(f"{API}/settings")
    assert r.status_code == 200 and r.json() == {
        "four_eyes": False,
        "billing_start": None,
        "einvoice_default_format": "zugferd",
        "debit_four_eyes": False,
        "prenotification_days": 5,
        "version": 0,
        "can_manage": False,
    }
    assert staff.client.get(f"{API}/meta").json()["four_eyes"] is False
    for s in (staff, admin):
        assert s.client.put(f"{API}/settings", json={"four_eyes": True, "version": 0}).status_code == 403
    assert admin.client.get(f"{API}/settings").status_code == 403

    make_role(db, "vorstand", ["billing.settings"])
    make_user(db, "vorstand.test", roles=["vorstand"])
    board = login(client_factory(), "vorstand.test")
    assert board.client.get(f"{API}/invoices").status_code == 403  # keine Rechnungen, nur die Einstellung
    r = board.client.put(f"{API}/settings", json={"four_eyes": True, "version": 0})
    assert r.status_code == 200, r.text
    assert r.json()["four_eyes"] is True and r.json()["can_manage"] is True
    assert board.client.put(f"{API}/settings", json={"four_eyes": False, "version": 0}).status_code == 409
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "billing.settings_changed")).scalar_one()
    assert entry.details == {
        "four_eyes": True,
        "billing_start": None,
        "einvoice_default_format": "zugferd",
        "debit_four_eyes": False,
        "prenotification_days": 5,
    }


def _four_eyes_on(db) -> None:  # noqa: ANN001
    billing.save_settings(db, billing.BillingSettingsIn(four_eyes=True, version=0), SYSTEM)
    db.commit()


def test_four_eyes_blocks_whoever_prepared(db, client_factory, staff, fixed_today):  # noqa: ANN001
    """Wer den Lauf von Hand startet oder die Zuordnung ändert, gibt nicht selbst frei; eine zweite Person schon."""
    make_role(db, "freigeben", ["billing.approve", "members.read"])
    make_user(db, "freigabe.test", roles=["freigeben"])
    second = login(client_factory(), "freigabe.test")
    c = _contact(staff)
    t = _type(staff, "Normaltarif", "40.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    inv = _drafts(staff)["items"][0]
    assert inv["approval_blocked"] is False  # ausgeschaltet: wie bisher

    _four_eyes_on(db)
    inv = _drafts(staff)["items"][0]
    assert inv["approval_blocked"] is True
    r = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 400 and r.json()["code"] == "four_eyes"
    r = staff.client.post(f"{API}/invoices/approve", json={"items": [{"id": inv["id"], "version": inv["version"]}]})
    assert r.json() == {"approved": 0, "skipped": 0, "blocked": 1}

    assert _drafts(second)["items"][0]["approval_blocked"] is False
    r = second.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_four_eyes_automatic_drafts_and_recalculation(db, client_factory, staff, fixed_today):  # noqa: ANN001
    """Unberührte automatische Entwürfe darf jede freigebende Person freigeben, auch wer die Zuordnung nicht
    angefasst hat; wer neu berechnet oder die Zuordnung ändert, ist danach gesperrt."""
    make_user(db, "beitrag.test", roles=["contribution_management", "member_management"])
    clerk = login(client_factory(), "beitrag.test")
    c = _contact(clerk)
    t = _type(clerk, "Grundbetrag", "18.00")
    a = _assign(clerk, c["id"], t["id"], next_invoice_date="2027-01-01", additional_amount="2.00")
    billing.generate(db, SYSTEM, origin="automatic", today=TODAY)
    db.commit()
    _four_eyes_on(db)
    inv = _drafts(staff)["items"][0]
    assert inv["approval_blocked"] is False  # automatisch erzeugt, Zuordnung von einer anderen Person

    # staff ändert den zzgl. Betrag und berechnet neu: jetzt gesperrt
    a = staff.client.get(f"{CONTRIB}/members/{c['id']}").json()["items"][0]
    body = {
        "contribution_type_id": t["id"],
        "valid_from": a["valid_from"],
        "interval": a["interval"],
        "additional_amount": "7.00",
        "next_invoice_date": a["next_invoice_date"],
        "version": a["version"],
    }
    assert staff.client.put(f"{CONTRIB}/assignments/{a['id']}", json=body).status_code == 200
    assert _drafts(staff)["items"][0]["approval_blocked"] is True
    r = staff.client.post(f"{API}/invoices/{inv['id']}/recalculate", json={"version": inv["version"]})
    assert r.status_code == 200 and r.json()["approval_blocked"] is True
    assert db.get(Invoice, inv["id"]).recalculated_by is not None


# ------------------------------------------------------------------- Abrechnungsbeginn / Stichtag (B-15)


def _billing_start(db, day: str | None, version: int = 0) -> None:  # noqa: ANN001
    billing.save_settings(
        db,
        billing.BillingSettingsIn(
            four_eyes=False, billing_start=date.fromisoformat(day) if day else None, version=version
        ),
        SYSTEM,
    )
    db.commit()


def test_billing_start_skips_old_periods_without_invoice(db, staff, fixed_today):  # noqa: ANN001
    """B-15 (Festlegung 21.12.2026): Neubeginn ab Stichtag. Früher beginnende Zeiträume bleiben bei WISO."""
    t = _type(staff, "Normaltarif", "40.00")
    yearly = _contact(staff, "Jahrmann")
    _assign(staff, yearly["id"], t["id"], next_invoice_date="2025-01-01")
    monthly = _contact(staff, "Monatsberg")
    _assign(staff, monthly["id"], t["id"], interval="monthly", next_invoice_date="2026-10-01")
    once = _contact(staff, "Einmalig")
    _assign(staff, once["id"], t["id"], interval="once", next_invoice_date="2026-12-15")
    _billing_start(db, "2027-01-01")

    due = staff.client.get(f"{API}/due").json()
    # jährlich 2025, 2026; monatlich Okt.–Dez. 2026; einmalig Dez. 2026 → 6 übersprungen, 2027 je einmal fällig
    assert due["before_start_count"] == 6 and due["billing_start"] == "2027-01-01"
    assert due["due_count"] == 3 and due["issues"] == []
    result = staff.client.post(f"{API}/generate").json()
    assert result["created"] == 3 and result["before_start"] == 6
    drafts = _drafts(staff)["items"]
    assert sorted(d["period_start"] for d in drafts) == ["2027-01-01", "2027-01-01", "2027-02-01"]
    dates = {a.contact_id: a.next_invoice_date for a in db.execute(select(MemberContribution)).scalars()}
    assert str(dates[uuid.UUID(yearly["id"])]) == "2028-01-01"
    assert str(dates[uuid.UUID(monthly["id"])]) == "2027-03-01"
    assert dates[uuid.UUID(once["id"])] is None  # einmalige Zahlung vor dem Stichtag: gehört zu WISO
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "billing.drafts_generated")).scalars().all()[-1]
    assert entry.details["before_start"] == 6


def test_billing_start_does_not_count_towards_backlog(db, staff, fixed_today):  # noqa: ANN001
    """Nach einem Import mit altem Datum: Zeiträume vor dem Stichtag lösen keinen Fall „zu viele Zeiträume“ aus."""
    t = _type(staff, "Monatsbeitrag", "5.00")
    c = _contact(staff, "Altbestand")
    _assign(staff, c["id"], t["id"], interval="monthly", valid_from="2020-01-01", next_invoice_date="2020-01-01")
    due = staff.client.get(f"{API}/due").json()
    assert due["due_count"] == 0 and [i["code"] for i in due["issues"]] == ["backlog"]
    _billing_start(db, "2027-01-01")
    due = staff.client.get(f"{API}/due").json()
    assert due["issues"] == [] and due["due_count"] == 2 and due["before_start_count"] == 84
    assert staff.client.post(f"{API}/generate").json()["created"] == 2


def test_billing_start_with_fiscal_year_skips_whole_started_year(db, staff, fixed_today):  # noqa: ANN001
    """Ein vor dem Stichtag begonnenes Geschäftsjahr gehört ganz zum Altbestand; danach volles Jahr."""
    t = _type(staff, "Jahresbeitrag GJ", "36.00", billing_basis="fiscal_year", proration="month_started")
    c = _contact(staff, "Stichtag")
    _assign(staff, c["id"], t["id"], next_invoice_date="2026-01-01")
    _billing_start(db, "2026-07-01")
    result = staff.client.post(f"{API}/generate").json()
    assert result["before_start"] == 1 and result["created"] == 1
    inv = _drafts(staff)["items"][0]
    assert inv["period_start"] == "2027-01-01" and Decimal(inv["total"]) == Decimal("36.00")


def test_billing_start_settings_validated_and_audited(db, client_factory, staff):  # noqa: ANN001
    make_role(db, "vorstand", ["billing.settings"])
    make_user(db, "vorstand.test", roles=["vorstand"])
    board = login(client_factory(), "vorstand.test")
    r = board.client.put(f"{API}/settings", json={"four_eyes": False, "billing_start": "01.01.2027", "version": 0})
    assert r.status_code == 422
    r = board.client.put(f"{API}/settings", json={"four_eyes": False, "billing_start": "2027-01-01", "version": 0})
    assert r.status_code == 200 and r.json()["billing_start"] == "2027-01-01"
    assert (
        staff.client.put(f"{API}/settings", json={"four_eyes": False, "billing_start": None, "version": 1}).status_code
        == 403
    )
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "billing.settings_changed")).scalar_one()
    assert entry.details == {
        "four_eyes": False,
        "billing_start": "2027-01-01",
        "einvoice_default_format": "zugferd",
        "debit_four_eyes": False,
        "prenotification_days": 5,
    }
