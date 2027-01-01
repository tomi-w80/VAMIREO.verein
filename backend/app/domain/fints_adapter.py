"""FinTS-Adapter, nur lesend (0.9.1, ADR 0001, V-F-02, V-F-04, FT-1 bis FT-8).

Umsetzung mit python-fints 5.0.1 (LGPL-3.0-or-later, Version fest). Der Adapter ruft Konten, TAN-Verfahren und -Medien,
Umsätze (CAMT, sonst MT940; ohne Vormerkposten) und den Saldo ab. Zahlungen und Lastschriften sendet er nicht.

**PIN und TAN** (K-31, K-32): Die Bibliothek verpackt beim Anhalten eines Dialogs auch ihre Anmeldebausteine und die
gesendeten Nachrichten – beide enthalten die PIN. Dieser Adapter nutzt das deshalb nicht, sondern hält nur die
Nachrichtenzähler und die Dialogkennung fest und setzt die Anmeldebausteine beim Fortsetzen mit der neu eingegebenen
PIN wieder ein (``_pause`` und ``_resume_dialog``). Der gespeicherte Zustand des Bank-Clients (Systemkennung, Bank- und
Benutzerparameter) enthält laut Bibliothek weder PIN noch Verbindungsdaten; beides prüft ``test_fints_adapter.py``.

**Verbindung:** nur ``https`` zu einem Server der Positivliste, Zertifikatsprüfung immer an, keine Weiterleitungen,
feste Zeitgrenzen. Das Protokoll der Bibliothek ist stumm geschaltet, weil es Nachrichteninhalte enthalten kann.

Der Adapter nutzt private Teile der Bibliothek (Dialogzustand, Abruf in Teilen); sie sind für Version 5.0.1 geprüft.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import requests
from fints.client import FinTS3Client, FinTS3PinTanClient, NeedRetryResponse, NeedTANResponse
from fints.exceptions import (
    FinTSClientPINError,
    FinTSClientTemporaryAuthError,
    FinTSConnectionError,
    FinTSDialogInitError,
    FinTSSCARequiredError,
    FinTSUnsupportedOperation,
)
from fints.message import MessageDirection
from fints.models import SEPAAccount
from fints.segments.statement import HKCAZ1, HKKAZ5, HKKAZ6, HKKAZ7
from fints.utils import Password

from app.domain import banking as bk

# Die Bibliothek protokolliert Nachrichteninhalte und Bankrückmeldungen mit Parametern (Kontodaten) – nicht übernehmen.
logging.getLogger("fints").setLevel(logging.CRITICAL + 1)

CONNECT_TIMEOUT = 10
READ_TIMEOUT = 60
MAX_HISTORY_DAYS = 730
_MESSAGE_LIMIT = 30
_LONG_DIGITS = re.compile(r"\d{5,}")


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def check_url(url: str, allowed_hosts: frozenset[str]) -> str | None:
    """Fehlertext, wenn die FinTS-Adresse nicht zulässig ist (FT-1), sonst ``None``."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return "Nur Adressen mit https:// sind zulässig."
    if parts.username or parts.password:
        return "Die Adresse darf keine Zugangsdaten enthalten."
    if host_of(url) not in allowed_hosts:
        return "Der Server steht nicht in der Positivliste der Installation (VEREIN_FINTS_ALLOWED_HOSTS)."
    return None


class _BankSession(requests.Session):
    """Zertifikatsprüfung immer an, keine Weiterleitungen, feste Zeitgrenzen."""

    def request(self, method: str, url: str, *args: Any, **kwargs: Any) -> requests.Response:  # type: ignore[override]
        kwargs["verify"] = True
        kwargs["allow_redirects"] = False
        kwargs["timeout"] = (CONNECT_TIMEOUT, READ_TIMEOUT)
        return super().request(method, url, *args, **kwargs)


def clean_message(code: str, text: str) -> bk.BankMessage:
    """Rückmeldung für die Anzeige: Code und gekürzter Text, lange Ziffernfolgen (Konto-, Kundennummern) unkenntlich."""
    return (str(code)[:4], _LONG_DIGITS.sub("…", str(text or ""))[:200])


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.b64decode(data.encode("ascii"))


ClientFactory = Callable[..., FinTS3PinTanClient]


def _default_factory(**kwargs: Any) -> FinTS3PinTanClient:
    client = FinTS3PinTanClient(**kwargs)
    client.connection.session = _BankSession()
    return client


class FintsAdapter:
    """Ein Adapter je Bankzugang: Bank, Produkt-ID, TAN-Medium und gespeicherter Client-Zustand stecken im Objekt."""

    code = "fints"
    simulation = False
    max_history_days = MAX_HISTORY_DAYS

    def __init__(
        self,
        *,
        label: str,
        bank_code: str,
        url: str,
        product_id: str,
        product_version: str,
        allowed_hosts: frozenset[str],
        tan_medium: str | None = None,
        client_state: bytes | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self.label = label
        self.bank_code = bank_code
        self.url = url
        self.product_id = product_id
        self.product_version = product_version[:5]
        self.allowed_hosts = allowed_hosts
        self.tan_medium = tan_medium
        self.client_state = client_state
        self._factory = client_factory or _default_factory

    # --- Client und Fehler ---------------------------------------------------------------------------------------

    def _client(self, login: str, pin: str) -> FinTS3PinTanClient:
        if not pin:
            raise bk.BankError("pin", "Bitte die PIN eingeben.")
        problem = check_url(self.url, self.allowed_hosts)
        if problem:
            raise bk.BankError("connection", f"Die FinTS-Adresse der Bank ist nicht zulässig: {problem}")
        client = self._factory(
            bank_identifier=self.bank_code,
            user_id=login,
            pin=pin,
            server=self.url,
            product_id=self.product_id,
            product_version=self.product_version,
            tan_medium=self.tan_medium or None,
            from_data=self.client_state,
        )
        # Der gespeicherte Zustand bringt ein früher gewähltes Medium mit; es gilt die Wahl am Bankzugang (FT-5).
        client.selected_tan_medium = self.tan_medium or None
        return client

    @staticmethod
    def _choose_method(client: FinTS3PinTanClient, tan_method: str | None) -> None:
        client.fetch_tan_mechanisms()
        mechanisms = client.get_tan_mechanisms()
        if tan_method and tan_method in mechanisms:
            client.set_tan_mechanism(tan_method)
        elif client.get_current_tan_mechanism() in (None, "999"):
            for code, parameter in mechanisms.items():
                if code != "999" and getattr(parameter, "tan_process", "2") == "2":
                    client.set_tan_mechanism(code)
                    break

    @contextmanager
    def _errors(self, messages: list[bk.BankMessage]) -> Iterator[None]:
        """Ausnahmen der Bibliothek in Meldungen übersetzen, ohne deren Text (er kann Nachrichteninhalte tragen)."""
        try:
            yield
        except bk.BankError as err:
            err.messages = err.messages or messages
            raise
        except FinTSClientPINError as exc:
            raise bk.BankError("pin", "Die Bank hat die PIN oder den Anmeldenamen abgelehnt.", messages) from exc
        except FinTSClientTemporaryAuthError as exc:
            raise bk.BankError(
                "other",
                "Der Zugang ist bei der Bank vorübergehend gesperrt. Bitte wenden Sie sich an die Bank.",
                messages,
            ) from exc
        except FinTSConnectionError as exc:
            raise bk.BankError(
                "connection", "Die Bank war nicht erreichbar oder hat nicht geantwortet.", messages
            ) from exc
        except FinTSSCARequiredError as exc:
            raise bk.BankError(
                "tan", "Die Bank verlangt eine Freigabe, die nicht erteilt wurde. Bitte erneut starten.", messages
            ) from exc
        except FinTSUnsupportedOperation as exc:
            raise bk.BankError("other", "Die Bank bietet diesen Abruf über FinTS nicht an.", messages) from exc
        except FinTSDialogInitError as exc:
            raise bk.BankError(
                "other", "Die Bank hat die Anmeldung abgelehnt. Bitte Anmeldename und Bankangaben prüfen.", messages
            ) from exc
        except Exception as exc:  # noqa: BLE001 – Text der Ausnahme kann Nachrichteninhalte enthalten
            raise bk.BankError(
                "other", "Die Bank hat den Auftrag nicht ausgeführt (siehe Rückmeldungen der Bank).", messages
            ) from exc

    @staticmethod
    def _collect(client: FinTS3PinTanClient) -> list[bk.BankMessage]:
        messages: list[bk.BankMessage] = []

        def cb(_segment: Any, response: Any) -> None:
            if len(messages) < _MESSAGE_LIMIT:
                messages.append(clean_message(response.code, response.text))

        client.add_response_callback(cb)
        return messages

    def _state(self, client: FinTS3PinTanClient) -> bytes:
        return client.deconstruct(including_private=True)

    # --- Anhalten und Fortsetzen ohne PIN ----------------------------------------------------------------------

    @staticmethod
    def _pause(client: FinTS3PinTanClient) -> dict[str, Any]:
        dialog = client._standing_dialog  # noqa: SLF001
        if dialog is None:
            raise bk.BankError("other", "Es besteht kein offener Dialog mit der Bank.")
        data = {
            "dialog_id": str(dialog.dialog_id),
            "numbers": {d.name: int(n) for d, n in dialog.next_message_number.items()},
        }
        dialog.paused = True  # Verlassen des Kontexts beendet den Dialog dann nicht
        return data

    @staticmethod
    @contextmanager
    def _resume_dialog(client: FinTS3PinTanClient, data: dict[str, Any]) -> Iterator[Any]:
        if client._standing_dialog is not None:  # noqa: SLF001
            raise bk.BankError("other", "Es besteht bereits ein Dialog mit der Bank.")
        dialog = client._new_dialog()  # noqa: SLF001 – Anmeldebausteine mit der neu eingegebenen PIN
        dialog.dialog_id = data["dialog_id"]
        dialog.next_message_number = {d: int(data["numbers"][d.name]) for d in MessageDirection}
        dialog.open = True
        dialog.need_init = False
        dialog.lazy_init = False
        client._standing_dialog = dialog  # noqa: SLF001
        try:
            with dialog:
                yield dialog
        finally:
            client._standing_dialog = None  # noqa: SLF001

    def _challenge(
        self,
        client: FinTS3PinTanClient,
        response: NeedTANResponse,
        state: dict[str, Any],
        messages: list[bk.BankMessage],
    ) -> bk.TanChallenge:
        paused = self._pause(client)
        text = (response.challenge or "").strip()
        if response.decoupled:
            text = text or "Bitte geben Sie den Auftrag in Ihrer Banking-App frei."
        elif not text:
            text = "Bitte geben Sie die TAN ein."
        image, image_type = None, None
        if response.challenge_matrix:
            image_type, image = str(response.challenge_matrix[0])[:30], bytes(response.challenge_matrix[1])
        return bk.TanChallenge(
            text=text[:500],
            decoupled=bool(response.decoupled),
            state={
                **state,
                "dialog": paused,
                "tan": _b64(response.get_data()),
                "decoupled": bool(response.decoupled),
                "sf": client.get_current_tan_mechanism(),
            },
            image=image,
            image_type=image_type,
            client_state=None,  # wird nach dem Verlassen des Kontexts gesetzt
            messages=list(messages),
        )

    def _finish(self, client: FinTS3PinTanClient, result: Any) -> Any:
        """Client-Zustand nach dem Verlassen des Dialogs an das Ergebnis hängen."""
        state = self._state(client)
        if isinstance(result, bk.TanChallenge):
            return bk.TanChallenge(
                text=result.text,
                decoupled=result.decoupled,
                state=result.state,
                image=result.image,
                image_type=result.image_type,
                client_state=state,
                messages=result.messages,
            )
        if isinstance(result, bk.SyncResult):
            return bk.SyncResult(result.accounts, result.tan_methods, result.tan_media, state, result.messages)
        if isinstance(result, bk.StatementResult):
            return bk.StatementResult(
                result.data, result.file_name, result.balance, result.balance_date, state, result.messages
            )
        return result

    # --- Synchronisieren -------------------------------------------------------------------------------------

    def sync(self, login: str, pin: str, tan_method: str | None) -> bk.SyncResult | bk.TanChallenge:
        client = self._client(login, pin)
        messages = self._collect(client)
        with self._errors(messages):
            self._choose_method(client, tan_method)
            with client:
                init = client.init_tan_response
                if isinstance(init, NeedTANResponse):
                    result: Any = self._challenge(client, init, {"op": "sync", "step": "init"}, messages)
                else:
                    result = self._sync_body(client, messages)
            return self._finish(client, result)

    def _sync_body(self, client: FinTS3PinTanClient, messages: list[bk.BankMessage], accounts: Any = None) -> Any:
        if accounts is None:
            accounts = client.get_sepa_accounts()
        if isinstance(accounts, NeedTANResponse):
            return self._challenge(client, accounts, {"op": "sync", "step": "accounts"}, messages)
        media: list[str] = []
        if client.is_tan_media_required():
            found = client.get_tan_media()
            if found and not isinstance(found, NeedTANResponse):
                media = [str(m.tan_medium_name) for m in found[1] if getattr(m, "tan_medium_name", None)]
        methods = [
            bk.TanMethod(
                code=str(code),
                name=str(getattr(p, "name", None) or code)[:100],
                decoupled=getattr(p, "decoupled_max_poll_number", None) is not None,
            )
            for code, p in client.get_tan_mechanisms().items()
            if code != "999"
        ]
        infos = [bk.BankAccountInfo(a.iban, self._account_name(client, a.iban)) for a in accounts if a.iban]
        return bk.SyncResult(accounts=infos, tan_methods=methods, tan_media=media, messages=list(messages))

    def _account_name(self, client: FinTS3PinTanClient, iban: str) -> str:
        with suppress(Exception):  # der Name ist nur eine Anzeigehilfe
            for seg in client.upd.find_segments("HIUPD"):
                if getattr(seg, "iban", None) == iban and getattr(seg, "account_product_name", None):
                    return str(seg.account_product_name)[:140]
        return f"{self.label} …{iban[-4:]}"

    # --- Umsätze und Saldo ------------------------------------------------------------------------------------

    def fetch_statement(
        self, login: str, pin: str, tan_method: str | None, iban: str, date_from: date, date_to: date, today: date
    ) -> bk.StatementResult | bk.TanChallenge:
        client = self._client(login, pin)
        messages = self._collect(client)
        state = {"op": "statement", "iban": iban, "from": date_from.isoformat(), "to": date_to.isoformat()}
        with self._errors(messages):
            self._choose_method(client, tan_method)
            with client:
                init = client.init_tan_response
                if isinstance(init, NeedTANResponse):
                    result: Any = self._challenge(client, init, {**state, "step": "init"}, messages)
                else:
                    result = self._statement_body(client, state, messages)
            return self._finish(client, result)

    @staticmethod
    def _account(client: FinTS3PinTanClient, iban: str) -> SEPAAccount:
        accounts = client.get_sepa_accounts()
        if isinstance(accounts, NeedTANResponse):
            raise bk.BankError(
                "tan", "Die Bank verlangt eine Freigabe schon für die Kontenliste. Bitte neu synchronisieren."
            )
        for a in accounts:
            if a.iban == iban:
                return a
        raise bk.BankError("other", "Das Konto wird von der Bank für diesen Zugang nicht mehr gemeldet.")

    @staticmethod
    def _format(client: FinTS3PinTanClient) -> str:
        return "camt" if client.bpd.find_segment_first("HICAZS") else "mt940"

    @staticmethod
    def _touchdown_setup(
        client: FinTS3PinTanClient, fmt: str, account: SEPAAccount, date_from: date, date_to: date
    ) -> tuple[Any, Any, str]:
        """Segmentfabrik, Auswertung und Antwortsegment für den Abruf in Teilen (wie in der Bibliothek)."""
        if fmt == "camt":
            hkcaz = client._find_highest_supported_command(HKCAZ1)  # noqa: SLF001
            hicazs = client.bpd.find_segment_first("HICAZS")
            camt = list(hicazs.parameter.supported_camt_formats) if hicazs else []
            preferred = [m for m in camt if "052" in m] or camt
            from fints.formals import SupportedMessageTypes

            def camt_segment(touchdown: Any) -> Any:
                return hkcaz(
                    account=hkcaz._fields["account"].type.from_sepa_account(account),  # noqa: SLF001
                    all_accounts=False,
                    date_start=date_from,
                    date_end=date_to,
                    touchdown_point=touchdown,
                    supported_camt_messages=SupportedMessageTypes(preferred),
                )

            return camt_segment, FinTS3Client._response_handler_get_transactions_xml, "HICAZ"  # noqa: SLF001
        hkkaz = client._find_highest_supported_command(HKKAZ5, HKKAZ6, HKKAZ7)  # noqa: SLF001

        def mt940_segment(touchdown: Any) -> Any:
            return hkkaz(
                account=hkkaz._fields["account"].type.from_sepa_account(account),  # noqa: SLF001
                all_accounts=False,
                date_start=date_from,
                date_end=date_to,
                touchdown_point=touchdown,
            )

        def mt940_raw(responses: list[Any]) -> bytes:
            return b"".join(
                bytes(seg.statement_booked) for seg in responses if seg.statement_booked
            )  # ohne Vormerkposten

        return mt940_segment, mt940_raw, "HIKAZ"

    def _statement_body(self, client: FinTS3PinTanClient, state: dict[str, Any], messages: list[bk.BankMessage]) -> Any:
        account = self._account(client, state["iban"])
        fmt = self._format(client)
        date_from, date_to = date.fromisoformat(state["from"]), date.fromisoformat(state["to"])
        factory, processor, answer = self._touchdown_setup(client, fmt, account, date_from, date_to)
        dialog = client._standing_dialog  # noqa: SLF001
        response = client._fetch_with_touchdowns(dialog, factory, processor, answer)  # noqa: SLF001
        if isinstance(response, NeedTANResponse):
            step = {**state, "step": "fetch", "format": fmt, "account": account._asdict()}
            return self._challenge(client, response, step, messages)
        return self._statement_result(client, account, fmt, response, state, messages)

    def _statement_result(
        self,
        client: FinTS3PinTanClient,
        account: SEPAAccount,
        fmt: str,
        response: Any,
        state: dict[str, Any],
        messages: list[bk.BankMessage],
    ) -> bk.StatementResult:
        stamp = f"{state['iban'][-4:]}_{state['from'].replace('-', '')}-{state['to'].replace('-', '')}"
        if fmt == "camt":
            booked = [bytes(s) for s in response[0] if s]  # nur gebuchte Umsätze, keine Vormerkposten (FT-3)
            if len(booked) == 1:
                data, name = booked[0], f"FinTS_{stamp}.xml"
            else:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for i, doc in enumerate(booked, start=1):
                        z.writestr(f"FinTS_{stamp}_{i:03d}.xml", doc)
                data, name = buf.getvalue(), f"FinTS_{stamp}.zip"
        else:
            data, name = bytes(response), f"FinTS_{stamp}.sta"
        balance, balance_date = self._balance(client, account)
        return bk.StatementResult(
            data=data, file_name=name, balance=balance, balance_date=balance_date, messages=list(messages)
        )

    @staticmethod
    def _balance(client: FinTS3PinTanClient, account: SEPAAccount) -> tuple[Decimal | None, date | None]:
        try:
            bal = client.get_balance(account)
        except FinTSUnsupportedOperation:
            return None, None
        if bal is None or isinstance(bal, NeedRetryResponse):
            return None, None
        amount = Decimal(str(bal.amount.amount)).quantize(Decimal("0.01"))
        return amount, bal.date if isinstance(bal.date, date) else None

    # --- Freigabe -------------------------------------------------------------------------------------------

    def resume(
        self, state: dict[str, Any], login: str, pin: str, tan: str | None
    ) -> bk.SyncResult | bk.StatementResult | bk.TanChallenge:
        client = self._client(login, pin)
        messages = self._collect(client)
        challenge = NeedRetryResponse.from_data(_unb64(state["tan"]))
        if not isinstance(challenge, NeedTANResponse):
            raise bk.BankError("other", "Der gespeicherte Vorgang ist ungültig.")
        # Die Bibliothek stellt das Kennzeichen der entkoppelten Freigabe nicht wieder her.
        challenge.decoupled = bool(state.get("decoupled"))
        if not challenge.decoupled and not tan:
            raise bk.BankError("tan", "Bitte die TAN eingeben.")
        with self._errors(messages):
            if state.get("sf"):
                client.set_tan_mechanism(state["sf"])
            with self._resume_dialog(client, state["dialog"]):
                if state.get("step") == "fetch":
                    self._prepare_touchdowns(client, state, SEPAAccount(**state["account"]))
                response = client.send_tan(challenge, "" if challenge.decoupled else Password(tan or ""))
                result = self._after_tan(client, state, challenge, response, messages)
            return self._finish(client, result)

    def _prepare_touchdowns(self, client: FinTS3PinTanClient, state: dict[str, Any], account: SEPAAccount) -> None:
        """Die Bibliothek hält den Abruf in Teilen nur im Speicher; nach dem Fortsetzen wird er neu aufgesetzt."""
        factory, processor, answer = self._touchdown_setup(
            client, state["format"], account, date.fromisoformat(state["from"]), date.fromisoformat(state["to"])
        )
        client._touchdown_responses = []  # noqa: SLF001
        client._touchdown_counter = 1  # noqa: SLF001
        client._touchdown = None  # noqa: SLF001
        client._touchdown_dialog = client._standing_dialog  # noqa: SLF001
        client._touchdown_segment_factory = factory  # noqa: SLF001
        client._touchdown_response_processor = processor  # noqa: SLF001
        client._touchdown_args = (answer,)  # noqa: SLF001
        client._touchdown_kwargs = {}  # noqa: SLF001

    def _after_tan(
        self,
        client: FinTS3PinTanClient,
        state: dict[str, Any],
        challenge: NeedTANResponse,
        response: Any,
        messages: list[bk.BankMessage],
    ) -> Any:
        base = {k: v for k, v in state.items() if k not in ("dialog", "tan", "decoupled", "sf")}
        if isinstance(response, NeedTANResponse):
            if challenge.decoupled:
                paused = self._pause(client)
                raise bk.ApprovalPending(
                    "Die Freigabe in der App ist noch nicht erteilt.",
                    state={**state, "dialog": paused, "tan": _b64(response.get_data()), "decoupled": True},
                    messages=list(messages),
                )
            return self._challenge(client, response, base, messages)
        step = state.get("step")
        if state.get("op") == "sync":
            return self._sync_body(client, messages, response if step == "accounts" else None)
        if step == "fetch":
            account = SEPAAccount(**state["account"])
            return self._statement_result(client, account, state["format"], response, base, messages)
        return self._statement_body(client, base, messages)
