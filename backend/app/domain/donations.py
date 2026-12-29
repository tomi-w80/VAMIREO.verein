"""Fachregeln für Zuwendungsbestätigungen (Phase 0.7.3, V-S-01, E-1 bis E-8).

Reine Funktionen ohne Datenbank: Betrag in Buchstaben, Prüfung der Angaben zur Steuerbegünstigung (E-6, § 63 Abs. 5
AO) und die Texte nach dem amtlichen Muster „Bestätigung über Geldzuwendungen/Mitgliedsbeitrag“ bzw.
„Sammelbestätigung über Geldzuwendungen/Mitgliedsbeiträge“ für Körperschaften nach § 5 Abs. 1 Nr. 9 KStG.

Der Wortlaut folgt den amtlichen Mustern (BMF). Er ist vor dem Produktivbetrieb gegen die aktuell gültige Fassung zu
prüfen (V-S-01: Steuerberatung/Freigabe vor Produktivbetrieb, OE-39).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

#: Bescheid nach § 63 Abs. 5 AO höchstens so viele Jahre alt (Freistellungsbescheid bzw. Feststellung § 60a AO)
VALID_YEARS = {"notice": 5, "assessment_60a": 3}
EXEMPTION_LABELS = {
    "notice": "Freistellungsbescheid bzw. Anlage zum Körperschaftsteuerbescheid",
    "assessment_60a": "Feststellung der satzungsmäßigen Voraussetzungen nach § 60a AO",
}
KIND_LABELS = {"donation": "Geldzuwendung", "membership_fee": "Mitgliedsbeitrag"}

TITLE_SINGLE = "Bestätigung über Geldzuwendungen/Mitgliedsbeitrag"
TITLE_COLLECTIVE = "Sammelbestätigung über Geldzuwendungen/Mitgliedsbeiträge"
SUBTITLE = (
    "im Sinne des § 10b des Einkommensteuergesetzes an eine der in § 5 Abs. 1 Nr. 9 des Körperschaftsteuergesetzes "
    "bezeichneten Körperschaften, Personenvereinigungen oder Vermögensmassen"
)
NO_FURTHER_RECEIPTS = (
    "Es wird bestätigt, dass über die in der Gesamtsumme enthaltenen Zuwendungen keine weiteren Bestätigungen, weder "
    "formelle Zuwendungsbestätigungen noch Beitragsquittungen oder Ähnliches ausgestellt wurden und werden."
)
WAIVER_SEE_ANNEX = (
    "Ob es sich um den Verzicht auf Erstattung von Aufwendungen handelt, ist der Anlage zur Sammelbestätigung zu "
    "entnehmen."
)
LIABILITY_NOTE = (
    "Hinweis: Wer vorsätzlich oder grob fahrlässig eine unrichtige Zuwendungsbestätigung erstellt oder veranlasst, "
    "dass Zuwendungen nicht zu den in der Zuwendungsbestätigung angegebenen steuerbegünstigten Zwecken verwendet "
    "werden, haftet für die entgangene Steuer (§ 10b Abs. 4 EStG, § 9 Abs. 3 KStG, § 9 Nr. 5 GewStG)."
)
VALIDITY_NOTE = (
    "Diese Bestätigung wird nicht als Nachweis für die steuerliche Berücksichtigung der Zuwendung anerkannt, wenn das "
    "Datum des Freistellungsbescheides länger als 5 Jahre bzw. das Datum der Feststellung der Einhaltung der "
    "satzungsmäßigen Voraussetzungen nach § 60a Abs. 1 AO länger als 3 Jahre seit Ausstellung des Bescheides "
    "zurückliegt (§ 63 Abs. 5 AO)."
)
MACHINE_NOTE = "Diese Zuwendungsbestätigung wurde maschinell erstellt und ist ohne Unterschrift gültig."
SIGNATURE_CAPTION = "(Ort, Datum und Unterschrift des Zuwendungsempfängers)"

# ---------------------------------------------------------------------------------------- Betrag in Buchstaben

_ONES = [
    "null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
    "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn",
]  # fmt: skip
_TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]


def _below_100(n: int, final: bool) -> str:
    """0 < n < 100; ``final``: am Wortende „eins“, sonst „ein“ (einhundert, einundzwanzig)."""
    if n < 20:
        if n == 1:
            return "eins" if final else "ein"
        return _ONES[n]
    tens, ones = divmod(n, 10)
    if ones == 0:
        return _TENS[tens]
    return ("ein" if ones == 1 else _ONES[ones]) + "und" + _TENS[tens]


def _below_1000(n: int, final: bool) -> str:
    hundreds, rest = divmod(n, 100)
    out = ""
    if hundreds:
        out = ("ein" if hundreds == 1 else _ONES[hundreds]) + "hundert"
    if rest:
        out += _below_100(rest, final)
    return out


def number_in_words(n: int) -> str:
    """Ganze Zahl in Buchstaben (0 bis unter eine Billion): 1234 → „eintausendzweihundertvierunddreißig“."""
    if n < 0 or n >= 10**12:
        raise ValueError("Zahl außerhalb des Bereichs")
    if n == 0:
        return "null"
    billions, rest = divmod(n, 10**9)
    millions, rest = divmod(rest, 10**6)
    thousands, rest = divmod(rest, 1000)
    parts: list[str] = []
    for value, singular, plural in (
        (billions, "eine Milliarde", "Milliarden"),
        (millions, "eine Million", "Millionen"),
    ):
        if value:
            parts.append(singular if value == 1 else f"{_below_1000(value, False)} {plural}")
    tail = ""
    if thousands:
        tail = ("ein" if thousands == 1 else _below_1000(thousands, False)) + "tausend"
    if rest:
        tail += _below_1000(rest, True)
    if tail:
        parts.append(tail)
    return " ".join(parts)


def amount_in_words(amount: Decimal) -> str:
    """Betrag in Buchstaben für das Muster, z. B. 125,50 € → „einhundertfünfundzwanzig Euro und fünfzig Cent“."""
    value = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise ValueError("Betrag muss positiv sein")
    euros = int(value)
    cents = int((value - euros) * 100)
    euro_text = "ein Euro" if euros == 1 else f"{number_in_words(euros)} Euro"
    if not cents:
        return euro_text
    cent_text = "ein Cent" if cents == 1 else f"{number_in_words(cents)} Cent"
    return f"{euro_text} und {cent_text}" if euros else cent_text


# ----------------------------------------------------------------------------------- Steuerbegünstigung (E-6)


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29.02. → 28.02.
        return d.replace(year=d.year + years, day=28)


def valid_until(kind: str, notice_date: date) -> date:
    """Letzter Tag, an dem eine Bestätigung auf diesen Bescheid gestützt werden kann (§ 63 Abs. 5 AO)."""
    return _add_years(notice_date, VALID_YEARS[kind])


@dataclass
class ExemptionCheck:
    problems: list[str]
    valid_until: date | None


def check_exemption(org: dict[str, Any], on: date) -> ExemptionCheck:
    """Angaben zur Steuerbegünstigung vollständig und am Tag ``on`` noch verwendbar? Sonst keine Freigabe (E-6)."""
    problems: list[str] = []
    kind = org.get("exemption_kind")
    notice_date: date | None = org.get("exemption_notice_date")
    if kind not in VALID_YEARS:
        problems.append("Art des Bescheids fehlt (sys → Organisation, Steuerbegünstigung).")
    if not org.get("tax_office"):
        problems.append("Finanzamt fehlt (sys → Organisation).")
    if not org.get("tax_number"):
        problems.append("Steuernummer fehlt (sys → Organisation).")
    if notice_date is None:
        problems.append("Datum des Bescheids fehlt (sys → Organisation).")
    if not org.get("tax_privileged_purposes"):
        problems.append("Steuerbegünstigte Zwecke fehlen (sys → Organisation).")
    if kind == "notice" and not org.get("exemption_period"):
        problems.append("Veranlagungszeitraum des Freistellungsbescheids fehlt (sys → Organisation).")
    until = None
    if kind in VALID_YEARS and notice_date is not None:
        until = valid_until(kind, notice_date)
        if notice_date > on:
            problems.append("Das Datum des Bescheids liegt in der Zukunft.")
        elif on > until:
            years = VALID_YEARS[kind]
            problems.append(
                f"Der Bescheid vom {notice_date:%d.%m.%Y} ist älter als {years} Jahre (§ 63 Abs. 5 AO). Bitte den "
                "aktuellen Bescheid unter sys → Organisation eintragen."
            )
    return ExemptionCheck(problems, until)


# ----------------------------------------------------------------------------------------------- Mustertexte


def office_name(value: str | None) -> str:
    """Ort des Finanzamts für „des Finanzamtes …“: ein vorangestelltes „Finanzamt“ entfällt."""
    text = " ".join((value or "").split())
    for prefix in ("Finanzamt ", "FA "):
        if text.lower().startswith(prefix.lower()):
            return text[len(prefix) :]
    return text


def exemption_text(issuer: dict[str, Any]) -> str:
    purposes = issuer.get("tax_privileged_purposes") or ""
    office, number = office_name(issuer.get("tax_office")), issuer.get("tax_number") or ""
    notice = issuer.get("exemption_notice_date")
    notice_text = date.fromisoformat(notice).strftime("%d.%m.%Y") if isinstance(notice, str) else ""
    if issuer.get("exemption_kind") == "assessment_60a":
        return (
            "Die Einhaltung der satzungsmäßigen Voraussetzungen nach den §§ 51, 59, 60 und 61 AO wurde vom Finanzamt "
            f"{office}, StNr. {number}, mit Bescheid vom {notice_text} nach § 60a AO gesondert festgestellt. Wir "
            f"fördern nach unserer Satzung {purposes}."
        )
    return (
        f"Wir sind wegen Förderung {purposes} nach dem Freistellungsbescheid bzw. nach der Anlage zum "
        f"Körperschaftsteuerbescheid des Finanzamtes {office}, StNr. {number}, vom {notice_text} für den letzten "
        f"Veranlagungszeitraum {issuer.get('exemption_period') or ''} nach § 5 Abs. 1 Nr. 9 des "
        "Körperschaftsteuergesetzes von der Körperschaftsteuer und nach § 3 Nr. 6 des Gewerbesteuergesetzes von der "
        "Gewerbesteuer befreit."
    )


def usage_text(issuer: dict[str, Any], collective: bool) -> str:
    what = "die Zuwendungen" if collective else "die Zuwendung"
    return (
        f"Es wird bestätigt, dass {what} nur zur Förderung {issuer.get('tax_privileged_purposes') or ''} verwendet "
        + ("werden." if collective else "wird.")
    )


def membership_text(collective: bool) -> str:
    """Nur bei Einrichtungen, deren Mitgliedsbeiträge nicht abziehbar sind (E-1 aus)."""
    if collective:
        return (
            "Es wird bestätigt, dass es sich nicht um Mitgliedsbeiträge handelt, deren Abzug nach § 10b Abs. 1 des "
            "Einkommensteuergesetzes ausgeschlossen ist."
        )
    return (
        "Es wird bestätigt, dass es sich nicht um einen Mitgliedsbeitrag handelt, dessen Abzug nach § 10b Abs. 1 des "
        "Einkommensteuergesetzes ausgeschlossen ist."
    )
