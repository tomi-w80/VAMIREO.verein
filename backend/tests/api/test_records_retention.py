"""Löschliste für Buchhaltungsunterlagen (0.9.3, TA-X06, OE-15, Entscheidungen LB-1 bis LB-4).

Ausschließlich erfundene Personen, Beträge und Steuerangaben (V-X-04). Die Unterlagen entstehen 2027; der Stichtag der
Löschliste wird auf 2036 (8 Jahre abgelaufen) bzw. 2038 (10 Jahre abgelaufen) gesetzt.
"""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.models import (
    AccountTransaction,
    AuditEntry,
    DeletionRequest,
    Document,
    Donation,
    DonationReceipt,
    Invoice,
    Project,
    RenderedDocument,
)
from app.services import records_retention as rec
from tests.api.test_donations import (  # noqa: F401 – Fixtures und Hilfen
    DON,
    EXEMPTION,
    _paid_invoice,
    _person,
    _release,
    day,
)
from tests.api.test_finance import FIN, _cash, _entry, treasurer  # noqa: F401 – Fixtures
from tests.api.test_funding import _pdf, _upload
from tests.api.test_funding import _setup as _funding_setup
from tests.api.test_invoice_finalize import _approved, _finalize, _org, fixed_today, staff  # noqa: F401 – Fixtures
from tests.api.test_ledger import keeper, today  # noqa: F401 – Fixtures
from tests.conftest import clamav_available, login, make_role, make_user

DEL = "/api/internal/v1/privacy/deletions"


@pytest.fixture
def clock(monkeypatch):  # noqa: ANN001, ANN201
    def setter(d: date) -> None:
        monkeypatch.setattr("app.services.privacy.berlin_today", lambda: d)
        monkeypatch.setattr("app.api.internal.privacy.berlin_today", lambda: d)

    return setter


@pytest.fixture
def privacy_users(db, client_factory):  # noqa: ANN001, ANN201
    make_role(db, "loeschung", ["privacy.deletions"], name="Löschungen")
    make_user(db, "ds.eins", roles=["loeschung"], first_name="Dora")
    make_user(db, "ds.zwei", roles=["loeschung"], first_name="Dieter")
    return login(client_factory(), "ds.eins"), login(client_factory(), "ds.zwei")


def _records(s, year: int):  # noqa: ANN001, ANN202
    ov = s.client.get(DEL).json()
    found = [c for c in ov["candidates"] if c["kind"] == "records" and c["records_year"] == year]
    return found[0] if found else None


def _counts(cand) -> dict[str, int]:  # noqa: ANN001
    return {c["key"]: c["count"] for c in cand["record_counts"]}


def _execute(one, two, year: int):  # noqa: ANN001, ANN202
    r = one.client.post(DEL, json={"kind": "records", "records_year": year, "note": "Frist abgelaufen"})
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["records_year"] == year and req["contact_name"] == f"Buchhaltungsunterlagen {year}"
    assert one.client.post(DEL, json={"kind": "records", "records_year": year}).status_code == 400
    r = one.client.post(f"{DEL}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 400 and "zweite Person" in r.json()["message"]
    r = two.client.post(f"{DEL}/{req['id']}/approve", json={"version": req["version"]})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "executed"
    return done


def test_due_dates() -> None:
    assert rec.due_on(2027, "invoices") == date(2036, 1, 1)
    assert rec.due_on(2027, "documents") == date(2036, 1, 1)
    assert rec.due_on(2027, "donations") == date(2038, 1, 1)
    assert rec.due_on(2027, "receipts") == date(2038, 1, 1)


def test_invoices_donations_and_receipts(db, staff, treasurer, day, clock, privacy_users):  # noqa: ANN001, F811
    """Rechnungen und Umsätze nach 8 Jahren, Zuwendungen und Bestätigungen nach 10 Jahren (LB-2, LB-3)."""
    one, two = privacy_users
    _org(db, name="Beispielverein e. V.", **EXEMPTION)
    kasse = _cash(treasurer)
    spender = _person(staff, "Spendenreich", email="erika.spendenreich@example.org")
    inv, pay = _paid_invoice(staff, treasurer, kasse, spender, "contribution", "Normaltarif Archiv")
    r = _finalize(staff, _approved(staff, "Offenbleib"))
    assert r.status_code == 200, r.text
    open_inv = r.json()
    bar = _entry(treasurer, kasse, "60.00", "Spende bar Sommerfest", "2027-03-01").json()
    body = {"transaction_id": bar["id"], "contact_id": spender["id"], "amount": "50.00", "purpose": "Jugendfreizeit"}
    r = treasurer.client.post(f"{DON}/donations", json=body)
    assert r.status_code == 201, r.text
    donation = r.json()
    zs = treasurer.client.get(f"{DON}/zuwendungen", params={"year": 2027}).json()
    manual = next(z for z in zs if z["source"] == "donation")
    draft = treasurer.client.post(f"{DON}/receipts/single", json={"source": "donation", "id": manual["id"]}).json()
    receipt = _release(treasurer, draft).json()
    assert receipt["status"] == "released"

    # Vor Ablauf der Frist: nichts fällig
    clock(date(2035, 12, 31))
    assert _records(one, 2027) is None

    # 8 Jahre abgelaufen: Rechnungen und Umsätze, noch keine Zuwendungen; offener Betrag sperrt
    clock(date(2036, 1, 2))
    cand = _records(one, 2027)
    assert cand is not None and cand["due_on"] == "2036-01-01"
    assert cand["contact_name"] == "Buchhaltungsunterlagen 2027" and cand["reference"] == "2027"
    counts = _counts(cand)
    assert counts["invoices"] == 2 and counts["transactions"] == 2
    assert "donations" not in counts and "receipts" not in counts
    assert any("offenem Betrag" in b for b in cand["blockers"])
    r = one.client.post(DEL, json={"kind": "records", "records_year": 2027})
    assert r.status_code == 400 and "gesperrt" in r.json()["message"]

    settle = {"invoice_id": open_inv["id"], "kind": "write_off", "amount": "40.00", "settled_on": "2027-03-15",
              "reason": "Uneinbringlich, Vorstandsbeschluss (fiktiv)"}  # fmt: skip
    assert treasurer.client.post(f"{FIN}/settlements", json=settle).status_code == 201
    cand = _records(one, 2027)
    assert cand["blockers"] == []

    done = _execute(one, two, 2027)
    assert done["result"]["invoices"] == 2 and done["result"]["transactions"] == 2
    assert {c["key"]: c["count"] for c in done["record_counts"]}["invoices"] == 2

    db.expire_all()
    purged = db.get(Invoice, inv["id"])
    assert purged.purged_at is not None and purged.contact_id is None and purged.recipient_contact_id is None
    assert purged.recipient_snapshot == {} and purged.payment_reference is None
    assert purged.number == inv["number"] and str(purged.total) == inv["total"]  # Beträge und Nummer bleiben
    assert db.scalars(select(RenderedDocument).where(RenderedDocument.invoice_id == inv["id"])).all() == []
    tx = db.get(AccountTransaction, pay["id"])
    assert tx.purged_at is not None and tx.purpose is None and tx.counterparty_name is None
    assert str(tx.amount) == "40.00" and tx.booking_date == date(2027, 2, 10)
    assert staff.client.get(f"/api/internal/v1/billing/invoices/{inv['id']}").status_code == 404
    assert db.get(Donation, donation["id"]).contact_id is not None  # Zuwendungen erst nach 10 Jahren
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "privacy.deletion.executed")).all()[-1]
    assert entry.object_type == "accounting_records" and entry.details["year"] == "2027"
    assert _records(one, 2027) is None

    # Die Schutz-Trigger gelten außerhalb der Bereinigung weiter
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE donation_receipts SET total = total + 1 WHERE id = :id"), {"id": receipt["id"]})
    db.rollback()

    # 10 Jahre abgelaufen: Zuwendung und Bestätigung
    clock(date(2038, 1, 2))
    cand = _records(one, 2027)
    assert _counts(cand) == {"donations": 1, "receipts": 1}
    assert "Zuwendungen 10 Jahre" in cand["basis"]
    done = _execute(one, two, 2027)
    assert done["result"]["donations"] == 1 and done["result"]["receipts"] == 1
    db.expire_all()
    d = db.get(Donation, donation["id"])
    assert d.contact_id is None and d.purpose is None and d.purged_at is not None
    rc = db.get(DonationReceipt, receipt["id"])
    assert rc.contact_id is None and rc.pdf is None and rc.number == receipt["number"]
    assert treasurer.client.get(f"{DON}/receipts/{receipt['id']}").status_code == 404
    assert _records(one, 2027) is None


def test_documents_and_funding_projects(db, keeper, clock, privacy_users):  # noqa: ANN001, F811
    """Belege nach 8 Jahren; Unterlagen eines Förderprojekts bleiben bis „Aufbewahren bis“ (LB-1)."""
    if not clamav_available():
        pytest.skip("ClamAV nicht erreichbar")
    one, two = privacy_users
    fp, _bank, jan, tx = _funding_setup(db, keeper)
    other = _upload(keeper, _pdf(9), "sonstiges-fiktiv.pdf", doc_type="other", description="Notiz Erika Probe")
    clock(date(2036, 1, 2))
    cand = _records(one, 2027)
    assert _counts(cand)["documents"] == 6 and _counts(cand)["transactions"] == 4
    assert any("nicht festgeschrieben" in b for b in cand["blockers"])

    # Förderprojekt mit „Aufbewahren bis“ 2040: seine Umsätze und Belege bleiben ausgelassen, auch der Kontoauszug,
    # der die Umsätze des Projekts belegt
    db.execute(update(Project).where(Project.id == fp["id"]).values(retain_until=date(2040, 12, 31)))
    db.commit()
    cand = _records(one, 2027)
    assert _counts(cand) == {"documents": 1} and cand["blockers"] == []
    doc = db.get(Document, other["id"])
    path = Path(get_settings().documents_dir) / doc.storage_key
    assert path.exists()

    done = _execute(one, two, 2027)
    assert done["result"] == {"documents": 1}
    db.expire_all()
    doc = db.get(Document, other["id"])
    assert doc.purged_at is not None and doc.file_name == rec.PURGED_FILE and not path.exists()
    assert doc.description is None and doc.sha256  # Prüfsumme und Art bleiben
    assert db.get(Document, jan["id"]).purged_at is None
    r = keeper.client.get(f"/api/internal/v1/accounting/documents/{other['id']}/file")
    assert r.status_code == 400 and r.json()["code"] == "file_purged"
    kept = db.get(AccountTransaction, tx["exp1"])
    assert kept.purged_at is None and kept.purpose == "Material fiktiv"

    # Nach Ablauf von „Aufbewahren bis“ werden sie fällig (hier noch gesperrt: Buchungen nicht festgeschrieben)
    clock(date(2041, 1, 2))
    cand = _records(one, 2027)
    assert _counts(cand) == {"documents": 5, "transactions": 4}
    assert any("nicht festgeschrieben" in b for b in cand["blockers"])
    assert db.scalars(select(DeletionRequest).where(DeletionRequest.kind == "records")).all()
