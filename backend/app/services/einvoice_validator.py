"""Anbindung an das Prüfwerkzeug der KoSIT (Phase 0.3.8, ADR 0003).

Das Prüfwerkzeug läuft als Daemon im internen Netz des Stacks (Dienst ``einvoice-validator``, ohne Internetzugang)
und prüft XRechnung und ZUGFeRD EN 16931 gegen Schema und Schematron. Es antwortet auf ``POST /`` mit einem
Prüfbericht (XML, mit lesbarer HTML-Fassung):

* 200 – Rechnung angenommen,
* 406 – Rechnung abgelehnt (Fehler im Bericht),
* 400/422/5xx – Prüfung nicht möglich.

Eine E-Rechnung wird nur festgeschrieben, wenn das Prüfwerkzeug sie angenommen hat; ist es nicht erreichbar, wird
nichts festgeschrieben (lieber später erneut versuchen als eine ungeprüfte E-Rechnung verschicken).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

import httpx

from app.core.config import get_settings

_NS = {"rep": "http://www.xoev.de/de/validator/varl/1"}


class ValidatorUnavailable(Exception):
    """Das Prüfwerkzeug ist nicht erreichbar oder konnte die Datei nicht verarbeiten."""


@dataclass(frozen=True)
class Message:
    level: str  # error, warning, information
    code: str
    text: str


@dataclass(frozen=True)
class Result:
    accepted: bool
    report: bytes
    engine: str
    messages: list[Message] = field(default_factory=list)

    @property
    def errors(self) -> list[Message]:
        return [m for m in self.messages if m.level == "error"]


def parse_report(report: bytes) -> tuple[str, list[Message]]:
    """Name des Prüfwerkzeugs und Meldungen aus dem Prüfbericht."""
    try:
        root = ET.fromstring(report)  # noqa: S314 – Antwort des eigenen Prüfdienstes im internen Netz
    except ET.ParseError:
        return "", []
    engine = (root.findtext("rep:engine/rep:name", default="", namespaces=_NS) or "").strip()
    messages = [
        Message(
            level=el.get("level", ""),
            code=el.get("code", ""),
            text=" ".join((el.text or "").split()),
        )
        for el in root.iterfind(".//rep:message", _NS)
    ]
    return engine, messages


def validate(xml: bytes) -> Result:
    s = get_settings()
    try:
        response = httpx.post(
            s.einvoice_validator_url,
            content=xml,
            headers={"Content-Type": "application/xml"},
            timeout=s.einvoice_validator_timeout,
        )
    except httpx.HTTPError as exc:
        raise ValidatorUnavailable("Das Prüfwerkzeug für E-Rechnungen ist nicht erreichbar.") from exc
    if response.status_code not in (200, 406):
        raise ValidatorUnavailable(f"Das Prüfwerkzeug für E-Rechnungen meldet einen Fehler ({response.status_code}).")
    engine, messages = parse_report(response.content)
    return Result(accepted=response.status_code == 200, report=response.content, engine=engine, messages=messages)


def ping() -> bool:
    """Erreichbarkeit (Statusseite des Daemons)."""
    url = get_settings().einvoice_validator_url.rstrip("/") + "/server/health"
    try:
        return httpx.get(url, timeout=5).status_code == 200
    except httpx.HTTPError:
        return False
