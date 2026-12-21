"""Festschreibung, Nummernkreise und Storno (Phase 0.3.3, V-B-06; Festlegungen S-1, S-3, B-14 vom 21.12.2026).

Lückenlose Nummern je Dokumenttyp und Jahr, Unveränderlichkeit per Datenbank-Trigger, Storno mit eigener Nummer.
Ausschließlich frei erfundene Personen und die Beispiel-IBAN aus der Dokumentation der Banken (V-X-04).
"""

import threading
from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditEntry, Invoice, InvoiceCancellation, NumberCounter
from app.services import billing, documents, organization
from app.services.audit import SYSTEM
from tests.api.test_billing import (
    API,
    _assign,
    _contact,
    _drafts,
    _term,
    _type,
)
from tests.conftest import login, make_role, make_user

ADMIN_ASSOC = "/api/internal/v1/admin/association"
ADMIN_ORG = "/api/internal/v1/admin/organization"
EXAMPLE_IBAN = "DE89370400440532013000"  # Beispiel-IBAN aus Bankdokumentationen, kein echtes Konto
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
    make_user(db, "abr.fest", roles=["contribution_management", "member_management", "billing"], first_name="Anke")
    return login(client_factory(), "abr.fest")


def _org(db, **values) -> None:  # noqa: ANN001, ANN003
    base = {"street": "Musterweg 1", "postal_code": "01234", "city": "Beispielstadt", "iban": EXAMPLE_IBAN}
    org = organization.Organization.model_validate({**organization.get_organization(db).model_dump(), **base, **values})
    organization.save_organization(db, org, None)
    db.commit()


def _term_id(s) -> str:  # noqa: ANN001
    """Zahlungsart „Überweisung 30 Tage“ – einmal angelegt, danach wiederverwendet."""
    terms = s.client.get("/api/internal/v1/contributions/payment-terms").json()
    found = [t for t in terms if t["name"] == "Test 30 Tage"]
    return found[0]["id"] if found else _term(s, 30)["id"]


def _approved(s, last_name: str = "Probe", **extra):  # noqa: ANN001, ANN003, ANN202
    """Ein freigegebener Beitrag über 40 € + zzgl. Betrag für ein neues Mitglied."""
    c = _contact(s, last_name)
    t = _type(s, f"Normaltarif {last_name}", "40.00")
    _assign(s, c["id"], t["id"], next_invoice_date="2027-01-01", payment_term_id=_term_id(s), **extra)
    assert s.client.post(f"{API}/generate").json()["created"] == 1
    inv = next(i for i in _drafts(s)["items"] if i["contact_id"] == c["id"])
    r = s.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]})
    assert r.status_code == 200, r.text
    return r.json()


def _finalize(s, inv):  # noqa: ANN001, ANN202
    return s.client.post(f"{API}/invoices/{inv['id']}/finalize", json={"version": inv["version"]})


# ------------------------------------------------------------------------------------------- Festschreibung


def test_finalize_assigns_number_snapshot_and_reference(db, staff, fixed_today):  # noqa: ANN001
    _org(db, name="Beispielverein e. V.", bic="COBADEFFXXX", bank_name="Beispielbank")
    inv = _approved(staff, additional_amount="10.00")
    assert inv["number"] is None
    r = _finalize(staff, inv)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "finalized"
    assert out["number"] == "BR-2027-00001"
    assert out["issue_date"] == "2027-02-01"
    assert out["document_type"] == "contribution_invoice" and out["document_title"] == "Beitragsrechnung"
    # Rechnungsdatum 01.02.2027 + 30 Tage Zahlungsziel; geplante Fälligkeit (31.01.) läge davor
    assert out["due_date"] == "2027-03-03"
    # B-14: Verwendungszweck „Rechnungsnummer“ (Mitglied ohne Nummer)
    assert out["payment_reference"] == "BR-2027-00001"

    row = db.get(Invoice, out["id"])
    db.refresh(row)
    assert row.issuer_snapshot["iban"] == EXAMPLE_IBAN and row.issuer_snapshot["bank_account_holder"] == (
        "Beispielverein e. V."
    )
    assert row.recipient_snapshot["last_name"] == "Probe" and row.recipient_snapshot["member"] is None
    # Ohne Standard-Textbaustein: eingebaute Ersatztexte, Platzhalter ersetzt
    assert row.text_snapshot["line_label"].startswith("Normaltarif Probe für den Zeitraum 01.01.2027 bis")
    assert row.text_snapshot["payment_method"] == "transfer"
    audit = db.execute(select(AuditEntry).where(AuditEntry.action == "invoice.finalized")).scalars().all()
    assert len(audit) == 1 and audit[0].details == {"number": "BR-2027-00001"}


def test_payment_reference_contains_member_number(db, staff, fixed_today):  # noqa: ANN001
    """B-14: Verwendungszweck „Rechnungsnummer, Mitgliedsnummer“; die Rechnung geht an den Zahler."""
    _org(db)
    r = staff.client.post(
        "/api/internal/v1/members",
        json={"kind": "person", "is_member": True, "last_name": "Nummer", "first_name": "Nina", "number": "10.081"},
    )
    assert r.status_code == 201, r.text
    member = r.json()
    payer = _contact(staff, "Zahler", "Zora")
    t = _type(staff, "Familientarif", "30.00")
    _assign(
        staff,
        member["id"],
        t["id"],
        next_invoice_date="2027-01-01",
        payment_term_id=_term(staff, 14)["id"],
        payer_contact_id=payer["id"],
    )
    staff.client.post(f"{API}/generate")
    inv = _drafts(staff)["items"][0]
    inv = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]}).json()
    out = _finalize(staff, inv).json()
    assert out["payment_reference"] == "BR-2027-00001, 10.081"
    row = db.get(Invoice, out["id"])
    db.refresh(row)
    assert row.recipient_snapshot["last_name"] == "Zahler"
    assert row.recipient_snapshot["member"] == {"number": "10.081", "name": "Nina Nummer"}


def test_template_placeholders_are_rendered_into_snapshot(db, staff, fixed_today):  # noqa: ANN001
    _org(db, name="Beispielverein e. V.")
    tpl = staff.client.post(
        "/api/internal/v1/contributions/text-templates",
        json={
            "name": "Fest",
            "title": "Mitgliedsbeitrag {tarif}",
            "line_label": "{tarif} {zeitraum_von}–{zeitraum_bis}",
            "intro": "Guten Tag {name},",
            "closing": "{vereinsname}",
            "payment_note": "Bitte {betrag} bis {faelligkeit} auf {vereins_iban} mit {rechnungsnummer}.",
            "is_default": True,
        },
    )
    assert tpl.status_code == 201, tpl.text
    inv = _approved(staff, "Text", additional_amount="2.50")
    r = _finalize(staff, inv)
    assert r.status_code == 200, r.text
    row = db.get(Invoice, inv["id"])
    db.refresh(row)
    assert row.text_snapshot["template"] == "Fest"
    assert row.text_snapshot["intro"] == "Guten Tag Erika Text,"
    assert row.text_snapshot["payment_note"] == (
        "Bitte 42,50 € bis 03.03.2027 auf DE89 3704 0044 0532 0130 00 mit BR-2027-00001."
    )
    assert row.text_snapshot["closing"] == "Beispielverein e. V."


def test_finalize_requirements(db, staff, fixed_today):  # noqa: ANN001
    inv = _approved(staff)
    # Anschrift des Vereins fehlt
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "Anschrift des Vereins" in r.json()["message"]
    assert staff.client.get(f"{API}/meta").json()["finalize_problems"]
    # Überweisung ohne Bankverbindung des Vereins
    _org(db, iban=None)
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "Bankverbindung" in r.json()["message"]
    # Entwurf (nicht freigegeben)
    _org(db)
    draft_c = _contact(staff, "Entwurf")
    t = _type(staff, "Tarif Entwurf", "10.00")
    _assign(staff, draft_c["id"], t["id"], next_invoice_date="2027-01-01", payment_term_id=_term(staff, 14)["id"])
    staff.client.post(f"{API}/generate")
    draft = _drafts(staff)["items"][0]
    assert _finalize(staff, draft).status_code == 400
    # keine Nummer verbraucht
    assert db.execute(select(func.count()).select_from(NumberCounter)).scalar() == 0
    assert _finalize(staff, inv).json()["number"] == "BR-2027-00001"


def test_finalize_without_payment_term_or_with_unusable_template(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    c = _contact(staff, "Ohne")
    t = _type(staff, "Tarif ohne Zahlungsart", "20.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    inv = _drafts(staff)["items"][0]
    inv = staff.client.post(f"{API}/invoices/{inv['id']}/approve", json={"version": inv["version"]}).json()
    r = _finalize(staff, inv)
    assert r.status_code == 400 and "keine Zahlungsart" in r.json()["message"]

    tpl = staff.client.post(
        "/api/internal/v1/contributions/text-templates",
        json={
            "name": "Mandat",
            "title": "Beitrag",
            "line_label": "{tarif}",
            "payment_note": "Mandat {mandatsreferenz}",
        },
    ).json()
    inv2 = _approved(staff, "Mandat", text_template_id=tpl["id"])
    r = _finalize(staff, inv2)
    assert r.status_code == 400 and "Zahlungshinweis" in r.json()["message"]
    assert db.execute(select(func.count()).select_from(NumberCounter)).scalar() == 0


def test_numbers_are_gapless_per_type_and_year(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    a, b = _approved(staff, "Anna", interval="once"), _approved(staff, "Berta", interval="once")
    assert _finalize(staff, a).json()["number"] == "BR-2027-00001"
    assert _finalize(staff, b).json()["number"] == "BR-2027-00002"
    fixed_today(date(2028, 1, 2))
    c = _approved(staff, "Clara", interval="once")
    assert _finalize(staff, c).json()["number"] == "BR-2028-00001"


def test_bulk_finalize_skips_and_reports(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    ok1, ok2 = _approved(staff, "Eins"), _approved(staff, "Zwei")
    c = _contact(staff, "Drei")
    t = _type(staff, "Tarif Drei", "20.00")
    _assign(staff, c["id"], t["id"], next_invoice_date="2027-01-01")
    staff.client.post(f"{API}/generate")
    bad = _drafts(staff)["items"][0]
    bad = staff.client.post(f"{API}/invoices/{bad['id']}/approve", json={"version": bad["version"]}).json()
    body = {
        "items": [
            {"id": ok1["id"], "version": ok1["version"]},
            {"id": bad["id"], "version": bad["version"]},
            {"id": ok2["id"], "version": ok2["version"]},
            {"id": ok2["id"], "version": 99},
        ]
    }
    r = staff.client.post(f"{API}/invoices/finalize", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["finalized"] == 2 and out["failed"] == 1 and out["skipped"] == 1
    # Die nicht festschreibbare Rechnung verbraucht keine Nummer: lückenlos 1, 2
    assert out["numbers"] == ["BR-2027-00001", "BR-2027-00002"]
    assert "Drei" in out["messages"][0] and "Zahlungsart" in out["messages"][0]
    assert db.get(Invoice, bad["id"]).status == "approved"


def test_parallel_finalize_gets_distinct_gapless_numbers(db, staff, fixed_today):  # noqa: ANN001
    """AT-03 für Nummern: gleichzeitige Festschreibungen gegen echte PostgreSQL ergeben 1..n ohne Lücke."""
    from app.db.session import get_sessionmaker

    _org(db)
    ids = [_approved(staff, f"Parallel{i}")["id"] for i in range(6)]
    barrier = threading.Barrier(len(ids))
    errors: list[BaseException] = []

    def run(invoice_id: str) -> None:
        try:
            with get_sessionmaker()() as s:
                inv = s.get(Invoice, invoice_id)
                barrier.wait()
                billing.finalize(s, inv, inv.version, SYSTEM)
                s.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in ids]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert not errors
    numbers = sorted(db.execute(select(Invoice.number).where(Invoice.number.is_not(None))).scalars())
    assert numbers == [f"BR-2027-{n:05d}" for n in range(1, 7)]


# ------------------------------------------------------------------------------------------- Unveränderlichkeit


def test_finalized_invoice_is_immutable_in_database(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    inv = _finalize(staff, _approved(staff)).json()
    for stmt in (
        "UPDATE invoices SET total = 1, base_amount = 1, additional_amount = 0 WHERE id = :i",
        "UPDATE invoices SET status = 'draft' WHERE id = :i",
        "UPDATE invoices SET number = 'X-1' WHERE id = :i",
        "DELETE FROM invoices WHERE id = :i",
    ):
        with pytest.raises(DBAPIError, match="Festgeschriebene Rechnung"):
            db.execute(text(stmt), {"i": inv["id"]})
        db.rollback()
    # Verwerfen und Neu berechnen sind gesperrt
    r = staff.client.post(f"{API}/invoices/{inv['id']}/discard", json={"version": inv["version"], "reason": "x"})
    assert r.status_code == 400 and "stornieren" in r.json()["message"]
    assert staff.client.post(f"{API}/invoices/{inv['id']}/revoke", json={"version": inv["version"]}).status_code == 400
    r = staff.client.post(f"{API}/invoices/{inv['id']}/recalculate", json={"version": inv["version"]})
    assert r.status_code == 400


# ------------------------------------------------------------------------------------------- Storno


def _cancel(s, inv, reason: str = "Doppelt erfasst", rebill: bool = False):  # noqa: ANN001, ANN202
    return s.client.post(
        f"{API}/invoices/{inv['id']}/cancel", json={"version": inv["version"], "reason": reason, "rebill": rebill}
    )


def test_cancel_creates_own_document_and_keeps_original(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    inv = _finalize(staff, _approved(staff)).json()
    r = _cancel(staff, inv, reason="  ")
    assert r.status_code == 400
    r = _cancel(staff, inv)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "cancelled" and out["number"] == "BR-2027-00001"
    assert out["cancellation"]["number"] == "ST-2027-00001" and out["cancellation"]["reason"] == "Doppelt erfasst"
    assert out["cancellation"]["rebill"] is False
    # zweites Storno nicht möglich
    assert _cancel(staff, out).status_code == 400
    # Storno ist unveränderlich
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("DELETE FROM invoice_cancellations"))
    db.rollback()
    # Storno ist kein Zeitraum mehr: Liste „storniert“, Summe der festgeschriebenen 0
    assert _drafts(staff, "cancelled")["total_count"] == 1
    assert _drafts(staff, "finalized")["total_count"] == 0
    assert db.execute(select(func.count()).select_from(InvoiceCancellation)).scalar() == 1


def test_cancel_with_rebill_creates_new_draft(db, staff, fixed_today):  # noqa: ANN001
    _org(db)
    inv = _finalize(staff, _approved(staff)).json()
    r = _cancel(staff, inv, rebill=True)
    assert r.status_code == 200, r.text
    assert staff.client.post(f"{API}/generate").json()["created"] == 1
    new = _drafts(staff)["items"][0]
    assert new["period_start"] == inv["period_start"] and new["id"] != inv["id"]


def test_cancel_only_finalized_and_needs_own_right(db, client_factory, staff, fixed_today):  # noqa: ANN001
    _org(db)
    approved = _approved(staff, "Frei")
    assert _cancel(staff, approved).status_code == 400
    inv = _finalize(staff, _approved(staff, "Fest")).json()
    make_role(db, "nur_freigabe", ["billing.approve", "members.read"])
    make_user(db, "freigabe.fest", roles=["nur_freigabe"])
    appr = login(client_factory(), "freigabe.fest")
    assert appr.client.get(f"{API}/meta").json()["can_cancel"] is False
    assert _cancel(appr, inv).status_code == 403
    # Nur Stornieren: sieht die Rechnungen, kann aber nicht festschreiben
    make_role(db, "nur_storno", ["invoices.cancel", "members.read"])
    make_user(db, "storno.fest", roles=["nur_storno"])
    canc = login(client_factory(), "storno.fest")
    assert canc.client.get(f"{API}/invoices", params={"status": "finalized"}).json()["total_count"] == 1
    assert _finalize(canc, approved).status_code == 403
    assert _cancel(canc, inv).status_code == 200


# ------------------------------------------------------------------------------------------- Einstellungen


def test_document_numbers_settings(db, admin, staff, fixed_today):  # noqa: ANN001
    _org(db)
    r = admin.client.get(ADMIN_ASSOC)
    assert r.status_code == 200
    d = r.json()["document_numbers"]
    assert d["contribution_invoice"] == {"title": "Beitragsrechnung", "prefix": "BR", "width": 5}
    assert d["version"] == 0
    body = {
        "version": 0,
        "contribution_invoice": {"title": "Beitragsanforderung", "prefix": "BA", "width": 4},
        "invoice": d["invoice"],
        "cancellation": d["cancellation"],
    }
    # gleiche Präfixe sind nicht zulässig
    clash = {**body, "cancellation": {"title": "Storno", "prefix": "ba", "width": 5}}
    r = admin.client.put(f"{ADMIN_ASSOC}/document-numbers", json=clash)
    assert r.status_code == 400 and r.json()["field_errors"] == {"cancellation.prefix": "Präfix bereits vergeben"}
    assert (
        admin.client.put(
            f"{ADMIN_ASSOC}/document-numbers",
            json={**body, "invoice": {"title": "Rechnung", "prefix": "R-E", "width": 5}},
        ).status_code
        == 422
    )
    r = admin.client.put(f"{ADMIN_ASSOC}/document-numbers", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["preview"]["contribution_invoice"].startswith("BA-") and r.json()["version"] == 1
    out = _finalize(staff, _approved(staff)).json()
    assert out["number"] == "BA-2027-0001" and out["document_title"] == "Beitragsanforderung"
    # Fachrollen dürfen das nicht, Administration ohne Fachrechte sieht keine Rechnungen (TA-A04)
    assert staff.client.put(f"{ADMIN_ASSOC}/document-numbers", json=body).status_code == 403
    assert admin.client.get(f"{API}/invoices").status_code == 403
    assert (
        db.execute(
            select(func.count()).select_from(AuditEntry).where(AuditEntry.action == "config.document_numbers.updated")
        ).scalar()
        == 1
    )


def test_number_format_unit() -> None:
    fmt = documents.DocumentFormat(title="Beitragsrechnung", prefix="BR", width=5)
    assert fmt.format(2027, 42) == "BR-2027-00042"
    assert documents.format_euro(documents.Decimal("1234.5")) == "1.234,50 €"
    assert documents.format_euro(documents.Decimal("0")) == "0,00 €"


def test_organization_bank_details_validated(db, admin):  # noqa: ANN001
    r = admin.client.get(ADMIN_ORG)
    version = r.json()["version"]
    bad = admin.client.put(ADMIN_ORG, json={"version": version, "values": {"iban": "DE00 1234", "bic": "XYZ"}})
    assert bad.status_code == 400
    assert set(bad.json()["field_errors"]) == {"iban", "bic"}
    ok = admin.client.put(
        ADMIN_ORG,
        json={"version": version, "values": {"iban": "de89 3704 0044 0532 0130 00", "bic": "cobadeffxxx"}},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["iban"] == EXAMPLE_IBAN and ok.json()["bic"] == "COBADEFFXXX"
