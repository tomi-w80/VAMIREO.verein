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

import urllib.error
import urllib.request
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from app.core.config import get_settings

# Ohne Proxy: Das Prüfwerkzeug liegt im internen Netz; Proxy-Variablen der Umgebung gelten dafür nicht.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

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


def _request(url: str, data: bytes | None, timeout: float) -> tuple[int, bytes]:
    if not url.startswith(("http://", "https://")):
        raise ValidatorUnavailable("Die Adresse des Prüfwerkzeugs für E-Rechnungen ist ungültig.")
    request = urllib.request.Request(  # noqa: S310 – Schema oben geprüft
        url, data=data, method="POST" if data is not None else "GET", headers={"Content-Type": "application/xml"}
    )
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:  # 406 und Fehlerstatus kommen als Ausnahme
        return exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise ValidatorUnavailable("Das Prüfwerkzeug für E-Rechnungen ist nicht erreichbar.") from exc


def validate(xml: bytes) -> Result:
    s = get_settings()
    status, body = _request(s.einvoice_validator_url, xml, s.einvoice_validator_timeout)
    if status not in (200, 406):
        raise ValidatorUnavailable(f"Das Prüfwerkzeug für E-Rechnungen meldet einen Fehler ({status}).")
    engine, messages = parse_report(body)
    return Result(accepted=status == 200, report=body, engine=engine, messages=messages)


def ping() -> bool:
    """Erreichbarkeit (Statusseite des Daemons)."""
    url = get_settings().einvoice_validator_url.rstrip("/") + "/server/health"
    try:
        return _request(url, None, 5)[0] == 200
    except ValidatorUnavailable:
        return False
