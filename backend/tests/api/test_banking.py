"""Bankzugänge und Abruf über den Simulationsadapter (Phase 0.4.4, V-F-02, V-F-04, V-F-08, AT-05 als Simulation).

Es besteht keine Verbindung zu einer Bank: Der Simulationsadapter liefert nur erfundene Konten mit Beispiel-IBANs aus
Bankdokumentationen und erfundene Umsätze. Geprüft wird die Zustandsmaschine (Freigabe, Ablauf, Abbruch, Sperre,
Wiederanlauf), dass PIN und TAN nirgends gespeichert werden und dass jeder Abruf als Kontoauszug-Import mit
Dublettenprüfung endet.
"""

import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.time import utcnow
from app.domain import banking as bk
from app.models import AuditEntry, BankConnection, BankSyncRun
from tests.api.test_finance import FIN, FIN_TODAY, treasurer  # noqa: F401
from tests.conftest import login, make_role, make_user

BANK = f"{FIN}/banking"
GIRO = bk.SIM_ACCOUNTS[0].iban
PIN = "Fiktive-PIN-4711"
LOGIN = "kassenwart.fiktiv"


@pytest.fixture
def sim(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("VEREIN_BANKING_SIMULATION", "true")
    monkeypatch.setattr("app.services.banking.berlin_today", lambda: FIN_TODAY)
    monkeypatch.setattr("app.services.statement_import.berlin_today", lambda: FIN_TODAY)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _giro(s):  # noqa: ANN001, ANN202
    r = s.client.post(
        f"{FIN}/accounts",
        json={"kind": "bank", "name": "Simulation Giro", "iban": GIRO, "opening_date": "2026-01-01"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _connection(s, label: str = "Simulation Verein"):  # noqa: ANN001, ANN202
    r = s.client.post(f"{BANK}/connections", json={"label": label, "adapter": "simulation", "login": LOGIN})
    assert r.status_code == 201, r.text
    return r.json()


def _sync(s, conn, tan: str | None = bk.SIM_TAN):  # noqa: ANN001, ANN202
    r = s.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["state"] == "tan_required" and run["simulation"] is True
    r = s.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": PIN, "tan": tan})
    assert r.status_code == 200, r.text
    return r.json()


def _overview(s):  # noqa: ANN001, ANN202
    r = s.client.get(BANK)
    assert r.status_code == 200, r.text
    return r.json()


def test_without_setting_no_adapter_is_offered(treasurer, monkeypatch):  # noqa: ANN001, F811
    monkeypatch.delenv("VEREIN_BANKING_SIMULATION", raising=False)
    get_settings.cache_clear()
    assert _overview(treasurer) == {"adapters": [], "banks": [], "connections": []}
    r = treasurer.client.post(f"{BANK}/connections", json={"label": "x", "adapter": "simulation", "login": "y"})
    assert r.status_code == 400 and r.json()["code"] == "adapter_unavailable"
    r = treasurer.client.post(f"{BANK}/connections", json={"label": "x", "adapter": "fints", "login": "y"})
    assert r.status_code == 400  # FinTS nur mit Schalter, Produkt-ID und Bank (0.9.1, FT-1, FT-2)


def test_sync_statement_and_duplicates_without_storing_pin_or_tan(treasurer, sim, db):  # noqa: ANN001, F811
    giro = _giro(treasurer)
    ov = _overview(treasurer)
    assert ov["adapters"] == [{"code": "simulation", "label": "Simulation (keine Bank)", "simulation": True}]
    conn = _connection(treasurer)
    assert conn["login_hint"] == "ka…iv" and LOGIN not in json.dumps(conn)
    assert conn["status"] == "created"

    # Umsätze erst nach der Synchronisierung
    r = treasurer.client.post(
        f"{BANK}/connections/{conn['id']}/statement",
        json={"pin": PIN, "finance_account_id": giro["id"], "date_from": "2027-03-01", "date_to": "2027-03-15"},
    )
    assert r.status_code == 400

    # Falsche TAN bricht ab; Wiederanlauf mit neuer Synchronisierung
    failed = _sync(treasurer, conn, tan="999999")
    assert failed["state"] == "failed" and "TAN ist falsch" in failed["error"]
    done = _sync(treasurer, conn)
    assert done["state"] == "completed"
    conn = _overview(treasurer)["connections"][0]
    assert conn["status"] == "synchronized"
    assert [m["code"] for m in conn["tan_methods"]] == ["sim-tan", "sim-app"]
    linked = {a["iban"]: a for a in conn["accounts"]}
    assert linked[GIRO]["finance_account_id"] == giro["id"]  # gleiche IBAN → automatisch verknüpft
    assert linked[bk.SIM_ACCOUNTS[1].iban]["finance_account_id"] is None

    # Letzte 90 Tage ohne TAN → Kontoauszug im Probelauf, Herkunft „simulation“
    body = {"pin": PIN, "finance_account_id": giro["id"], "date_from": "2027-01-01", "date_to": "2027-03-15"}
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/statement", json=body)
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["state"] == "completed" and run["statement_import_id"]
    imp = treasurer.client.get(f"{FIN}/statement-imports/{run['statement_import_id']}").json()
    assert imp["origin"] == "simulation" and imp["status"] == "analyzed"
    assert imp["counts"]["new"] > 0 and imp["errors"] == []
    r = treasurer.client.post(f"{FIN}/statement-imports/{imp['id']}/apply", json={"version": imp["version"]})
    assert r.status_code == 200, r.text

    # Derselbe Zeitraum noch einmal: alles Dubletten (K-11)
    run2 = treasurer.client.post(f"{BANK}/connections/{conn['id']}/statement", json=body).json()
    imp2 = treasurer.client.get(f"{FIN}/statement-imports/{run2['statement_import_id']}").json()
    assert imp2["counts"]["new"] == 0 and imp2["counts"]["duplicate"] == imp["counts"]["new"]

    # Älter als 90 Tage → Freigabe nötig, der Zustand enthält weder PIN noch TAN
    old = dict(body, date_from="2026-11-01", date_to="2026-11-30")
    run3 = treasurer.client.post(f"{BANK}/connections/{conn['id']}/statement", json=old).json()
    assert run3["state"] == "tan_required" and "TAN 123456" in run3["tan_challenge"]
    stored = db.get(BankSyncRun, run3["id"])
    db.refresh(stored)
    state = decrypt_secret(stored.resume_state, f"bank_sync_run_state:{stored.id}")
    assert PIN not in state and LOGIN not in state
    r = treasurer.client.post(f"{BANK}/runs/{run3['id']}/approve", json={"pin": PIN, "tan": bk.SIM_TAN})
    assert r.json()["state"] == "completed" and r.json()["statement_import_id"]
    db.expire_all()
    assert db.get(BankSyncRun, run3["id"]).resume_state is None

    # Nirgends PIN, TAN oder Anmeldename im Klartext
    raw = db.get(BankConnection, conn["id"])
    assert LOGIN.encode() not in raw.login_encrypted
    audits = json.dumps([a.details for a in db.scalars(select(AuditEntry)).all()], default=str)
    assert PIN not in audits and bk.SIM_TAN not in audits and LOGIN not in audits
    assert "banking.run_started" in {a.action for a in db.scalars(select(AuditEntry)).all()}


def test_wrong_pin_locks_after_three_attempts(treasurer, sim):  # noqa: ANN001, F811
    conn = _connection(treasurer)
    for left in ("Noch 2 Versuche", "Noch 1 Versuch", "jetzt gesperrt"):
        r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": bk.SIM_WRONG_PIN})
        assert r.status_code == 201 and r.json()["state"] == "failed" and left in r.json()["error"]
    assert _overview(treasurer)["connections"][0]["status"] == "locked"
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN})
    assert r.status_code == 400 and "gesperrt" in r.json()["message"]
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/unlock", json={"reason": "Bei der Bank entsperrt"})
    assert r.status_code == 200 and r.json()["status"] == "created" and r.json()["failed_pin_count"] == 0
    assert _sync(treasurer, conn)["state"] == "completed"


def test_open_run_timeout_cancel_decoupled_and_connection_loss(treasurer, sim, db):  # noqa: ANN001, F811
    conn = _connection(treasurer)
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN})
    run = r.json()
    # nur ein offener Vorgang je Bankzugang
    r = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN})
    assert r.status_code == 400 and "bereits ein Vorgang" in r.json()["message"]
    # Ablauf der Freigabefrist
    stored = db.get(BankSyncRun, run["id"])
    stored.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert _overview(treasurer)["connections"][0]["runs"][0]["state"] == "expired"
    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": PIN, "tan": bk.SIM_TAN})
    assert r.status_code == 400
    # Abbrechen
    run = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN}).json()
    assert treasurer.client.post(f"{BANK}/runs/{run['id']}/cancel").json()["state"] == "cancelled"
    # Verbindungsabbruch, danach Wiederanlauf
    lost = _sync(treasurer, conn, tan=bk.SIM_TAN_CONNECTION_LOST)
    assert lost["state"] == "failed" and "unterbrochen" in lost["error"]
    assert _sync(treasurer, conn)["state"] == "completed"
    # Entkoppelte Freigabe (App): ohne TAN
    c = _overview(treasurer)["connections"][0]
    r = treasurer.client.patch(f"{BANK}/connections/{c['id']}", json={"version": c["version"], "tan_method": "sim-app"})
    assert r.status_code == 200 and r.json()["tan_method"] == "sim-app"
    run = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN}).json()
    assert run["decoupled"] is True and "Freigabe prüfen" in run["tan_challenge"]
    r = treasurer.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": PIN})
    assert r.json()["state"] == "completed"
    r = treasurer.client.patch(f"{BANK}/connections/{c['id']}", json={"version": 999, "tan_method": "sim-tan"})
    assert r.status_code == 409


def test_connections_are_personal_and_rights(treasurer, sim, db, client_factory):  # noqa: ANN001, F811
    conn = _connection(treasurer)
    run = treasurer.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN}).json()
    make_user(db, "kasse.zwei", roles=["finance"], first_name="Kira")
    other = login(client_factory(), "kasse.zwei")
    assert _overview(other)["connections"] == []
    assert other.client.post(f"{BANK}/connections/{conn['id']}/sync", json={"pin": PIN}).status_code == 404
    assert other.client.post(f"{BANK}/runs/{run['id']}/approve", json={"pin": PIN, "tan": "1"}).status_code == 404
    assert other.client.post(f"{BANK}/runs/{run['id']}/cancel").status_code == 404

    make_role(db, "nur_bankzugang", ["finance.banking.use", "finance.read"])
    make_user(db, "bank.ohne.import", roles=["nur_bankzugang"])
    limited = login(client_factory(), "bank.ohne.import")
    c2 = _connection(limited)
    r = limited.client.post(
        f"{BANK}/connections/{c2['id']}/statement",
        json={"pin": PIN, "finance_account_id": conn["id"], "date_from": "2027-03-01", "date_to": "2027-03-02"},
    )
    assert r.status_code == 403 and "Kontoauszüge importieren" in r.json()["message"]

    make_user(db, "ohne.recht", roles=[])
    nobody = login(client_factory(), "ohne.recht")
    assert nobody.client.get(BANK).status_code == 403
