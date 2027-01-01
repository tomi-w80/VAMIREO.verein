"""FinTS-Adapter (0.9.1, ADR 0001, V-F-02, V-F-04, FT-1 bis FT-8) mit nachgebildeter Bank, ohne Netzverbindung.

Geprüft werden der Ablauf im Adapter (Freigabe, Anhalten und Fortsetzen ohne PIN, entkoppelte Freigabe, Fehler),
die Adressprüfung und, mit dem echten Client der Bibliothek, dass deren gespeicherter Zustand keine PIN enthält.
Nicht geprüft ist das Zusammenspiel mit einer echten Bank (Abnahmetest AT-05 beim Verein).
"""

import io
import json
import zipfile
import zlib
from datetime import date
from decimal import Decimal

import pytest
from fints.client import FinTS3PinTanClient

from app.domain import banking as bk
from app.domain.bank_statements import parse
from app.domain.fints_adapter import FintsAdapter, _BankSession, check_url, clean_message
from tests.fints_fake import FAKE_IBAN, FAKE_PIN, FAKE_TAN, FakeBank

HOSTS = frozenset({"fints.beispielbank.example"})
URL = "https://fints.beispielbank.example/fints30"
D1, D2, TODAY = date(2026, 12, 1), date(2026, 12, 15), date(2026, 12, 20)


def _adapter(bank: FakeBank, **kw) -> FintsAdapter:  # noqa: ANN003
    args = {
        "label": "Beispielbank",
        "bank_code": "12030000",
        "url": URL,
        "product_id": "FIKTIV123",
        "product_version": "0.9.1",
        "allowed_hosts": HOSTS,
        "client_factory": bank.factory,
    }
    args.update(kw)
    return FintsAdapter(**args)


def _no_pin(value: object) -> None:
    text = json.dumps(value, default=str) if not isinstance(value, bytes) else value.decode("latin-1")
    assert FAKE_PIN not in text and FAKE_TAN not in text


def test_url_check_and_session_forces_tls() -> None:
    assert check_url(URL, HOSTS) is None
    assert "https" in check_url("http://fints.beispielbank.example/x", HOSTS)
    assert "Positivliste" in check_url("https://andere-bank.example/x", HOSTS)
    assert "Zugangsdaten" in check_url("https://user:pw@fints.beispielbank.example/x", HOSTS)
    bank = FakeBank()
    with pytest.raises(bk.BankError) as err:
        _adapter(bank, url="https://andere-bank.example/x").sync("login", FAKE_PIN, None)
    assert err.value.kind == "connection" and not bank.created

    captured = {}

    class Probe(_BankSession):
        def send(self, request, **kwargs):  # noqa: ANN001, ANN003, ANN201
            captured.update(kwargs)
            raise RuntimeError("keine Verbindung im Test")

    with pytest.raises(RuntimeError):
        Probe().request("POST", URL, data=b"x", verify=False, allow_redirects=True)
    # requests setzt bei gesetztem REQUESTS_CA_BUNDLE den Pfad zur Zertifikatsliste ein – geprüft wird weiterhin
    assert captured["verify"] not in (False, None, "") and captured["timeout"] == (10, 60)
    assert captured["allow_redirects"] is False


def test_clean_message_masks_long_numbers() -> None:
    assert clean_message("9931", "Konto 1234567890 gesperrt") == ("9931", "Konto … gesperrt")


def test_sync_with_tan_pauses_without_pin_and_resumes() -> None:
    bank = FakeBank(tan_on="accounts", media=["Handy Kassenwart"])
    adapter = _adapter(bank)
    ch = adapter.sync("kassenwart.fiktiv", FAKE_PIN, "920")
    assert isinstance(ch, bk.TanChallenge) and not ch.decoupled and "TAN" in ch.text
    assert set(ch.state["dialog"]) == {"dialog_id", "numbers"}
    _no_pin(ch.state)
    _no_pin(ch.client_state)
    assert bank.dialogs_ended == 0  # Dialog bleibt für die Freigabe offen
    assert "pin" not in bank.created[0] and bank.created[0]["product_id"] == "FIKTIV123"

    resumed = _adapter(bank, client_state=ch.client_state)
    with pytest.raises(bk.BankError) as err:
        resumed.resume(ch.state, "kassenwart.fiktiv", FAKE_PIN, None)
    assert err.value.kind == "tan"
    result = resumed.resume(ch.state, "kassenwart.fiktiv", FAKE_PIN, FAKE_TAN)
    assert isinstance(result, bk.SyncResult)
    assert [a.iban for a in result.accounts][0] == FAKE_IBAN and result.accounts[0].name == "Girokonto Verein"
    assert {m.code for m in result.tan_methods} == {"920", "946"}
    assert [m.decoupled for m in result.tan_methods] == [False, True]
    assert result.tan_media == ["Handy Kassenwart"]
    assert bank.sent_tans == [FAKE_TAN] and bank.dialogs_ended == 1
    _no_pin(result.client_state)


def test_statement_camt_without_pending_and_balance() -> None:
    bank = FakeBank(tan_on=None, camt_parts=1)
    res = _adapter(bank).fetch_statement("l", FAKE_PIN, "920", FAKE_IBAN, D1, D2, TODAY)
    assert isinstance(res, bk.StatementResult)
    assert res.file_name.endswith(".xml") and b"VORMERK" not in res.data
    parsed = parse(res.data, own_iban=FAKE_IBAN)
    assert parsed.entries and parsed.entries[0].amount == Decimal("25.00")
    assert res.balance == Decimal("125.00") and res.balance_date == date(2026, 12, 10)

    bank = FakeBank(tan_on=None, camt_parts=3)
    res = _adapter(bank).fetch_statement("l", FAKE_PIN, "920", FAKE_IBAN, D1, D2, TODAY)
    assert res.file_name.endswith(".zip")
    assert len(zipfile.ZipFile(io.BytesIO(res.data)).namelist()) == 3


def test_statement_mt940_and_tan_on_fetch_resumes_touchdowns() -> None:
    bank = FakeBank(tan_on="fetch", camt=False, image=True)
    ch = _adapter(bank).fetch_statement("l", FAKE_PIN, "920", FAKE_IBAN, D1, D2, TODAY)
    assert isinstance(ch, bk.TanChallenge) and ch.image_type == "image/png" and ch.image
    assert ch.state["format"] == "mt940" and ch.state["account"]["iban"] == FAKE_IBAN
    res = _adapter(bank, client_state=ch.client_state).resume(ch.state, "l", FAKE_PIN, FAKE_TAN)
    assert isinstance(res, bk.StatementResult) and res.file_name.endswith(".sta")
    assert parse(res.data, own_iban=FAKE_IBAN).entries


def test_decoupled_pending_then_approved_and_init_tan() -> None:
    bank = FakeBank(tan_on="init", decoupled=True, pending_checks=2)
    ch = _adapter(bank).sync("l", FAKE_PIN, "946")
    assert isinstance(ch, bk.TanChallenge) and ch.decoupled and "App" in ch.text
    state = ch.state
    for _ in range(2):
        with pytest.raises(bk.ApprovalPending) as pending:
            _adapter(bank).resume(state, "l", FAKE_PIN, None)
        assert pending.value.state and pending.value.state["decoupled"] is True
        _no_pin(pending.value.state)
        # die Nachrichtennummer ist weitergezählt; der neue Stand ist zu verwenden
        assert pending.value.state["dialog"]["numbers"] != state["dialog"]["numbers"]
        state = pending.value.state
    result = _adapter(bank).resume(state, "l", FAKE_PIN, None)
    assert isinstance(result, bk.SyncResult) and bank.sent_tans == ["", "", ""]


def test_errors_are_mapped_without_library_text() -> None:
    with pytest.raises(bk.BankError) as err:
        _adapter(FakeBank()).sync("l", "falsch", None)
    assert err.value.kind == "pin" and err.value.messages[0][0] == "9931"
    assert "1234567890" not in err.value.messages[0][1]

    with pytest.raises(bk.BankError) as err:
        _adapter(FakeBank(fail="connection")).sync("l", FAKE_PIN, None)
    assert err.value.kind == "connection"

    with pytest.raises(bk.BankError) as err:
        _adapter(FakeBank(fail="other")).sync("l", FAKE_PIN, None)
    assert err.value.kind == "other" and FAKE_PIN not in err.value.message and FAKE_IBAN not in err.value.message

    bank = FakeBank(tan_on="accounts")
    ch = _adapter(bank).sync("l", FAKE_PIN, "920")
    with pytest.raises(bk.BankError) as err:
        _adapter(bank).resume(ch.state, "l", FAKE_PIN, "000000")
    assert err.value.kind == "other" and ("9941", "TAN ungültig") in err.value.messages
    assert "000000" not in err.value.message


def test_selected_medium_wins_over_stored_state() -> None:
    bank = FakeBank(tan_on=None)
    seen = {}
    original = bank.factory

    def factory(**kw):  # noqa: ANN003, ANN202
        client = original(**kw)
        seen["client"] = client
        return client

    _adapter(bank, client_factory=factory, tan_medium="Handy 2", client_state=b"{}").sync("l", FAKE_PIN, "920")
    assert seen["client"].selected_tan_medium == "Handy 2"


def test_real_library_state_contains_no_pin() -> None:
    """Mit dem echten Client von python-fints (ohne Verbindung): gespeicherter Zustand und angehaltener Dialog."""
    client = FinTS3PinTanClient(
        "12030000", "kassenwart.fiktiv", FAKE_PIN, URL, product_id="FIKTIV123", product_version="0.9.1"
    )
    blob = client.deconstruct(including_private=True)
    assert FAKE_PIN.encode() not in zlib.decompress(blob.split(b";", 3)[3])
    dialog = client._new_dialog()
    dialog.dialog_id = "DIALOG-FIKTIV"
    client._standing_dialog = dialog
    paused = FintsAdapter._pause(client)
    assert paused == {"dialog_id": "DIALOG-FIKTIV", "numbers": {"FROM_CUSTOMER": 1, "FROM_INSTITUTE": 1}}
    assert dialog.paused is True
    # die Bibliothek selbst würde die Anmeldebausteine (mit PIN) in den Dialogzustand packen – deshalb eigener Weg
    client._standing_dialog = None
    with FintsAdapter._resume_dialog(client, paused) as resumed:
        assert resumed.dialog_id == "DIALOG-FIKTIV" and resumed.open and not resumed.need_init
        resumed.paused = True  # kein Dialogende senden (keine Verbindung im Test)
    assert client._standing_dialog is None
