"""Sichere Platzhalter für Textbausteine (V-B-03).

Erlaubt sind nur die Namen aus ``PLACEHOLDERS`` in der Form ``{name}``. Es gibt keine Ausdrücke, Filter,
Formatangaben oder Attributzugriffe und keine Template-Engine: Ersetzt wird ausschließlich der Name durch den
übergebenen Wert. Unbekannte Namen und einzelne Klammern sind Fehler und blockieren die spätere Freigabe.
Die Werte werden vom Aufrufer für das Ziel (PDF, E-Mail) passend maskiert.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PLACEHOLDERS: dict[str, str] = {
    "mitgliedsnummer": "Mitgliedsnummer",
    "anrede": "Anrede",
    "name": "Vor- und Nachname bzw. Name der Organisation",
    "zeitraum_von": "Beginn des Abrechnungszeitraums",
    "zeitraum_bis": "Ende des Abrechnungszeitraums",
    "tarif": "Bezeichnung des Beitrags bzw. der Spende",
    "betrag": "Betrag in Euro",
    "rechnungsnummer": "Rechnungsnummer",
    "faelligkeit": "Fälligkeitsdatum",
    "vereinsname": "Name des Vereins",
    "vereins_iban": "IBAN des Vereinskontos (sys → Organisation)",
    "mandatsreferenz": "Mandatsreferenz der SEPA-Lastschrift (nur bei Zahlungsart Lastschrift, sonst leer)",
    "glaeubiger_id": "Gläubiger-Identifikationsnummer des Vereins (nur bei Zahlungsart Lastschrift, sonst leer)",
    "einzugsdatum": "Voraussichtlicher Tag des Lastschrifteinzugs (nur bei Zahlungsart Lastschrift, sonst leer)",
}
#: Platzhalter, deren Werte erst mit einer späteren Phase verfügbar sind
NOT_YET_AVAILABLE: frozenset[str] = frozenset()

#: Erfundene Werte für die Vorschau (V-X-04)
SAMPLE_VALUES: dict[str, str] = {
    "mitgliedsnummer": "10.999",
    "anrede": "Frau",
    "name": "Erika Beispiel",
    "zeitraum_von": "01.01.2027",
    "zeitraum_bis": "31.12.2027",
    "tarif": "Normaltarif",
    "betrag": "50,00 €",
    "rechnungsnummer": "BR-2027-00001",
    "faelligkeit": "31.01.2027",
    "vereinsname": "Beispielverein e. V.",
    "vereins_iban": "DE00 0000 0000 0000 0000 00",
    "mandatsreferenz": "10.999-01",
    "glaeubiger_id": "DE98ZZZ09999999999",
    "einzugsdatum": "31.01.2027",
}

_TOKEN = re.compile(r"\{([^{}]*)\}")


@dataclass(frozen=True)
class Problem:
    message: str
    severity: str = "error"  # error | warning


def check(text: str) -> list[Problem]:
    """Alle Probleme eines Textes; leere Liste, wenn er verwendet werden kann."""
    problems: list[Problem] = []
    for name in _TOKEN.findall(text):
        if name not in PLACEHOLDERS:
            problems.append(Problem(f"Unbekannter Platzhalter {{{name}}}"))
        elif name in NOT_YET_AVAILABLE:
            problems.append(Problem(f"Platzhalter {{{name}}} hat noch keinen Wert", "warning"))
    rest = _TOKEN.sub("", text)
    if "{" in rest or "}" in rest:
        problems.append(Problem("Geschweifte Klammer ohne Gegenstück – Platzhalter haben die Form {name}"))
    return problems


def render(text: str, values: dict[str, str]) -> str:
    """Platzhalter ersetzen. Nur für geprüfte Texte (``check`` ohne Fehler) verwenden."""
    return _TOKEN.sub(lambda m: values.get(m.group(1), m.group(0)), text)
