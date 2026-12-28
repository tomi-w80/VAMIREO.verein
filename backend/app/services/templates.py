"""E-Mail-Vorlagen mit Platzhaltern `{{name}}` (TA-M05).

Nur Platzhalter aus der Positivliste sind zulässig. Pflichtplatzhalter einer Vorlage müssen vor
dem Versand auflösbar sein; andernfalls wird kein Versandauftrag erzeugt.
"""

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.models import EmailTemplate

PLACEHOLDERS: dict[str, str] = {
    "vorname": "Vorname der empfangenden Person",
    "nachname": "Nachname der empfangenden Person",
    "verein": "Name des Vereins (Sys → Organisation)",
    "betreff": "Kurzer Betreff der Benachrichtigung (nur interne Nachrichten)",
    "hinweis": "Text der Benachrichtigung (nur interne Nachrichten)",
    "link": "Link in die Anwendung (nur interne Nachrichten)",
    # Rechnungsversand (0.3.4, B-13)
    "name": "Name des Rechnungsempfängers (Person oder Organisation)",
    "mitgliedsnummer": "Mitgliedsnummer",
    "dokument": "Art des Dokuments, z. B. Beitragsrechnung",
    "rechnungsnummer": "Rechnungsnummer",
    "stornonummer": "Nummer des Stornos",
    "betrag": "Rechnungsbetrag",
    "faelligkeit": "Fälligkeitsdatum",
    "zahlungshinweis": "Zahlungshinweis je Zahlungsart (bei Überweisung mit Bankverbindung und Verwendungszweck)",
    # Mitgliederportal (0.6.1, W-16)
    "referenz": "Referenz des Antrags im Mitgliederportal",
    "portallink": "Link ins Mitgliederportal (Bestätigung oder Antwort auf eine Rückfrage)",
    "antragsteller": "Name der Person, für die ein Antrag gestellt wurde (an die gesetzliche Vertretung)",
    "nachricht": "Text einer Rückfrage oder Mitteilung zum Antrag",
    "eintritt": "Datum des Eintritts",
    "mandatshinweis": "Hinweis auf das SEPA-Lastschriftmandat auf Papier (nur bei Lastschrift)",
    # Beitragsänderung (0.6.2, V-P-03)
    "beitrag": "Beitrag mit Betrag und Intervall, ggf. mit zusätzlichem Betrag",
    "wirksam": "Datum, ab dem eine Beitragsänderung gilt",
}
_PATTERN = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class Rendered:
    subject: str
    body: str
    template_key: str
    template_version: int


def placeholders_in(text: str) -> set[str]:
    return {m.group(1) for m in _PATTERN.finditer(text)}


# Platzhalter, die nur in internen Nachrichten zulässig sind (keine internen Links an Mitglieder).
INTERNAL_ONLY = frozenset({"betreff", "hinweis", "link"})


def validate_template(subject: str, body: str, required: list[str], audience: str) -> None:
    used = placeholders_in(subject) | placeholders_in(body)
    unknown = sorted(p for p in used if p not in PLACEHOLDERS)
    if unknown:
        raise bad_request(
            "Unbekannte Platzhalter: " + ", ".join("{{" + p + "}}" for p in unknown),
            {"body_text": "Unbekannte Platzhalter"},
        )
    internal = sorted(used & INTERNAL_ONLY) if audience != "intern" else []
    if internal:
        raise bad_request(
            "Nur in internen Nachrichten zulässig: " + ", ".join("{{" + p + "}}" for p in internal),
            {"body_text": "Platzhalter nur intern zulässig"},
        )
    missing = sorted(set(required) - used)
    if missing:
        raise bad_request(
            "Pflichtplatzhalter fehlen: " + ", ".join("{{" + p + "}}" for p in missing),
            {"body_text": "Pflichtplatzhalter fehlen"},
        )
    if "\n" in subject or "\r" in subject:
        raise bad_request("Der Betreff darf keine Zeilenumbrüche enthalten.", {"subject": "Ungültig"})


def _fill(text: str, values: dict[str, str]) -> str:
    return _PATTERN.sub(lambda m: values.get(m.group(1), m.group(0)), text)


# Fiktive Beispieldaten für die Vorschau in sys → E-Mail-Vorlagen (keine realen Mitgliederdaten).
SAMPLE_VALUES: dict[str, str] = {
    "vorname": "Erika",
    "nachname": "Musterfrau",
    "verein": "Musterverein e. V.",
    "betreff": "Neue Aufgabe",
    "hinweis": "Für Sie liegt eine neue Aufgabe vor.",
    "link": "https://verein.example.invalid/app/",
    "name": "Erika Musterfrau",
    "mitgliedsnummer": "10.001",
    "dokument": "Beitragsrechnung",
    "rechnungsnummer": "BR-2027-00001",
    "stornonummer": "ST-2027-00001",
    "betrag": "40,00 €",
    "faelligkeit": "31.01.2027",
    "zahlungshinweis": "Bitte überweisen Sie den Betrag bis zum 31.01.2027 auf das Konto IBAN DE02 1203 0000 0000 "
    "2020 51 (Musterverein e. V.), Verwendungszweck: BR-2027-00001, 10.001.",
    "referenz": "A-7K3M9QXP",
    "portallink": "https://verein.example.invalid/portal/?seite=bestaetigen#t=Beispiel",
    "antragsteller": "Max Musterfrau",
    "nachricht": "Bitte senden Sie uns noch einen Nachweis für die Ermäßigung.",
    "eintritt": "01.02.2027",
    "mandatshinweis": "Sie haben die Zahlung per Lastschrift gewählt. Wir senden Ihnen das SEPA-Lastschriftmandat zur "
    "Unterschrift zu.",
    "beitrag": "Ermäßigter Beitrag (20,00 € jährlich) zuzüglich 5,00 €",
    "wirksam": "01.01.2028",
}


def preview_text(subject: str, body: str) -> tuple[str, str]:
    """Vorschau eines (ungespeicherten) Vorlagentexts mit fiktiven Beispieldaten (P4-01)."""
    values = SAMPLE_VALUES
    used = placeholders_in(subject) | placeholders_in(body)
    filled = {p: values.get(p, "") for p in used}
    return " ".join(_fill(subject, filled).split()), _fill(body, filled)


def render(db: Session, key: str, values: dict[str, str | None]) -> Rendered:
    template = db.execute(select(EmailTemplate).where(EmailTemplate.key == key)).scalar_one_or_none()
    if template is None:
        raise TemplateError(f"Vorlage {key} fehlt")
    clean = {k: v.strip() for k, v in values.items() if v and v.strip()}
    used = placeholders_in(template.subject) | placeholders_in(template.body_text)
    unresolved = sorted(p for p in used if p not in clean and p in template.required_placeholders)
    if unresolved:
        raise TemplateError("Nicht auflösbare Pflichtplatzhalter: " + ", ".join(unresolved))
    # Optionale, nicht belegte Platzhalter werden leer ersetzt statt roh versendet.
    filled = {p: clean.get(p, "") for p in used}
    subject = " ".join(_fill(template.subject, filled).split())
    return Rendered(subject, _fill(template.body_text, filled), template.key, template.version)


def get_template(db: Session, key: str) -> EmailTemplate:
    template = db.execute(select(EmailTemplate).where(EmailTemplate.key == key)).scalar_one_or_none()
    if template is None:
        raise TemplateError(f"Vorlage {key} fehlt")
    return template
