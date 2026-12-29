"""Regeln des Mahnwesens ohne Datenbank (Phase 0.7.1, V-B-07, Entscheidungen C-1 bis C-8 vom 29.12.2026).

Stufen (C-1): 1 = Zahlungserinnerung, 2 = 1. Mahnung, 3 = 2. Mahnung. Eine Rechnung erreicht die nächste Stufe
frühestens nach der Wartezeit dieser Stufe, gerechnet ab ihrem Bezugstag:

- Stufe 1: Fälligkeit; bei Stundung das Stundungsende (C-5), nach einer Rücklastschrift der Tag der Rückbuchung (C-6),
  jeweils der späteste dieser Tage;
- Stufe 2 und 3: Datum des letzten Schreibens; zusätzlich muss dessen Zahlungsfrist abgelaufen sein. Ein späteres
  Stundungsende oder eine spätere Rückbuchung verschieben den Bezugstag ebenso.

Gesperrt ist eine Rechnung, solange sie gestundet ist, per Lastschrift eingezogen werden kann oder in einem offenen
Lastschriftstapel liegt, ein Zuordnungsvorschlag für sie besteht (C-4), sie schon in einem Entwurf steht oder alle
Stufen ausgeschöpft sind. Ein Schreiben fasst alle mahnfähigen Rechnungen eines Zahlers zusammen; seine Stufe ist die
höchste Stufe darin (C-3). Unter dem Mindestbetrag (C-8) entsteht kein Schreiben.

Texte (C-8) verwenden Platzhalter der Form ``{name}``; erlaubt sind nur die Namen aus ``PLACEHOLDERS``.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

CENT = Decimal("0.01")
MAX_LEVEL = 3
LEVEL_LABELS = {1: "Zahlungserinnerung", 2: "1. Mahnung", 3: "2. Mahnung"}
#: Warnung, wenn der letzte Kontoauszug-Import bzw. Bankabruf älter ist (C-4)
STALE_DAYS = 7

PLACEHOLDERS: dict[str, str] = {
    "anrede": "Anrede",
    "name": "Vor- und Nachname bzw. Name der Organisation",
    "mitgliedsnummer": "Mitgliedsnummer des Zahlers",
    "summe": "Offene Summe aller Rechnungen im Schreiben",
    "frist": "Neue Zahlungsfrist",
    "stufe": "Bezeichnung der Stufe, z. B. „1. Mahnung“",
    "vereinsname": "Name des Vereins",
    "gebuehr": "Mahngebühr dieser Stufe (leer ohne Gebühr)",
}
SAMPLE_VALUES: dict[str, str] = {
    "anrede": "Frau",
    "name": "Erika Beispiel",
    "mitgliedsnummer": "10.999",
    "summe": "80,00 €",
    "frist": "15.02.2027",
    "stufe": "1. Mahnung",
    "vereinsname": "Beispielverein e. V.",
    "gebuehr": "",
}

DEFAULT_TEXTS: dict[int, dict[str, str]] = {
    1: {
        "subject": "Zahlungserinnerung",
        "body": "Guten Tag {name},\n\n"
        "sicher ist es Ihrer Aufmerksamkeit entgangen: Für die unten aufgeführten Rechnungen haben wir noch keinen "
        "Zahlungseingang festgestellt. Wir bitten Sie, den offenen Betrag von {summe} bis zum {frist} zu "
        "überweisen.\n\n"
        "Sollten Sie inzwischen gezahlt haben, betrachten Sie dieses Schreiben bitte als gegenstandslos.",
    },
    2: {
        "subject": "1. Mahnung",
        "body": "Guten Tag {name},\n\n"
        "leider konnten wir trotz unserer Zahlungserinnerung noch keinen Zahlungseingang für die unten aufgeführten "
        "Rechnungen feststellen. Bitte überweisen Sie den offenen Betrag von {summe} bis zum {frist}.\n\n"
        "Wenn Sie Fragen zu den Rechnungen haben oder eine Ratenzahlung bzw. Stundung wünschen, sprechen Sie uns "
        "bitte an.",
    },
    3: {
        "subject": "2. Mahnung",
        "body": "Guten Tag {name},\n\n"
        "trotz Erinnerung und Mahnung sind die unten aufgeführten Rechnungen noch offen. Wir bitten Sie dringend, "
        "den Betrag von {summe} bis zum {frist} zu überweisen.\n\n"
        "Bitte melden Sie sich bei uns, falls es Gründe gibt, die einer Zahlung entgegenstehen.",
    },
}
DEFAULT_CLOSING = "Mit freundlichen Grüßen\n{vereinsname}"

_TOKEN = re.compile(r"\{([^{}]*)\}")


def text_problems(text: str) -> list[str]:
    """Fehler eines Textes: unbekannte Platzhalter und Klammern ohne Gegenstück."""
    problems = [f"Unbekannter Platzhalter {{{n}}}" for n in _TOKEN.findall(text) if n not in PLACEHOLDERS]
    rest = _TOKEN.sub("", text)
    if "{" in rest or "}" in rest:
        problems.append("Geschweifte Klammer ohne Gegenstück – Platzhalter haben die Form {name}")
    return problems


def render(text: str, values: dict[str, str]) -> str:
    return _TOKEN.sub(lambda m: values.get(m.group(1), m.group(0)), text)


# ------------------------------------------------------------------------------------------------ Fälligkeit


@dataclass(frozen=True)
class Timing:
    """Wartezeit je Stufe (Tage nach dem Bezugstag) und neue Zahlungsfrist (Tage nach dem Schreiben)."""

    waits: tuple[int, int, int] = (14, 14, 14)
    deadline_days: int = 14

    def wait(self, level: int) -> int:
        return self.waits[level - 1]


@dataclass(frozen=True)
class InvoiceState:
    """Was für die Mahnfähigkeit einer festgeschriebenen Rechnung zählt."""

    id: uuid.UUID
    number: str
    payer_id: uuid.UUID
    invoice_date: date
    total: Decimal
    open_amount: Decimal
    due_date: date | None
    #: höchste Stufe aus freigegebenen Schreiben (0 = noch nie gemahnt)
    level: int = 0
    last_letter_date: date | None = None
    last_deadline: date | None = None
    #: wirksame Stundung bis einschließlich (None = keine)
    deferred_until: date | None = None
    #: Zahlungsart Lastschrift mit noch möglichem Einzug (C-6)
    debit_collectable: bool = False
    #: letzte Rücklastschrift (C-6)
    returned_on: date | None = None
    in_open_batch: bool = False
    has_suggestion: bool = False
    in_draft: bool = False
    #: Zahler ist anonymisiert oder archiviert
    payer_unavailable: bool = False


@dataclass(frozen=True)
class Assessment:
    invoice: InvoiceState
    #: Stufe, die das nächste Schreiben hätte (None = keine weitere Stufe)
    next_level: int | None
    #: maßgeblicher Bezugstag (Fälligkeit, Stundungsende, Rückbuchung oder letztes Schreiben)
    anchor: date | None
    #: frühester Tag für die nächste Stufe
    eligible_on: date | None
    #: Grund, warum die Rechnung heute nicht gemahnt wird (None = mahnfähig)
    blocked: str | None

    @property
    def due_today(self) -> bool:
        return self.blocked is None


def _later(*days: date | None) -> date | None:
    known = [d for d in days if d is not None]
    return max(known) if known else None


def assess(inv: InvoiceState, today: date, timing: Timing) -> Assessment:
    """Ob und ab wann eine Rechnung die nächste Stufe erreicht."""
    next_level = inv.level + 1 if inv.level < MAX_LEVEL else None
    deferral_end = inv.deferred_until + timedelta(days=1) if inv.deferred_until else None
    if inv.level == 0:
        anchor = _later(inv.due_date, deferral_end, inv.returned_on)
    else:
        anchor = _later(inv.last_letter_date, deferral_end, inv.returned_on)
    eligible_on: date | None = None
    if next_level is not None and anchor is not None:
        eligible_on = anchor + timedelta(days=timing.wait(next_level))
        if inv.level > 0 and inv.last_deadline is not None:
            eligible_on = max(eligible_on, inv.last_deadline + timedelta(days=1))
    blocked: str | None = None
    if inv.open_amount <= 0:
        blocked = "bezahlt"
    elif inv.payer_unavailable:
        blocked = "Zahler archiviert oder anonymisiert"
    elif next_level is None:
        blocked = "alle Stufen ausgeschöpft"
    elif inv.in_draft:
        blocked = "steht bereits in einem Entwurf"
    elif inv.deferred_until is not None and inv.deferred_until >= today:
        blocked = f"gestundet bis {inv.deferred_until.strftime('%d.%m.%Y')}"
    elif inv.in_open_batch:
        blocked = "liegt in einem offenen Lastschriftstapel"
    elif inv.debit_collectable and inv.returned_on is None:
        blocked = "wird per Lastschrift eingezogen"
    elif inv.has_suggestion:
        blocked = "Zahlungseingang möglicherweise vorhanden (Zuordnungsvorschlag)"
    elif anchor is None:
        blocked = "ohne Fälligkeit"
    elif eligible_on is not None and today < eligible_on:
        blocked = f"nächste Stufe ab {eligible_on.strftime('%d.%m.%Y')}"
    return Assessment(inv, next_level, anchor, eligible_on, blocked)


# ------------------------------------------------------------------------------------------------ Vorschläge


@dataclass
class Proposal:
    """Vorschlag für ein Schreiben an einen Zahler (C-3)."""

    payer_id: uuid.UUID
    due: list[Assessment] = field(default_factory=list)
    #: weitere offene Rechnungen des Zahlers, die heute nicht gemahnt werden, mit Grund
    held: list[Assessment] = field(default_factory=list)

    @property
    def level(self) -> int:
        return max((a.next_level or 0) for a in self.due) if self.due else 0

    @property
    def total(self) -> Decimal:
        return sum((a.invoice.open_amount for a in self.due), Decimal("0.00")).quantize(CENT)


def proposals(assessments: list[Assessment], min_amount: Decimal) -> tuple[list[Proposal], list[Proposal]]:
    """(Vorschläge, Zahler mit mahnfähigen Rechnungen unter dem Mindestbetrag). Nur offene Rechnungen."""
    by_payer: dict[uuid.UUID, Proposal] = {}
    for a in assessments:
        if a.invoice.open_amount <= 0:
            continue
        p = by_payer.setdefault(a.invoice.payer_id, Proposal(a.invoice.payer_id))
        (p.due if a.due_today else p.held).append(a)
    ready: list[Proposal] = []
    small: list[Proposal] = []
    for p in by_payer.values():
        if not p.due:
            continue
        p.due.sort(key=lambda a: (a.anchor or date.min, a.invoice.number))
        p.held.sort(key=lambda a: a.invoice.number)
        (ready if p.total >= min_amount else small).append(p)
    key = lambda p: (-p.level, -p.total)  # noqa: E731
    return sorted(ready, key=key), sorted(small, key=key)
