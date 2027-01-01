"""Bankadapter (ADR 0001, V-F-02, V-F-04, V-F-08): Schnittstelle und Simulationsadapter.

Die Schnittstelle ist unabhängig von einer Bankbibliothek. Ein Adapter meldet Konten und TAN-Verfahren, liefert
Kontoauszüge roh (CAMT bzw. MT940) und kann eine Freigabe (TAN-Eingabe oder entkoppelte Freigabe in einer App)
verlangen. Der Zustand zwischen Anforderung und Freigabe ist ein Wörterbuch **ohne** PIN und TAN; der Dienst speichert
ihn verschlüsselt und nur bis zum Ablauf der Freigabefrist.

PIN und TAN werden nur als Argument übergeben und nirgends abgelegt (V-F-04). Adapter dürfen sie weder in
Ausnahmen noch in Rückgabewerten wiedergeben.

Der **Simulationsadapter** verbindet sich mit keiner Bank. Er kennt nur zwei erfundene Konten mit Beispiel-IBANs aus
Bankdokumentationen und erzeugt daraus reproduzierbar erfundene Umsätze; jeder Verwendungszweck beginnt mit
„SIMULATION“ (V-F-08, V-X-04). Er ist nur verfügbar, wenn die Einstellung `VEREIN_BANKING_SIMULATION` gesetzt ist.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal, Protocol
from xml.etree import ElementTree as ET

ErrorKind = Literal["pin", "tan", "connection", "pending", "period", "other"]
#: Rückmeldung der Bank als (Code, Text), ohne Nachrichteninhalte (FT-7)
BankMessage = tuple[str, str]


class BankError(Exception):
    """Fehler der Bank bzw. des Adapters; `message` ist für die Oberfläche bestimmt und enthält nie PIN oder TAN."""

    def __init__(self, kind: ErrorKind, message: str, messages: list[BankMessage] | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.messages = list(messages or [])


class ApprovalPending(BankError):
    """Entkoppelte Freigabe ist noch nicht erteilt; der Vorgang bleibt offen.

    Ein Adapter, dessen Zwischenstand sich bei jeder Prüfung ändert (FinTS: Nachrichtenzähler), gibt den neuen Stand in
    `state` bzw. `client_state` zurück."""

    def __init__(
        self,
        message: str = "Die Freigabe ist noch nicht erteilt.",
        state: dict[str, Any] | None = None,
        client_state: bytes | None = None,
        messages: list[BankMessage] | None = None,
    ) -> None:
        super().__init__("pending", message, messages)
        self.state = state
        self.client_state = client_state


@dataclass(frozen=True)
class BankAccountInfo:
    iban: str
    name: str
    currency: str = "EUR"


@dataclass(frozen=True)
class TanMethod:
    code: str
    name: str
    decoupled: bool


@dataclass(frozen=True)
class TanChallenge:
    """Die Bank verlangt eine Freigabe. `state` und `client_state` enthalten weder PIN noch TAN."""

    text: str
    decoupled: bool
    state: dict[str, Any] = field(default_factory=dict)
    #: Grafik der Freigabe (z. B. photoTAN) mit MIME-Typ
    image: bytes | None = None
    image_type: str | None = None
    client_state: bytes | None = None
    messages: list[BankMessage] = field(default_factory=list)


@dataclass(frozen=True)
class SyncResult:
    accounts: list[BankAccountInfo]
    tan_methods: list[TanMethod]
    #: Bezeichnungen der TAN-Medien (FT-5), leer, wenn die Bank keine Auswahl verlangt
    tan_media: list[str] = field(default_factory=list)
    client_state: bytes | None = None
    messages: list[BankMessage] = field(default_factory=list)


@dataclass(frozen=True)
class StatementResult:
    data: bytes
    file_name: str
    #: Saldo laut Bank (FT-4) mit Tag des Saldos
    balance: Decimal | None = None
    balance_date: date | None = None
    client_state: bytes | None = None
    messages: list[BankMessage] = field(default_factory=list)


class BankingAdapter(Protocol):
    code: str
    label: str
    simulation: bool
    max_history_days: int

    def sync(self, login: str, pin: str, tan_method: str | None) -> SyncResult | TanChallenge: ...

    def fetch_statement(
        self, login: str, pin: str, tan_method: str | None, iban: str, date_from: date, date_to: date, today: date
    ) -> StatementResult | TanChallenge: ...

    def resume(
        self, state: dict[str, Any], login: str, pin: str, tan: str | None
    ) -> SyncResult | StatementResult | TanChallenge: ...


# --- Simulation --------------------------------------------------------------------------------------------------

SIM_ACCOUNTS = (
    BankAccountInfo("DE02120300000000202051", "Simulation Girokonto"),
    BankAccountInfo("DE75512108001245126199", "Simulation Sparkonto"),
)
SIM_TAN_METHODS = (
    TanMethod("sim-tan", "Simulation: TAN-Eingabe", decoupled=False),
    TanMethod("sim-app", "Simulation: Freigabe in der App", decoupled=True),
)
SIM_WRONG_PIN = "0000"
SIM_TAN = "123456"
SIM_TAN_CONNECTION_LOST = "000000"
SIM_FREE_DAYS = (
    90  # Umsätze der letzten 90 Tage ohne TAN, wie bei vielen Banken (Ausnahme von der starken Authentifizierung)
)
SIM_BASE_DATE = date(2025, 1, 1)
SIM_BASE_BALANCE = Decimal("1000.00")
NS = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"

# (Betrag, Verwendungszweck, Gegenseite, IBAN der Gegenseite); erfunden, Beispiel-IBANs aus Bankdokumentationen
_SIM_KINDS: tuple[tuple[Decimal, str, str, str], ...] = (
    (Decimal("40.00"), "SIMULATION Mitgliedsbeitrag", "Simulation Beispielperson", "DE42100000000001234567"),
    (Decimal("25.00"), "SIMULATION Spende", "Simulation Spenderin", "DE83500105170005407324"),
    (Decimal("-8.90"), "SIMULATION Kontofuehrung", "Simulationsbank", "DE07200505500009876543"),
    (Decimal("60.00"), "SIMULATION Kursgebuehr", "Simulation Teilnehmer", "DE12500105170648489890"),
)


def simulated_entry(iban: str, day: date) -> tuple[Decimal, str, str, str] | None:
    """Höchstens ein erfundener Umsatz je Konto und Tag, reproduzierbar aus IBAN und Datum."""
    seed = int(hashlib.sha256(f"{iban}|{day.isoformat()}".encode()).hexdigest()[:8], 16)
    if seed % 5:
        return None
    return _SIM_KINDS[(seed // 5) % len(_SIM_KINDS)]


def simulated_balance_before(iban: str, day: date) -> Decimal:
    total = SIM_BASE_BALANCE
    d = SIM_BASE_DATE
    while d < day:
        e = simulated_entry(iban, d)
        if e:
            total += e[0]
        d += timedelta(days=1)
    return total


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, f"{{{NS}}}{tag}", attrs)
    if text is not None:
        el.text = text
    return el


def _balance(stmt: ET.Element, code: str, amount: Decimal, day: date) -> None:
    bal = _sub(stmt, "Bal")
    _sub(_sub(_sub(bal, "Tp"), "CdOrPrtry"), "Cd", code)
    _sub(bal, "Amt", f"{abs(amount):.2f}", Ccy="EUR")
    _sub(bal, "CdtDbtInd", "CRDT" if amount >= 0 else "DBIT")
    _sub(_sub(bal, "Dt"), "Dt", day.isoformat())


def simulated_camt(account: BankAccountInfo, date_from: date, date_to: date) -> bytes:
    """Erfundener Tagesauszug camt.053.001.08 für den Zeitraum, mit Anfangs- und Schlusssaldo."""
    ET.register_namespace("", NS)
    doc = ET.Element(f"{{{NS}}}Document")
    root = _sub(doc, "BkToCstmrStmt")
    hdr = _sub(root, "GrpHdr")
    _sub(hdr, "MsgId", f"SIMULATION-{account.iban[-4:]}-{date_from:%Y%m%d}-{date_to:%Y%m%d}")
    _sub(hdr, "CreDtTm", f"{date_to.isoformat()}T23:59:00+01:00")
    stmt = _sub(root, "Stmt")
    _sub(stmt, "Id", f"SIMULATION-{date_from:%Y%m%d}-{date_to:%Y%m%d}")
    acct = _sub(stmt, "Acct")
    _sub(_sub(acct, "Id"), "IBAN", account.iban)
    _sub(acct, "Ccy", account.currency)
    opening = simulated_balance_before(account.iban, date_from)
    _balance(stmt, "OPBD", opening, date_from)
    closing = opening
    entries: list[tuple[date, tuple[Decimal, str, str, str]]] = []
    d = date_from
    while d <= date_to:
        e = simulated_entry(account.iban, d)
        if e:
            entries.append((d, e))
            closing += e[0]
        d += timedelta(days=1)
    _balance(stmt, "CLBD", closing, date_to)
    for day, (amount, purpose, party, party_iban) in entries:
        ntry = _sub(stmt, "Ntry")
        _sub(ntry, "Amt", f"{abs(amount):.2f}", Ccy="EUR")
        _sub(ntry, "CdtDbtInd", "CRDT" if amount > 0 else "DBIT")
        _sub(_sub(ntry, "Sts"), "Cd", "BOOK")
        _sub(_sub(ntry, "BookgDt"), "Dt", day.isoformat())
        _sub(_sub(ntry, "ValDt"), "Dt", day.isoformat())
        _sub(ntry, "AcctSvcrRef", f"SIM{day:%Y%m%d}{account.iban[-4:]}")
        tx = _sub(_sub(ntry, "NtryDtls"), "TxDtls")
        parties = _sub(tx, "RltdPties")
        role, acct_role = ("Dbtr", "DbtrAcct") if amount > 0 else ("Cdtr", "CdtrAcct")
        _sub(_sub(_sub(parties, role), "Pty"), "Nm", party)
        _sub(_sub(_sub(parties, acct_role), "Id"), "IBAN", party_iban)
        _sub(_sub(tx, "RmtInf"), "Ustrd", f"{purpose} {day:%d.%m.%Y}")
        _sub(ntry, "AddtlNtryInf", "SIMULATION")
    return ET.tostring(doc, encoding="utf-8", xml_declaration=True)


def _tan_method(code: str | None) -> TanMethod:
    for m in SIM_TAN_METHODS:
        if m.code == code:
            return m
    return SIM_TAN_METHODS[0]


def _challenge(method: TanMethod, state: dict[str, Any]) -> TanChallenge:
    if method.decoupled:
        text = (
            "Simulation: Bitte bestätigen Sie den Auftrag in Ihrer Banking-App. In der Simulation gilt die Freigabe "
            "als erteilt, sobald Sie „Freigabe prüfen“ wählen."
        )
    else:
        text = (
            f"Simulation: Bitte geben Sie die TAN {SIM_TAN} ein. "
            f"Mit {SIM_TAN_CONNECTION_LOST} wird ein Verbindungsabbruch simuliert."
        )
    return TanChallenge(text=text, decoupled=method.decoupled, state={**state, "method": method.code})


class SimulationAdapter:
    """Verbindet sich mit keiner Bank; alle Konten, Umsätze und Salden sind erfunden (V-F-08)."""

    code = "simulation"
    label = "Simulation (keine Bank)"
    simulation = True
    max_history_days = 730

    def _check_pin(self, pin: str) -> None:
        if not pin:
            raise BankError("pin", "Bitte die PIN eingeben.")
        if pin == SIM_WRONG_PIN:
            raise BankError("pin", f"Die PIN ist falsch (Simulation: PIN {SIM_WRONG_PIN} gilt als falsch).")

    def sync(self, login: str, pin: str, tan_method: str | None) -> SyncResult | TanChallenge:
        self._check_pin(pin)
        # Erste Synchronisierung verlangt immer eine Freigabe (starke Kundenauthentifizierung)
        return _challenge(_tan_method(tan_method), {"op": "sync"})

    def fetch_statement(
        self, login: str, pin: str, tan_method: str | None, iban: str, date_from: date, date_to: date, today: date
    ) -> StatementResult | TanChallenge:
        self._check_pin(pin)
        account = self._account(iban)
        if date_from < SIM_BASE_DATE:
            raise BankError("period", f"Die Simulation liefert Umsätze ab {SIM_BASE_DATE:%d.%m.%Y}.")
        state = {"op": "statement", "iban": account.iban, "from": date_from.isoformat(), "to": date_to.isoformat()}
        if date_from < today - timedelta(days=SIM_FREE_DAYS - 1):
            return _challenge(_tan_method(tan_method), state)
        return self._statement(state)

    def resume(
        self, state: dict[str, Any], login: str, pin: str, tan: str | None
    ) -> SyncResult | StatementResult | TanChallenge:
        self._check_pin(pin)
        method = _tan_method(state.get("method"))
        if not method.decoupled:
            if tan == SIM_TAN_CONNECTION_LOST:
                raise BankError("connection", "Die Verbindung zur Bank wurde unterbrochen (Simulation).")
            if tan != SIM_TAN:
                raise BankError("tan", "Die TAN ist falsch; der Vorgang wurde abgebrochen (Simulation).")
        if state.get("op") == "sync":
            return SyncResult(accounts=list(SIM_ACCOUNTS), tan_methods=list(SIM_TAN_METHODS))
        if state.get("op") == "statement":
            return self._statement(state)
        raise BankError("other", "Unbekannter Vorgang.")

    def _account(self, iban: str) -> BankAccountInfo:
        for a in SIM_ACCOUNTS:
            if a.iban == iban:
                return a
        raise BankError("other", "Dieses Konto gehört nicht zum Bankzugang (Simulation).")

    def _statement(self, state: dict[str, Any]) -> StatementResult:
        account = self._account(str(state["iban"]))
        date_from, date_to = date.fromisoformat(state["from"]), date.fromisoformat(state["to"])
        return StatementResult(
            data=simulated_camt(account, date_from, date_to),
            file_name=f"Simulation_{account.iban[-4:]}_{date_from:%Y%m%d}-{date_to:%Y%m%d}.xml",
            balance=simulated_balance_before(account.iban, date_to + timedelta(days=1)),
            balance_date=date_to,
        )
