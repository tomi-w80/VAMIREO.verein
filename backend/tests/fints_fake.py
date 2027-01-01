"""Nachgebildete Bank für Tests des FinTS-Adapters (0.9.1). Es besteht keine Netzverbindung.

Der Ersatz bildet nur die Teile des Clients von python-fints nach, die ``app/domain/fints_adapter.py`` nutzt.
Alle Werte sind erfunden: IBANs aus Bankdokumentationen, Namen und Umsätze ohne Bezug zu echten Personen.
Geprüft wird damit der Ablauf im Adapter (Freigabe, Anhalten und Fortsetzen, Fehler), nicht das FinTS-Protokoll;
die Prüfung mit einer echten Bank ist der Abnahmetest AT-05 beim Verein (V-F-08).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from fints.client import NeedTANResponse
from fints.exceptions import FinTSClientPINError, FinTSConnectionError
from fints.message import MessageDirection
from fints.models import SEPAAccount
from fints.utils import compress_datablob

FAKE_PIN = "Fiktive-PIN-4711"
FAKE_TAN = "135790"
FAKE_IBAN = "DE02120300000000202051"  # Beispiel-IBAN aus Bankdokumentationen
FAKE_IBAN_2 = "DE02100100100006820101"
_MAGIC = b"python-fints_RETRY_DATABLOB"


def camt(iban: str, amount: str = "25.00", ref: str = "FAKE-1") -> bytes:
    """Kleiner camt.052-Auszug mit einem erfundenen gebuchten Umsatz."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.052.001.08"><BkToCstmrAcctRpt>
<GrpHdr><MsgId>FAKE-{ref}</MsgId><CreDtTm>2026-12-20T10:00:00</CreDtTm></GrpHdr>
<Rpt><Id>FAKE-RPT-{ref}</Id><CreDtTm>2026-12-20T10:00:00</CreDtTm>
<Acct><Id><IBAN>{iban}</IBAN></Id><Ccy>EUR</Ccy></Acct>
<Ntry><Amt Ccy="EUR">{amount}</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts>
<BookgDt><Dt>2026-12-10</Dt></BookgDt><ValDt><Dt>2026-12-10</Dt></ValDt><AcctSvcrRef>{ref}</AcctSvcrRef>
<NtryDtls><TxDtls><Refs><EndToEndId>{ref}</EndToEndId></Refs>
<RltdPties><Dbtr><Pty><Nm>Erika Beispiel</Nm></Pty></Dbtr></RltdPties>
<RmtInf><Ustrd>Beitrag Dezember (fiktiv)</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
</Rpt></BkToCstmrAcctRpt></Document>""".encode()


MT940 = (
    b":20:FAKE\r\n:25:12030000/0000202051\r\n:28C:1/1\r\n:60F:C261209EUR100,00\r\n"
    b":61:2612101210CR25,00NTRFNONREF\r\n:86:166?00GUTSCHRIFT?20Beitrag Dezember fiktiv?32Erika Beispiel\r\n"
    b":62F:C261210EUR125,00\r\n-"
)


class FakeTAN(NeedTANResponse):
    """Freigabe der nachgebildeten Bank; Wiederherstellung über ``NeedRetryResponse.from_data`` wie im Original."""

    def __init__(self, step: str, decoupled: bool = False, image: bool = False) -> None:  # noqa: D107
        self.command_seg = None
        self.tan_request = None
        self.tan_request_structured = False
        self.decoupled = decoupled
        self.vop_result = None
        self.resume_method = step
        self.challenge = "Bitte TAN für den Abruf eingeben (Simulation)." if not decoupled else ""
        self.challenge_html = self.challenge
        self.challenge_hhduc = None
        self.challenge_matrix = ("image/png", b"\x89PNG-fiktiv") if image else None

    def get_data(self) -> bytes:
        return compress_datablob(_MAGIC, 1, {"_class_name": "FakeTAN", "step": self.resume_method})

    @classmethod
    def _from_data_v1(cls, data: dict[str, Any]) -> FakeTAN:
        # wie die Bibliothek: das Kennzeichen der entkoppelten Freigabe wird nicht wiederhergestellt
        return cls(data["step"])


class _Seg:
    _fields = {"account": SimpleNamespace(type=SimpleNamespace(from_sepa_account=lambda a: a))}

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@dataclass
class FakeBank:
    """Verhalten der nachgebildeten Bank. Gemeinsamer Zustand über mehrere Client-Objekte hinweg."""

    pin: str = FAKE_PIN
    tan_on: str | None = "accounts"  # "init", "accounts", "fetch" oder None
    decoupled: bool = False
    pending_checks: int = 0
    image: bool = False
    camt: bool = True
    camt_parts: int = 1
    media: list[str] = field(default_factory=list)
    balance: Decimal | None = Decimal("125.00")
    fail: str | None = None  # "connection" oder "other"
    # Protokoll
    created: list[dict[str, Any]] = field(default_factory=list)
    sent_tans: list[str] = field(default_factory=list)
    dialogs_ended: int = 0
    next_dialog: int = 0

    def factory(self, **kwargs: Any) -> FakeClient:
        self.created.append({k: v for k, v in kwargs.items() if k != "pin"})
        return FakeClient(self, **kwargs)


class FakeDialog:
    def __init__(self, bank: FakeBank) -> None:
        self.bank = bank
        self.dialog_id = "0"
        self.next_message_number = dict.fromkeys(MessageDirection, 1)
        self.paused = False
        self.open = False
        self.need_init = True
        self.lazy_init = False
        self._count = 0

    def __enter__(self) -> FakeDialog:
        self._count += 1
        return self

    def __exit__(self, *exc: Any) -> None:
        self._count -= 1
        if self._count == 0 and not self.paused and self.open:
            self.bank.dialogs_ended += 1
            self.open = False

    def step(self) -> None:
        for d in MessageDirection:
            self.next_message_number[d] += 1


class FakeClient:
    def __init__(self, bank: FakeBank, **kwargs: Any) -> None:
        self.bank = bank
        self.pin = kwargs["pin"]
        self.server = kwargs["server"]
        self.selected_tan_medium = "alt-aus-zustand" if kwargs.get("from_data") else kwargs.get("tan_medium")
        self.state_in = kwargs.get("from_data")
        self.selected = None
        self.init_tan_response = None
        self._standing_dialog: FakeDialog | None = None
        self._callbacks: list[Any] = []
        self._pending_tan = None
        hicazs = SimpleNamespace(
            parameter=SimpleNamespace(supported_camt_formats=["urn:iso:std:iso:20022:tech:xsd:camt.052.001.08"])
        )
        self.bpd = SimpleNamespace(find_segment_first=lambda name: hicazs if bank.camt and name == "HICAZS" else None)
        self.upd = SimpleNamespace(
            find_segments=lambda name: [SimpleNamespace(iban=FAKE_IBAN, account_product_name="Girokonto Verein")]
        )

    # --- Rückmeldungen und Fehler
    def add_response_callback(self, cb: Any) -> None:
        self._callbacks.append(cb)

    def _say(self, code: str, text: str) -> None:
        for cb in self._callbacks:
            cb(None, SimpleNamespace(code=code, text=text))

    def _check_pin(self) -> None:
        if str(self.pin) != self.bank.pin:
            self._say("9931", "PIN falsch, Konto 1234567890 nach weiteren Fehlversuchen gesperrt")
            raise FinTSClientPINError("Error during dialog initialization, PIN wrong?")
        if self.bank.fail == "connection":
            raise FinTSConnectionError("Could not connect to FinTS endpoint: fiktiv")
        if self.bank.fail == "other":
            raise Exception(f"Error response: <Nachricht mit PIN {self.pin} und Konto {FAKE_IBAN}>")

    # --- TAN-Verfahren und Medien
    def fetch_tan_mechanisms(self) -> str:
        self._check_pin()
        return "999"

    def get_tan_mechanisms(self) -> dict[str, Any]:
        return {
            "920": SimpleNamespace(name="chipTAN optisch (fiktiv)", decoupled_max_poll_number=None, tan_process="2"),
            "946": SimpleNamespace(name="App-Freigabe (fiktiv)", decoupled_max_poll_number=10, tan_process="2"),
        }

    def set_tan_mechanism(self, code: str) -> None:
        self.selected = code

    def get_current_tan_mechanism(self) -> str | None:
        return self.selected

    def is_tan_media_required(self) -> bool:
        return bool(self.bank.media)

    def get_tan_media(self) -> tuple[Any, list[Any]]:
        return (None, [SimpleNamespace(tan_medium_name=m) for m in self.bank.media])

    # --- Dialog
    def _new_dialog(self) -> FakeDialog:
        return FakeDialog(self.bank)

    def __enter__(self) -> None:
        self._check_pin()
        dialog = FakeDialog(self.bank)
        self.bank.next_dialog += 1
        dialog.dialog_id = f"DIALOG-{self.bank.next_dialog}"
        dialog.open = True
        dialog.need_init = False
        self._standing_dialog = dialog
        dialog.__enter__()
        dialog.step()
        if self.bank.tan_on == "init":
            self.init_tan_response = FakeTAN("_continue_dialog_initialization", self.bank.decoupled, self.bank.image)

    def __exit__(self, *exc: Any) -> None:
        if self._standing_dialog is not None:
            self._standing_dialog.__exit__(*exc)
        self._standing_dialog = None

    def deconstruct(self, including_private: bool = False) -> bytes:
        return json.dumps({"system_id": "FAKE-SYSTEM", "medium": self.selected_tan_medium}).encode()

    # --- Geschäftsvorfälle
    def _tan_needed(self, step: str) -> FakeTAN | None:
        if self.bank.tan_on == step:
            self._standing_dialog.step()  # type: ignore[union-attr]
            return FakeTAN(step, self.bank.decoupled, self.bank.image)
        return None

    def get_sepa_accounts(self) -> Any:
        tan = self._tan_needed("accounts")
        return tan or self._accounts()

    @staticmethod
    def _accounts() -> list[SEPAAccount]:
        return [
            SEPAAccount(FAKE_IBAN, "BYLADEM1001", "202051", None, "12030000"),
            SEPAAccount(FAKE_IBAN_2, "PBNKDEFFXXX", "6820101", None, "10010010"),
        ]

    def _find_highest_supported_command(self, *classes: Any) -> type[_Seg]:
        return _Seg

    def _fetch_with_touchdowns(self, dialog: Any, factory: Any, processor: Any, answer: str) -> Any:
        assert dialog is self._standing_dialog
        factory(None)
        tan = self._tan_needed("fetch")
        return tan or processor(self._responses())

    def _responses(self) -> list[Any]:
        if self.bank.camt:
            docs = [camt(FAKE_IBAN, ref=f"FAKE-{i}") for i in range(1, self.bank.camt_parts + 1)]
            return [
                SimpleNamespace(statement_booked=SimpleNamespace(camt_statements=docs), statement_pending=b"VORMERK")
            ]
        return [SimpleNamespace(statement_booked=MT940)]

    def get_balance(self, account: SEPAAccount) -> Any:
        if self.bank.balance is None:
            return None
        return SimpleNamespace(amount=SimpleNamespace(amount=self.bank.balance), date=date(2026, 12, 10))

    def send_tan(self, challenge: FakeTAN, tan: Any) -> Any:
        assert self._standing_dialog is not None and not self._standing_dialog.paused
        self._standing_dialog.step()
        self.bank.sent_tans.append(str(tan))
        if challenge.decoupled:
            if self.bank.pending_checks > 0:
                self.bank.pending_checks -= 1
                return FakeTAN(challenge.resume_method, True)
        elif str(tan) != FAKE_TAN:
            self._say("9941", "TAN ungültig")
            raise Exception("Error response: TAN falsch")
        step = challenge.resume_method
        if step == "_continue_dialog_initialization":
            return SimpleNamespace()
        if step == "accounts":
            return self._accounts()
        self._say("0020", "Auftrag ausgeführt")
        return self._touchdown_response_processor(self._responses())  # type: ignore[attr-defined]
