"""Belege (Phase 0.5.2, V-D-01, V-D-02, P-9 bis P-11, P-15, M-1 bis M-9).

Ausschließlich erzeugte, erfundene Dateien und Gegenparteien (V-X-04). Braucht ClamAV (Virenprüfung beim Upload).
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core import crypto
from app.domain import einvoice as ei
from app.models import AccountTransaction, AuditEntry, Document, DocumentLink, PeriodLock
from app.services import receipts
from app.services.audit import Actor
from tests.api.test_invoice_finalize import fixed_today  # noqa: F401 – Fixture
from tests.api.test_ledger import (  # noqa: F401 – Fixtures
    ACC,
    FIN,
    _account,
    _book,
    _entry,
    _finalize_tx,
    keeper,
    today,
)
from tests.conftest import EICAR, clamav_available, login, make_role, make_user
from tests.unit.test_einvoice_domain import SPONSORING
from tests.unit.test_receipt_files import DOCM, DOCX, blank_pdf, office, tiny_png

DOCS = f"{ACC}/documents"


@pytest.fixture(autouse=True)
def _scanner():  # noqa: ANN202
    if not clamav_available():
        pytest.skip("ClamAV nicht erreichbar")


def _upload(s, data: bytes, name: str = "beleg.png", **form):  # noqa: ANN001, ANN003, ANN202
    return s.client.post(DOCS, files={"file": (name, data)}, data={k: str(v) for k, v in form.items()})


def _png(n: int) -> bytes:
    """Unterschiedliche, gültige PNG-Dateien (andere Prüfsumme je n)."""
    return tiny_png() + f"fiktiv-{n}".encode()


def _bank_tx(db, acc_id: str, day: date, amount: str = "-10.00", purpose: str = "Gebühr fiktiv"):  # noqa: ANN001, ANN202
    tx = AccountTransaction(account_id=acc_id, booking_date=day, amount=Decimal(amount), purpose=purpose)
    db.add(tx)
    db.commit()
    return tx


# --------------------------------------------------------------------------------------------- Rechte


def test_rights(db, client_factory, keeper):  # noqa: ANN001, F811
    """Lesen mit Rechten der Buchhaltung, Ändern nur mit documents.write (Rolle „Buchhaltung“)."""
    make_role(db, "nur_lesen", ["accounting.read"])
    make_user(db, "pruef.zwei", roles=["nur_lesen"])
    reader = login(client_factory(), "pruef.zwei")
    assert reader.client.get(DOCS).status_code == 200
    assert _upload(reader, _png(1)).status_code == 403
    make_user(db, "fremd.eins", roles=["finance"])
    other = login(client_factory(), "fremd.eins")
    assert other.client.get(DOCS).status_code == 403
    r = _upload(keeper, _png(1))
    assert r.status_code == 201, r.text
    assert other.client.get(f"{DOCS}/{r.json()['id']}/file").status_code == 403


# --------------------------------------------------------------------------------------- Upload, Ablage


def test_upload_encrypted_download_and_duplicates(db, keeper, documents_dir):  # noqa: ANN001, F811
    data = _png(2)
    r = _upload(keeper, data, "quittung.png", description="Briefmarken fiktiv", doc_date="2027-02-03")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["kind"] == "png" and doc["doc_type"] == "other" and doc["previewable"] is True
    assert doc["retain_until"] == "2035-12-31" and doc["discardable"] is True
    stored = documents_dir / db.get(Document, doc["id"]).storage_key
    raw = stored.read_bytes()
    assert data not in raw and crypto.decrypt_bytes(raw, f"document:{doc['id']}") == data

    dl = keeper.client.get(f"{DOCS}/{doc['id']}/file?inline=true")
    assert dl.status_code == 200 and dl.content == data
    assert dl.headers["content-type"] == "image/png" and dl.headers["content-disposition"].startswith("inline")
    assert "sandbox" in dl.headers["content-security-policy"]

    dup = _upload(keeper, data, "nochmal.png")
    assert dup.status_code == 400 and dup.json()["code"] == "duplicate"

    # Datei auf dem Datenträger verändert → Abruf lehnt ab (Prüfsumme)
    stored.write_bytes(crypto.encrypt_bytes(b"anders", f"document:{doc['id']}"))
    bad = keeper.client.get(f"{DOCS}/{doc['id']}/file")
    assert bad.status_code == 400 and bad.json()["code"] == "file_corrupt"


def test_upload_rejections(db, keeper, documents_dir):  # noqa: ANN001, F811
    virus = _upload(keeper, EICAR, "rechnung.pdf")
    assert virus.status_code == 400 and virus.json()["code"] == "virus_found"
    assert db.scalar(select(AuditEntry).where(AuditEntry.action == "documents.rejected")) is not None
    macro = _upload(keeper, office("word/document.xml", DOCM), "angebot.docm")
    assert macro.status_code == 400 and "Makros" in macro.json()["message"]
    exe = _upload(keeper, b"MZ\x90\x00" + b"\x00" * 60, "programm.pdf")
    assert exe.status_code == 400 and exe.json()["code"] == "file_rejected"
    statement = _upload(keeper, blank_pdf(), "auszug.pdf", doc_type="bank_statement")
    assert statement.status_code == 400 and "account_id" in statement.json()["field_errors"]
    assert db.scalar(select(Document)) is None
    assert not any(p.is_file() for p in documents_dir.rglob("*")) if documents_dir.exists() else True
    word = _upload(keeper, office("word/document.xml", DOCX), "angebot.docx")
    assert word.status_code == 201 and word.json()["previewable"] is False
    dl = keeper.client.get(f"{DOCS}/{word.json()['id']}/file?inline=true")
    assert dl.headers["content-disposition"].startswith("attachment")
    assert dl.headers["content-type"] == "application/octet-stream"


def test_einvoice_prefill(keeper):  # noqa: ANN001, F811
    r = _upload(keeper, ei.build_cii(SPONSORING), "rechnung.xml", description="Bande fiktiv")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["doc_type"] == "invoice" and doc["einvoice_syntax"] == "cii"
    assert doc["number"] == "RE-2027-00002" and doc["doc_date"] == "2027-02-01" and doc["amount"] == "300.00"
    assert doc["issuer"] == SPONSORING.seller.name
    assert set(doc["prefilled"]) == {"number", "issuer", "doc_date", "amount"}
    # Eigene Angaben haben Vorrang vor der E-Rechnung
    other = ei.build_cii(SPONSORING).replace(b"RE-2027-00002", b"RE-2027-00003")
    r2 = _upload(keeper, other, "rechnung2.xml", number="Eigene-1")
    assert r2.json()["number"] == "Eigene-1" and "number" not in r2.json()["prefilled"]


# ------------------------------------------------------------------------------- Verknüpfung, Belegstatus


def test_link_status_exemption_and_inbox(db, keeper):  # noqa: ANN001, F811
    acc = _account(keeper)
    tx = _entry(keeper, acc, "-12.50").json()
    other = _entry(keeper, acc, "-3.00", purpose="Porto fiktiv").json()
    doc = _upload(keeper, _png(3)).json()

    inbox = keeper.client.get(DOCS, params={"status": "inbox"}).json()
    assert [d["id"] for d in inbox["items"]] == [doc["id"]] and inbox["counts"]["inbox"] == 1

    r = keeper.client.post(f"{DOCS}/{doc['id']}/links", json={"transaction_id": tx["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["links"][0]["removable"] is True and r.json()["discardable"] is False
    again = keeper.client.post(f"{DOCS}/{doc['id']}/links", json={"transaction_id": tx["id"]})
    assert again.status_code == 400
    bad_split = keeper.client.post(
        f"{DOCS}/{doc['id']}/links", json={"transaction_id": other["id"], "split_position": 2}
    )
    assert bad_split.status_code == 400

    rows = {i["transaction_id"]: i for i in keeper.client.get(f"{ACC}/bookings").json()["items"]}
    assert rows[tx["id"]]["receipt_status"] == "present" and rows[other["id"]]["receipt_status"] == "missing"
    missing = keeper.client.get(f"{ACC}/bookings", params={"receipt": "missing"}).json()["items"]
    assert [i["transaction_id"] for i in missing] == [other["id"]]

    ex = keeper.client.put(f"{ACC}/bookings/{other['id']}/receipt-exemption", json={"reason": "Kleinbetrag fiktiv"})
    assert ex.status_code == 200 and ex.json()["receipt_status"] == "not_needed"
    back = keeper.client.delete(f"{ACC}/bookings/{other['id']}/receipt-exemption")
    assert back.json()["receipt_status"] == "missing"

    # Storno: beide Buchungen neutral → Beleg nicht nötig
    rev = keeper.client.post(f"{FIN}/transactions/{other['id']}/reverse", json={"reason": "falsch erfasst"})
    assert rev.status_code == 201, rev.text
    assert receipts.receipt_status(db, other["id"]) == "not_needed"

    receipts_of_tx = keeper.client.get(f"{ACC}/bookings/{tx['id']}/receipts").json()
    assert receipts_of_tx["receipt_status"] == "present" and receipts_of_tx["documents"][0]["kind"] == "png"

    link_id = r.json()["links"][0]["id"]
    no_reason = keeper.client.post(f"{DOCS}/{doc['id']}/links/{link_id}/remove", json={"reason": " "})
    assert no_reason.status_code == 400
    removed = keeper.client.post(f"{DOCS}/{doc['id']}/links/{link_id}/remove", json={"reason": "falscher Umsatz"})
    assert removed.status_code == 200 and removed.json()["links"] == []
    # einmal verknüpft: nicht mehr verwerfbar
    d = removed.json()
    assert d["discardable"] is False
    assert (
        keeper.client.post(f"{DOCS}/{doc['id']}/discard", json={"reason": "x", "version": d["version"]}).status_code
        == 400
    )


def test_upload_with_link_and_finalized_booking(db, keeper):  # noqa: ANN001, F811
    acc = _account(keeper)
    tx = _entry(keeper, acc, "-20.00").json()
    r = _upload(keeper, _png(4), transaction_id=tx["id"], doc_type="invoice", number="Q-1")
    assert r.status_code == 201 and len(r.json()["links"]) == 1
    doc = r.json()
    assert _book(keeper, tx, "A10.01").status_code == 200
    _finalize_tx(keeper, tx)

    detail = keeper.client.get(f"{DOCS}/{doc['id']}").json()
    assert detail["frozen"] is True and detail["links"][0]["removable"] is False
    assert detail["links"][0]["receipt_number"]
    upd = keeper.client.put(f"{DOCS}/{doc['id']}", json={"number": "Q-2", "version": detail["version"]})
    assert upd.status_code == 400
    rm = keeper.client.post(f"{DOCS}/{doc['id']}/links/{detail['links'][0]['id']}/remove", json={"reason": "x"})
    assert rm.status_code == 400
    # Weitere Belege lassen sich auch an festgeschriebene Buchungen hängen
    extra = _upload(keeper, _png(5), transaction_id=tx["id"])
    assert extra.status_code == 201
    ex = keeper.client.put(f"{ACC}/bookings/{tx['id']}/receipt-exemption", json={"reason": "x"})
    assert ex.status_code == 200  # Grund ändert nichts an der Buchung; Zeitraum offen


def test_update_and_discard(db, keeper, documents_dir):  # noqa: ANN001, F811
    doc = _upload(keeper, _png(6)).json()
    upd = keeper.client.put(
        f"{DOCS}/{doc['id']}",
        json={
            "doc_type": "invoice",
            "number": "R-9",
            "issuer": "Muster Druckerei",
            "doc_date": "2026-11-30",
            "amount": "45.10",
            "version": doc["version"],
        },  # fmt: skip
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["retain_until"] == "2034-12-31" and upd.json()["type_label"] == "Rechnung"
    stale = keeper.client.put(f"{DOCS}/{doc['id']}", json={"number": "x", "version": doc["version"]})
    assert stale.status_code == 409
    key = db.get(Document, doc["id"]).storage_key
    assert (documents_dir / key).exists()
    v = upd.json()["version"]
    assert keeper.client.post(f"{DOCS}/{doc['id']}/discard", json={"reason": " ", "version": v}).status_code == 400
    gone = keeper.client.post(f"{DOCS}/{doc['id']}/discard", json={"reason": "falsche Datei", "version": v})
    assert gone.status_code == 200 and gone.json()["discarded_at"] and gone.json()["discard_reason"] == "falsche Datei"
    assert not (documents_dir / key).exists()
    assert keeper.client.get(DOCS).json()["items"] == []
    assert len(keeper.client.get(DOCS, params={"include_discarded": True}).json()["items"]) == 1
    assert keeper.client.get(f"{DOCS}/{doc['id']}/file").status_code == 400
    # dieselbe Datei kann danach erneut abgelegt werden
    assert _upload(keeper, _png(6)).status_code == 201


# ---------------------------------------------------------------------------------- Kontoauszug als PDF


def test_bank_statement_links_period(db, keeper):  # noqa: ANN001, F811
    bank = _account(keeper, "bank", "Girokonto", iban="DE02120300000000202051")
    inside = _bank_tx(db, bank["id"], date(2027, 2, 10))
    _bank_tx(db, bank["id"], date(2027, 3, 2))
    r = _upload(
        keeper, blank_pdf(), "auszug-02.pdf", doc_type="bank_statement", account_id=bank["id"],
        statement_number="2/2027", period_from="2027-02-01", period_to="2027-02-28",
    )  # fmt: skip
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["retain_until"] == "2035-12-31" and [lk["source"] for lk in doc["links"]] == ["statement"]
    assert doc["links"][0]["transaction_id"] == str(inside.id)
    # Kontoauszug allein ist kein Beleg
    assert receipts.receipt_status(db, inside.id) == "missing"

    # später importierter Umsatz im Zeitraum wird nachträglich verknüpft
    late = _bank_tx(db, bank["id"], date(2027, 2, 20), "25.00", "Beitrag fiktiv")
    actor = Actor(user_id=None)
    assert receipts.relink_statements(db, bank["id"], {late.booking_date}, actor) == 1
    db.commit()
    assert len(keeper.client.get(f"{DOCS}/{doc['id']}").json()["links"]) == 2

    # Zeitraum geändert → automatische Verknüpfungen neu gebildet
    upd = keeper.client.put(
        f"{DOCS}/{doc['id']}",
        json={
            "doc_type": "bank_statement",
            "account_id": bank["id"],
            "statement_number": "2/2027",
            "period_from": "2027-02-15",
            "period_to": "2027-03-05",
            "version": doc["version"],
        },  # fmt: skip
    )
    assert upd.status_code == 200, upd.text
    assert len(upd.json()["links"]) == 2  # 20.02. und 02.03.

    cash = _account(keeper)
    wrong = _upload(
        keeper, _png(7), doc_type="bank_statement", account_id=cash["id"], period_from="2027-01-01",
        period_to="2027-01-31",
    )  # fmt: skip
    assert wrong.status_code == 400 and "account_id" in wrong.json()["field_errors"]


def test_closed_period_blocks_unlink(db, keeper):  # noqa: ANN001, F811
    acc = _account(keeper)
    tx = _entry(keeper, acc, "-8.00", day="2027-02-05").json()
    doc = _upload(keeper, _png(8), transaction_id=tx["id"]).json()
    db.add(PeriodLock(date_from=date(2027, 2, 1), date_to=date(2027, 2, 28), balances=[]))
    db.commit()
    detail = keeper.client.get(f"{DOCS}/{doc['id']}").json()
    assert detail["frozen"] is True and detail["links"][0]["removable"] is False
    rm = keeper.client.post(f"{DOCS}/{doc['id']}/links/{detail['links'][0]['id']}/remove", json={"reason": "x"})
    assert rm.status_code == 400 and rm.json()["code"] == "period_locked"
    ex = keeper.client.put(f"{ACC}/bookings/{tx['id']}/receipt-exemption", json={"reason": "x"})
    assert ex.status_code == 400
    assert keeper.client.get(f"{ACC}/bookings/{tx['id']}/receipts").json()["editable"] is False


def test_database_protects_files(db, keeper):  # noqa: ANN001, F811
    doc_id = _upload(keeper, _png(9)).json()["id"]
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("UPDATE documents SET sha256 = repeat('0', 64) WHERE id = :i"), {"i": doc_id})
    db.rollback()
    with pytest.raises(DBAPIError, match="unveränderlich"):
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": doc_id})
    db.rollback()
    assert db.scalar(select(DocumentLink)) is None
