"""FinTS-Abruf über die Schnittstelle (0.9.1, ADR 0001, V-F-02, V-F-04, FT-1 bis FT-8) mit nachgebildeter Bank.

Keine Verbindung zu einer Bank: Der Client der Bibliothek ist durch ``tests/fints_fake.py`` ersetzt, alle Werte sind
erfunden. Geprüft werden sys → Bankanbindung (Positivliste, Produkt-ID, Rechte), dass FinTS erst mit Schalter,
Produkt-ID und Bank erscheint, der Ablauf eines Abrufs mit Freigabe, TAN-Medium, Rückmeldungen der Bank, Saldo laut
Bank und dass PIN und TAN nirgends gespeichert werden. Die Prüfung mit einer echten Bank ist AT-05 beim Verein.
"""

import json

import pytest
from sqlalchemy import select, text

from app.core.config import get_settings
from app.models import AuditEntry, BankConnection, BankSyncRun, FinanceAccount
from tests.api.test_finance import FIN, FIN_TODAY, treasurer  # noqa: F401
from tests.conftest import login, make_role, make_user
from tests.fints_fake import FAKE_IBAN, FAKE_PIN, FAKE_TAN, FakeBank

BANK = f"{FIN}/banking"
SYS = "/api/internal/v1/admin/fints"
HOST = "fints.beispielbank.example"
URL = f"https://{HOST}/fints30"
LOGIN = "kassenwart.fiktiv"


@pytest.fixture
def fints(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("VEREIN_BANKING_FINTS", "true")
    monkeypatch.setenv("VEREIN_FINTS_ALLOWED_HOSTS", f"{HOST}, andere.beispiel.example")
    monkeypatch.setattr("app.services.banking.berlin_today", lambda: FIN_TODAY)
    monkeypatch.setattr("app.services.statement_import.berlin_today", lambda: FIN_TODAY)
    monkeypatch.setattr("app.services.fints_config.berlin_today", lambda: FIN_TODAY)
    bank = FakeBank()
    monkeypatch.setattr("app.services.banking.fints_client_factory", bank.factory)
    get_settings.cache_clear()
    yield bank
    get_settings.cache_clear()


def _setup(admin, product: str = "FIKTIVPRODUKT123"):  # noqa: ANN001, ANN202
    r = admin.client.get(SYS)
    assert r.status_code == 200, r.text
    r = admin.client.put(
        f"{SYS}/product-id", json={"settings_version": r.json()["settings_version"], "product_id": product}
    )
    assert r.status_code == 200, r.text
    r = admin.client.post(f"{SYS}/banks", json={"name": "Beispielbank", "bank_code": "12030000", "url": URL})
    assert r.status_code == 201, r.text
    return r.json()


def _giro(s):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts", json={"kind": "bank", "name": "Giro fiktiv", "iban": FAKE_IBAN, "opening_date": "2026-01-01"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_sys_bank_maintenance_positive_list_and_rights(admin, fints, db, client_factory, treasurer):  # noqa: ANN001, F811
    r = admin.client.get(SYS)
    out = r.json()
    assert out["switched_on"] is True and out["product_id_set"] is False and out["available"] is False
    assert out["allowed_hosts"] == ["andere.beispiel.example", HOST]

    bad = admin.client.post(
        f"{SYS}/banks", json={"name": "X", "bank_code": "12030000", "url": "https://fremd.example/x"}
    )
    assert bad.status_code == 400 and "Positivliste" in bad.json()["field_errors"]["url"]
    bad = admin.client.post(f"{SYS}/banks", json={"name": "X", "bank_code": "1203000A", "url": URL})
    assert bad.status_code == 400 and "bank_code" in bad.json()["field_errors"]
    bad = admin.client.post(f"{SYS}/banks", json={"name": "X", "bank_code": "12030000", "url": f"http://{HOST}/"})
    assert bad.status_code == 400
    r = admin.client.get(SYS)
    bad = admin.client.put(
        f"{SYS}/product-id", json={"settings_version": r.json()["settings_version"], "product_id": "a b"}
    )
    assert bad.status_code == 400

    # ohne Produkt-ID wird FinTS nicht angeboten, auch wenn eine Bank eingetragen ist
    admin.client.post(f"{SYS}/banks", json={"name": "Beispielbank", "bank_code": "12030000", "url": URL})
    assert treasurer.client.get(BANK).json()["adapters"] == []
    r = admin.client.get(SYS)
    r = admin.client.put(
        f"{SYS}/product-id", json={"settings_version": r.json()["settings_version"], "product_id": "FIKTIVPRODUKT123"}
    )
    out = r.json()
    assert out["product_id_set"] and out["product_id_hint"] == "FIK…23" and "FIKTIVPRODUKT123" not in r.text
    assert out["available"] is True and out["banks"][0]["host_allowed"] is True
    overview = treasurer.client.get(BANK).json()
    assert [a["code"] for a in overview["adapters"]] == ["fints"]
    assert overview["banks"][0]["name"] == "Beispielbank" and overview["banks"][0]["accepted_on"] is None

    # ohne Schalter in der Installationsdatei verschwindet FinTS wieder
    get_settings.cache_clear()
    import os

    os.environ["VEREIN_BANKING_FINTS"] = "false"
    get_settings.cache_clear()
    assert treasurer.client.get(BANK).json()["adapters"] == []
    assert admin.client.get(SYS).json()["available"] is False
    os.environ["VEREIN_BANKING_FINTS"] = "true"
    get_settings.cache_clear()

    # Rechte: sys-Recht nötig, fachliche Rollen kommen nicht an sys; Administration nicht an die Bankzugänge
    assert treasurer.client.get(SYS).status_code == 403
    assert admin.client.get(BANK).status_code == 403
    make_role(db, "sys_read", ["system.settings.read"])
    user = make_user(db, "sys.leser", roles=["sys_read"], mfa=True)
    reader = login(client_factory(), "sys.leser", totp_secret=user.totp_secret_for_tests)
    assert reader.client.get(SYS).status_code == 200
    bank_id = out["banks"][0]["id"]
    assert reader.client.post(f"{SYS}/banks/{bank_id}/delete", json={"version": 1}).status_code == 403

    audit = db.scalars(select(AuditEntry).where(AuditEntry.action.like("banking.fints%"))).all()
    assert {a.action for a in audit} >= {"banking.fints_bank_created", "banking.fints_product_id_changed"}
    assert all("FIKTIVPRODUKT123" not in json.dumps(a.details) for a in audit)


def test_fints_sync_statement_balance_without_storing_pin(admin, fints, treasurer, db):  # noqa: ANN001, F811
    bank = fints
    bank.media = ["Handy Kassenwart"]
    fints_bank = _setup(admin)["banks"][0]
    giro = _giro(treasurer)

    r = treasurer.client.post(f"{BANK}/connections", json={"label": "Giro", "adapter": "fints", "login": LOGIN})
    assert r.status_code == 400 and "fints_bank_id" in r.json()["field_errors"]
    r = treasurer.client.post(
        f"{BANK}/connections",
        json={"label": "Giro", "adapter": "fints", "login": LOGIN, "fints_bank_id": fints_bank["id"]},
    )
    assert r.status_code == 201, r.text
    conn = r.json()
    assert conn["simulation"] is False and conn["available"] is True
    assert conn["bank"]["name"] == "Beispielbank" and conn["bank"]["accepted_on"] is None  # Hinweis bis AT-05

    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": FAKE_PIN})
    run = r.json()
    assert r.status_code == 201 and run["state"] == "tan_required" and run["simulation"] is False
    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": FAKE_PIN, "tan": FAKE_TAN})
    assert r.status_code == 200 and r.json()["state"] == "completed", r.text
    conn = next(c for c in treasurer.client.get(BANK).json()["connections"] if c["id"] == conn["id"])
    assert conn["tan_media"] == ["Handy Kassenwart"] and conn["tan_medium"] == "Handy Kassenwart"
    assert {a["iban"] for a in conn["accounts"]} >= {FAKE_IBAN}
    linked = next(a for a in conn["accounts"] if a["iban"] == FAKE_IBAN)
    assert linked["finance_account_id"] == giro["id"]
    assert bank.created[-1]["tan_medium"] is None  # vor der Synchronisierung noch kein Medium

    # Umsatzabruf mit TAN und photoTAN-Grafik
    bank.tan_on, bank.image = "fetch", True
    r = treasurer.client.post(
        f"{BANK}/connections/{conn['id']}/statement",
        json={"pin": FAKE_PIN, "finance_account_id": giro["id"], "date_from": "2026-12-01", "date_to": "2026-12-31"},
    )
    run = r.json()
    assert r.status_code == 201 and run["state"] == "tan_required" and run["tan_image"] is True, r.text
    img = treasurer.client.get(f"{BANK}/runs/{run['id']}/tan-image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert img.headers["cache-control"] == "no-store"
    assert admin.client.get(f"{BANK}/runs/{run['id']}/tan-image").status_code == 403
    assert bank.created[-1]["tan_medium"] == "Handy Kassenwart"

    stored = db.get(BankConnection, conn["id"])
    db.refresh(stored)
    assert stored.client_state is not None and FAKE_PIN.encode() not in stored.client_state

    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": FAKE_PIN, "tan": FAKE_TAN})
    done = r.json()
    assert r.status_code == 200 and done["state"] == "completed" and done["statement_import_id"], r.text
    assert done["tan_image"] is False
    assert {"code": "0020", "text": "Auftrag ausgeführt"} in done["bank_messages"]
    assert treasurer.client.get(f"{BANK}/runs/{run['id']}/tan-image").status_code == 404

    acc = next(a for a in treasurer.client.get(f"{FIN}/accounts").json() if a["id"] == giro["id"])
    assert acc["bank_balance"] == "125.00" and acc["bank_balance_date"] == "2026-12-10"
    # Der Auszug ist erst im Probelauf; VAMIREO.verein steht noch beim Anfangssaldo 0,00 → Differenz −125,00
    assert acc["bank_balance_difference"] == "-125.00"
    fa = db.get(FinanceAccount, giro["id"])
    db.refresh(fa)
    assert fa.bank_balance_fetched_at is not None

    # PIN und TAN nirgends gespeichert
    for table in ("bank_connections", "bank_sync_runs", "audit_log", "statement_imports"):
        exists = db.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar()
        if exists is None:
            continue
        dump = db.execute(text(f"SELECT string_agg(t::text, ' ') FROM {table} t")).scalar() or ""  # noqa: S608
        assert FAKE_PIN not in dump and FAKE_TAN not in dump, table


def test_fints_wrong_pin_messages_decoupled_and_medium_choice(admin, fints, treasurer, db):  # noqa: ANN001, F811
    bank = fints
    bank.media = ["Handy 1", "Handy 2"]
    fints_bank = _setup(admin)["banks"][0]
    conn = treasurer.client.post(
        f"{BANK}/connections",
        json={"label": "Giro", "adapter": "fints", "login": LOGIN, "fints_bank_id": fints_bank["id"]},
    ).json()
    run = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": "falsch"}).json()
    assert run["state"] == "failed" and "Noch 2 Versuche" in run["error"]
    assert run["bank_messages"][0]["code"] == "9931" and "1234567890" not in run["bank_messages"][0]["text"]

    bank.tan_on, bank.decoupled, bank.pending_checks = "accounts", True, 1
    run = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": FAKE_PIN}).json()
    assert run["state"] == "tan_required" and run["decoupled"] is True
    before = db.get(BankSyncRun, run["id"]).resume_state
    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": FAKE_PIN})
    assert r.json()["state"] == "tan_required" and "noch nicht erteilt" in r.json()["error"]
    row = db.get(BankSyncRun, run["id"])
    db.refresh(row)
    assert row.resume_state != before  # neuer Dialogstand nach der Prüfung
    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": FAKE_PIN})
    assert r.json()["state"] == "completed", r.text

    c = next(c for c in treasurer.client.get(BANK).json()["connections"] if c["id"] == conn["id"])
    assert c["tan_media"] == ["Handy 1", "Handy 2"] and c["tan_medium"] is None  # mehrere: Auswahl durch die Person
    bad = treasurer.client.patch(
        f"{BANK}/connections/{conn['id']}", json={"version": c["version"], "tan_medium": "Handy 9"}
    )
    assert bad.status_code == 400
    ok = treasurer.client.patch(
        f"{BANK}/connections/{conn['id']}", json={"version": c["version"], "tan_medium": "Handy 2"}
    )
    assert ok.status_code == 200 and ok.json()["tan_medium"] == "Handy 2"

    # eine genutzte Bank lässt sich nicht löschen, nur deaktivieren; dann ist der Zugang nicht mehr verfügbar
    b = admin.client.get(SYS).json()["banks"][0]
    r = admin.client.post(f"{SYS}/banks/{b['id']}/delete", json={"version": b["version"]})
    assert r.status_code == 400
    r = admin.client.put(
        f"{SYS}/banks/{b['id']}",
        json={
            "version": b["version"],
            "name": b["name"],
            "bank_code": b["bank_code"],
            "url": b["url"],
            "active": False,
        },
    )
    assert r.status_code == 200, r.text
    c = next(c for c in treasurer.client.get(BANK).json()["connections"] if c["id"] == conn["id"])
    assert c["available"] is False
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": FAKE_PIN})
    assert r.status_code == 400 and r.json()["code"] == "adapter_unavailable"
