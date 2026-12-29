"""Rundschreiben (Phase 0.7.4, V-M-05): Platzhalter, Briefanrede und Wahl des Versandwegs.

Reine Funktionen ohne Datenbankzugriff. Platzhalter wie bei den Textbausteinen (``app/domain/placeholders.py``):
nur die Namen aus ``PLACEHOLDERS`` in der Form ``{name}``, keine Ausdrücke. Unbekannte Namen oder einzelne Klammern
verhindern den Versand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from app.domain import placeholders

PLACEHOLDERS: dict[str, str] = {
    "briefanrede": "Anrede mit Namen, z. B. „Sehr geehrte Frau Beispiel“ (ohne Komma)",
    "vorname": "Vorname (bei Organisationen leer)",
    "nachname": "Nachname bzw. Name der Organisation",
    "mitgliedsnummer": "Mitglieds- bzw. Kontaktnummer",
    "eintritt": "Eintrittsdatum",
    "vereinsname": "Name des Vereins",
    "beitrag": "Bezeichnung des heute gültigen Beitrags (mehrere durch Komma getrennt; Spenden nicht)",
    "beitragsbetrag": "Betrag des heute gültigen Beitrags mit Intervall, z. B. „40,00 € jährlich“",
}

#: Erfundene Werte für die Vorschau ohne Empfänger (V-X-04)
SAMPLE_VALUES: dict[str, str] = {
    "briefanrede": "Sehr geehrte Frau Beispiel",
    "vorname": "Erika",
    "nachname": "Beispiel",
    "mitgliedsnummer": "10.999",
    "eintritt": "01.01.2020",
    "vereinsname": "Beispielverein e. V.",
    "beitrag": "Normaltarif",
    "beitragsbetrag": "40,00 € jährlich",
}

_TOKEN = re.compile(r"\{([^{}]*)\}")

#: Hinweis unter jedem Newsletter: wie die Einwilligung widerrufen wird (G-1)
NEWSLETTER_FOOTER = (
    "Sie erhalten diese Nachricht, weil Sie eingewilligt haben, Neuigkeiten von {vereinsname} zu bekommen. "
    "Sie können die Einwilligung jederzeit widerrufen: Antworten Sie einfach auf diese E-Mail."
)


def check(text: str) -> list[placeholders.Problem]:
    problems: list[placeholders.Problem] = []
    for name in _TOKEN.findall(text):
        if name not in PLACEHOLDERS:
            problems.append(placeholders.Problem(f"Unbekannter Platzhalter {{{name}}}"))
    rest = _TOKEN.sub("", text)
    if "{" in rest or "}" in rest:
        problems.append(placeholders.Problem("Geschweifte Klammer ohne Gegenstück – Platzhalter haben die Form {name}"))
    return problems


def render(text: str, values: dict[str, str]) -> str:
    """Platzhalter ersetzen. Nur für geprüfte Texte (``check`` ohne Fehler)."""
    return _TOKEN.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def greeting(kind: str, salutation: str | None, title: str | None, first: str | None, last: str, style: str) -> str:
    """Briefanrede ohne Satzzeichen.

    Förmlich: „Sehr geehrte Frau …“ / „Sehr geehrter Herr …“; persönlich: „Liebe Frau …“ / „Lieber Herr …“.
    Organisationen und Personen ohne Anrede „Frau“ oder „Herr“: „Sehr geehrte Damen und Herren“ bzw. „Guten Tag
    Vorname Nachname“.
    """
    if kind != "person":
        return "Sehr geehrte Damen und Herren"
    sal = (salutation or "").strip().lower()
    name = " ".join(p for p in (title, last) if p)
    personal = style == "personal"
    if sal == "frau":
        return f"{'Liebe' if personal else 'Sehr geehrte'} Frau {name}"
    if sal == "herr":
        return f"{'Lieber' if personal else 'Sehr geehrter'} Herr {name}"
    full = " ".join(p for p in (first, last) if p)
    return f"Guten Tag {full}"


@dataclass(frozen=True)
class Channel:
    channel: str  # email | post | skipped
    reason: str | None = None


SKIP_OBJECTION = "Widerspruch gegen Rundschreiben"
SKIP_NO_MEMBER = "Vereinsmitteilung nur an Mitglieder"
SKIP_EXITED = "nicht mehr Mitglied"
SKIP_NO_CONSENT = "keine gültige Einwilligung in Newsletter"
SKIP_ARCHIVED = "archiviert"
SKIP_NO_ADDRESS = "weder gültige E-Mail-Adresse noch vollständige Anschrift"
SKIP_NO_POSTAL = "Brief gewünscht, aber Anschrift unvollständig"
#: 0.7.5 (I-2): ein Brief je Haushalt; die Begründung nennt, wer den Brief erhält
SKIP_HOUSEHOLD = "ein Brief je Haushalt, Brief geht an"


def consent_valid(consent_on: date | None, withdrawn_on: date | None) -> bool:
    return consent_on is not None and withdrawn_on is None


def choose(
    *,
    kind: str,
    is_member: bool,
    exited: bool,
    archived: bool,
    preference: str,
    consent: bool,
    email: str | None,
    postal_complete: bool,
) -> Channel:
    """Versandweg je Kontakt (G-1, G-2). ``email`` ist eine bereits geprüfte Adresse oder ``None``."""
    if archived:
        return Channel("skipped", SKIP_ARCHIVED)
    if preference == "none":
        return Channel("skipped", SKIP_OBJECTION)
    if kind == "notice":
        if not is_member:
            return Channel("skipped", SKIP_NO_MEMBER)
        if exited:
            return Channel("skipped", SKIP_EXITED)
    elif not consent:
        return Channel("skipped", SKIP_NO_CONSENT)
    if preference == "post":
        return Channel("post") if postal_complete else Channel("skipped", SKIP_NO_POSTAL)
    if email:
        return Channel("email")
    if postal_complete:
        return Channel("post")
    return Channel("skipped", SKIP_NO_ADDRESS)
