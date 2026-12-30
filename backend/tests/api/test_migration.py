"""Datenübernahme: Stichtag und Abstimmungsprotokolle (Phase 0.9.0, V-I-06, AT-15, Entscheidungen M-1 bis M-8).

Ausschließlich erfundene Personen, Beiträge, Konten und Beträge (V-X-04). Vergleichswerte „aus WISO“ sind von Hand
gesetzte Testzahlen.
"""

from __future__ import annotations

import io
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import (
    AccountTransaction,
    AuditEntry,
    Contact,
    ContributionRate,
    ContributionType,
    FinanceAccount,
    MemberBankAccount,
    MemberContribution,
    Notification,
    Reconciliation,
    SepaMandate,
    Setting,
)
from tests.conftest import login, make_role, make_user

API = "/api/internal/v1/migration"
CUTOFF = date(2027, 1, 1)


@pytest.fixture
def finance_a(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "kasse.eins", roles=["finance"], first_name="Karla", last_name="Kasse")
    return login(client_factory(), "kasse.eins")


@pytest.fixture
def finance_b(db, client_factory):  # noqa: ANN001, ANN201
    make_user(db, "kasse.zwei", roles=["finance"], first_name="Bruno", last_name="Beleg")
    return login(client_factory(), "kasse.zwei")


def _contact(db, last: str, **values) -> Contact:  # noqa: ANN001, ANN003
    c = Contact(kind="person", is_member=values.pop("is_member", True), last_name=last, **values)
    db.add(c)
    db.flush()
    return c


def _ctype(db, name: str, amount: str, **values) -> ContributionType:  # noqa: ANN001, ANN003
    t = ContributionType(name=name, kind=values.pop("kind", "contribution"), default_interval="yearly", **values)
    db.add(t)
    db.flush()
    db.add(ContributionRate(contribution_type_id=t.id, valid_from=date(2020, 1, 1), amount=Decimal(amount)))
    db.flush()
    return t


def _assign(db, c: Contact, t: ContributionType, interval: str = "yearly", **values) -> None:  # noqa: ANN001, ANN003
    db.add(
        MemberContribution(
            contact_id=c.id,
            contribution_type_id=t.id,
            interval=interval,
            valid_from=values.pop("valid_from", date(2025, 1, 1)),
            anchor_day=1,
            **values,
        )
    )
    db.flush()


def _bank(db, c: Contact, **values) -> MemberBankAccount:  # noqa: ANN001, ANN003
    b = MemberBankAccount(
        contact_id=c.id,
        iban_masked="DE00 **** **** **** **00 00",
        iban_encrypted=b"fiktiv",
        iban_hmac="0" * 64,
        **values,
    )
    db.add(b)
    db.flush()
    return b


def _mandate(db, c: Contact, b: MemberBankAccount, ref: str, **values) -> None:  # noqa: ANN001, ANN003
    db.add(
        SepaMandate(
            contact_id=c.id,
            bank_account_id=b.id,
            reference=ref,
            signed_on=values.pop("signed_on", date(2026, 6, 1)),
            creditor_id="DE98ZZZ09999999999",
            **values,
        )
    )
    db.flush()


@pytest.fixture
def data(db):  # noqa: ANN001, ANN201
    """Fiktiver Bestand zum Stichtag 01.01.2027."""
    a = _contact(db, "Aktiv", entry_date=date(2020, 3, 1))
    b = _contact(db, "Bleibt", entry_date=date(2019, 1, 1), exit_date=date(2027, 1, 1))
    _contact(db, "Ausgetreten", entry_date=date(2010, 1, 1), exit_date=date(2026, 12, 31))
    _contact(db, "Künftig", entry_date=date(2027, 2, 1))
    _contact(db, "Archiviert", entry_date=date(2015, 1, 1), archived_at=datetime(2026, 1, 1, tzinfo=UTC))
    k = _contact(db, "Kontakt", is_member=False)
    adult = _ctype(db, "Erwachsene", "60.00")
    youth = _ctype(db, "Jugend", "5.00")
    _ctype(db, "Spende Pool", "10.00", kind="donation")
    _assign(db, a, adult, additional_amount=Decimal("12.00"))  # 72,00 im Jahr
    _assign(db, b, youth, interval="monthly")  # 60,00 im Jahr
    _assign(db, k, adult, valid_from=date(2027, 2, 1))  # erst nach dem Stichtag
    ba = _bank(db, a)
    _bank(db, b, valid_to=date(2026, 12, 31))  # am Stichtag nicht mehr gültig
    _mandate(db, a, ba, "M-0001")
    _mandate(db, a, ba, "M-0002", revoked_at=datetime(2026, 7, 1, tzinfo=UTC), revoked_on=date(2026, 7, 1))
    _mandate(db, a, ba, "M-0003", mandate_type="one_off", use_count=1)
    cash = FinanceAccount(
        kind="cash", name="Barkasse", short_code="KASSE", opening_balance=Decimal("100.00"), opening_date=CUTOFF
    )
    old = FinanceAccount(
        kind="cash",
        name="Handkasse",
        short_code="HAND",
        opening_balance=Decimal("20.00"),
        opening_date=date(2026, 1, 1),
    )
    db.add_all([cash, old])
    db.flush()
    db.add_all(
        [
            AccountTransaction(
                account_id=old.id, booking_date=date(2026, 5, 1), amount=Decimal("15.50"), source="manual"
            ),
            AccountTransaction(account_id=old.id, booking_date=CUTOFF, amount=Decimal("-3.00"), source="manual"),
        ]
    )
    db.commit()
    return {"adult": adult, "youth": youth, "cash": cash, "old": old}


def _set_cutoff(s, value: str | None, version: int | None = None):  # noqa: ANN001, ANN202
    if version is None:
        version = s.client.get(API).json()["settings_version"]
    return s.client.put(f"{API}/settings", json={"cutoff_date": value, "version": version})


def _create(s, title: str = "Testmigration"):  # noqa: ANN001, ANN202
    r = s.client.post(f"{API}/reconciliations", json={"title": title})
    assert r.status_code == 201, r.text
    return r.json()


def _put(s, rec, entries=None, free_rows=None, title=None):  # noqa: ANN001, ANN202
    return s.client.put(
        f"{API}/reconciliations/{rec['id']}",
        json={
            "title": title or rec["title"],
            "entries": entries or {},
            "free_rows": free_rows or [],
            "version": rec["version"],
        },
    )


def _rows(rec) -> dict[str, dict]:  # noqa: ANN001
    return {r["key"]: r for r in rec["rows"]}


def _matching_entries(rec) -> dict[str, dict]:  # noqa: ANN001
    return {r["key"]: {"wiso": r["app"]} for r in rec["rows"] if not r["free"]}


# ------------------------------------------------------------------------------------------------ Rechte


def test_rights(db, client_factory, finance_a, admin):  # noqa: ANN001
    """Nur mit migration.reconcile (Rolle „Finanzen“ bei Neuinstallation, M-5); Administration ohne Zugriff."""
    make_user(db, "mitglied.verw", roles=["member_management"])
    make_role(db, "nur_uebernahme", ["migration.reconcile"])
    make_user(db, "nur.uebernahme", roles=["nur_uebernahme"])
    assert finance_a.client.get(API).status_code == 200
    assert login(client_factory(), "nur.uebernahme").client.get(API).status_code == 200
    other = login(client_factory(), "mitglied.verw").client
    for s in (other, admin.client):
        assert s.get(API).status_code == 403
        assert s.put(f"{API}/settings", json={"cutoff_date": "2027-01-01", "version": 0}).status_code == 403
        assert s.post(f"{API}/reconciliations", json={"title": "X"}).status_code == 403


# ------------------------------------------------------------------------------------------------ Stichtag


def test_cutoff_must_be_fiscal_year_start_and_hints(db, finance_a):  # noqa: ANN001
    """Eigener Stichtag (M-1), nur ein Geschäftsjahresbeginn; Hinweis bei fehlendem/abweichendem Abrechnungsbeginn."""
    r = _set_cutoff(finance_a, "2027-03-01")
    assert r.status_code == 400
    assert "cutoff_date" in r.json()["field_errors"]
    r = _set_cutoff(finance_a, "2027-01-01")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cutoff_date"] == "2027-01-01"
    assert any("nicht gesetzt" in h for h in body["hints"])
    assert _set_cutoff(finance_a, "2028-01-01", version=0).status_code == 409
    db.add(Setting(key="billing", value={"billing_start": "2026-01-01"}))
    db.commit()
    body = finance_a.client.get(API).json()
    assert any("weicht" in h and "01.01.2026" in h for h in body["hints"])
    setting = db.get(Setting, "billing")
    setting.value = {"billing_start": "2027-01-01"}
    db.commit()
    assert finance_a.client.get(API).json()["hints"] == []
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "migration.settings_changed")) is not None


def test_create_requires_cutoff(finance_a):  # noqa: ANN001
    r = finance_a.client.post(f"{API}/reconciliations", json={"title": "Testmigration"})
    assert r.status_code == 400
    assert "cutoff_date" in r.json()["field_errors"]


# ------------------------------------------------------------------------------------------------ Werte


def test_app_values_at_cutoff(db, finance_a, data):  # noqa: ANN001
    """Feste Zeilen (M-2) mit den Werten der Anwendung zum Stichtag."""
    assert _set_cutoff(finance_a, "2027-01-01").status_code == 200
    rows = _rows(_create(finance_a))
    adult, youth = data["adult"].id, data["youth"].id
    expected = {
        "contacts": "5",
        "members_total": "4",
        "members_active": "2",  # Aktiv und Bleibt (Austritt am Stichtag zählt noch)
        "members_left": "1",
        f"contribution:{adult}:count": "1",
        f"contribution:{adult}:sum": "72.00",
        f"contribution:{youth}:count": "1",
        f"contribution:{youth}:sum": "60.00",
        "bank_contacts": "1",
        "mandates_valid": "1",
        f"account:{data['cash'].id}": "100.00",
        f"account:{data['old'].id}": "35.50",  # Buchung am Stichtag zählt nicht zum Anfangsbestand
    }
    for key, value in expected.items():
        assert Decimal(rows[key]["app"]) == Decimal(value), key
    assert not any(k.startswith("contribution:") and "Spende" in r["label"] for k, r in rows.items())
    assert all(r["status"] == "missing" and r["needs_reason"] for r in rows.values())


# ------------------------------------------------------------------------------------------------ Ablauf


def test_entries_validation(finance_a, data):  # noqa: ANN001
    assert _set_cutoff(finance_a, "2027-01-01").status_code == 200
    rec = _create(finance_a)
    assert _put(finance_a, rec, {"contacts": {"wiso": "6.5"}}).status_code == 400
    assert _put(finance_a, rec, {"members_total": {"wiso": "-1"}}).status_code == 400
    assert _put(finance_a, rec, {f"account:{data['cash'].id}": {"wiso": "1.234"}}).status_code == 400
    assert _put(finance_a, rec, {"unbekannt": {"wiso": "1"}}).status_code == 400
    assert _put(finance_a, rec, free_rows=[{"label": "  ", "unit": "count"}]).status_code == 400
    r = _put(
        finance_a,
        rec,
        {"contacts": {"wiso": "5"}},
        [{"label": "Offene Posten in WISO", "unit": "amount", "wiso": "120.00", "app": "120.00"}],
    )
    assert r.status_code == 200, r.text
    rows = _rows(r.json())
    assert rows["contacts"]["status"] == "match"
    assert rows["free:0"]["status"] == "match" and rows["free:0"]["group"] == "Weitere Vergleiche"


def test_submit_confirm_twice_and_pdf(db, finance_a, finance_b, data):  # noqa: ANN001
    """Begründung Pflicht (M-3); Vorlegen hält Werte fest; zwei verschiedene Personen bestätigen; PDF (M-4)."""
    assert _set_cutoff(finance_a, "2027-01-01").status_code == 200
    rec = _create(finance_a, "Übernahme")
    entries = _matching_entries(rec)
    entries["members_active"] = {"wiso": "3"}
    rec = _put(finance_a, rec, entries).json()
    r = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/submit", json={"version": rec["version"]})
    assert r.status_code == 400
    assert r.json()["code"] == "reasons_missing"
    entries["members_active"]["reason"] = "kurz"
    rec = _put(finance_a, rec, entries).json()
    assert (
        finance_a.client.post(f"{API}/reconciliations/{rec['id']}/submit", json={"version": rec["version"]}).status_code
        == 400
    )
    entries["members_active"]["reason"] = "WISO zählt Austritte am Stichtag nicht mehr mit."
    rec = _put(finance_a, rec, entries).json()
    r = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/submit", json={"version": rec["version"]})
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["status"] == "submitted" and rec["deviation"] == 1 and rec["missing"] == 0
    # Werte sind festgehalten: spätere Änderungen am Bestand ändern das Protokoll nicht
    _contact(db, "Nachzügler", entry_date=date(2020, 1, 1))
    db.commit()
    assert _rows(finance_a.client.get(f"{API}/reconciliations/{rec['id']}").json())["members_active"]["app"] == "2"
    assert _put(finance_a, rec, entries).status_code == 409
    # Hinweis in der Glocke für alle mit dem Recht
    assert db.scalar(select(Notification).where(Notification.type == "migration.reconciliation")) is not None
    # erste Bestätigung durch die vorlegende Person ist erlaubt, eine zweite durch dieselbe nicht
    r = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]})
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["status"] == "submitted" and rec["first_confirmed_by_me"] is True
    r = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]})
    assert r.status_code == 409
    assert finance_a.client.get(f"{API}/reconciliations/{rec['id']}/pdf").status_code == 409
    r = finance_b.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]})
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["status"] == "confirmed"
    assert [c["name"] for c in rec["confirmations"]] == ["Karla Kasse", "Bruno Beleg"]
    r = finance_b.client.get(f"{API}/reconciliations/{rec['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    pdf_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    for needle in ("Abstimmungsprotokoll Datenübernahme", "01.01.2027", "Karla Kasse", "Bruno Beleg", "weicht ab"):
        assert needle in pdf_text, needle
    assert "WISO zählt Austritte" in pdf_text
    # bestätigt: unveränderlich, nicht löschbar, auch nicht zurückweisbar
    assert _put(finance_a, rec, entries).status_code == 409
    assert (
        finance_a.client.delete(f"{API}/reconciliations/{rec['id']}", params={"version": rec["version"]}).status_code
        == 409
    )
    r = finance_a.client.post(
        f"{API}/reconciliations/{rec['id']}/reject",
        json={"reason": "Doch noch einmal prüfen", "version": rec["version"]},
    )
    assert r.status_code == 409
    actions = set(db.scalars(select(AuditEntry.action).where(AuditEntry.action.like("migration.%"))))
    assert {
        "migration.reconciliation_created",
        "migration.reconciliation_submitted",
        "migration.reconciliation_confirmed",
        "migration.reconciliation_pdf",
    } <= actions
    overview = finance_a.client.get(API).json()
    assert overview["items"][0]["confirmed_by"] == ["Karla Kasse", "Bruno Beleg"]


def test_database_protects_confirmed(db, finance_a, finance_b, data):  # noqa: ANN001
    """Trigger: bestätigte Protokolle unveränderlich und nicht löschbar, auch an der Anwendung vorbei (M-4, M-7)."""
    assert _set_cutoff(finance_a, "2027-01-01").status_code == 200
    rec = _create(finance_a)
    rec = _put(finance_a, rec, _matching_entries(rec)).json()
    rec = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/submit", json={"version": rec["version"]}).json()
    rec = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]}).json()
    rec = finance_b.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]}).json()
    assert rec["status"] == "confirmed"
    for stmt in (
        "UPDATE reconciliations SET title = 'geändert' WHERE id = :id",
        "UPDATE reconciliations SET snapshot = '{}' WHERE id = :id",
        "DELETE FROM reconciliations WHERE id = :id",
    ):
        with pytest.raises(DBAPIError):
            db.execute(text(stmt), {"id": rec["id"]})
        db.rollback()
    # Löschen eines Benutzerkontos setzt nur den Verweis auf NULL; der Name bleibt im Protokoll
    db.execute(text("UPDATE reconciliations SET first_confirmed_by = NULL WHERE id = :id"), {"id": rec["id"]})
    db.commit()
    assert db.get(Reconciliation, rec["id"]).confirmed_names[0]["name"] == "Karla Kasse"


def test_reject_and_delete_draft(db, finance_a, finance_b, data):  # noqa: ANN001
    """Zurückweisen mit Grund macht wieder einen Entwurf; Entwürfe lassen sich löschen, vorgelegte nicht."""
    assert _set_cutoff(finance_a, "2027-01-01").status_code == 200
    rec = _create(finance_a)
    rec = _put(finance_a, rec, _matching_entries(rec)).json()
    rec = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/submit", json={"version": rec["version"]}).json()
    rec = finance_a.client.post(f"{API}/reconciliations/{rec['id']}/confirm", json={"version": rec["version"]}).json()
    assert (
        finance_a.client.delete(f"{API}/reconciliations/{rec['id']}", params={"version": rec["version"]}).status_code
        == 409
    )
    r = finance_b.client.post(
        f"{API}/reconciliations/{rec['id']}/reject", json={"reason": "zu", "version": rec["version"]}
    )
    assert r.status_code == 400
    r = finance_b.client.post(
        f"{API}/reconciliations/{rec['id']}/reject",
        json={"reason": "Kontostand der Kasse noch einmal zählen", "version": rec["version"]},
    )
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["status"] == "draft" and rec["confirmations"] == []
    assert rec["reject_reason"] == "Kontostand der Kasse noch einmal zählen" and rec["rejected_by"] == "Bruno Beleg"
    assert db.get(Reconciliation, rec["id"]).snapshot is None
    r = finance_a.client.delete(f"{API}/reconciliations/{rec['id']}", params={"version": rec["version"]})
    assert r.status_code == 204
    assert finance_a.client.get(f"{API}/reconciliations/{rec['id']}").status_code == 404
