"""IBAN prüfen, normalisieren und maskieren (ISO 13616, Prüfziffer nach ISO 7064 Mod 97-10).

Geprüft werden Aufbau, Länge je Land (SEPA-Länder) und Prüfziffer. Ob das Konto existiert, lässt sich so
nicht feststellen. Die IBAN wird nur verschlüsselt gespeichert; angezeigt wird die maskierte Form.
"""

import re

# Länge der IBAN je Land (SEPA-Raum); andere Länder: 15–34 Zeichen
IBAN_LENGTHS: dict[str, int] = {
    "AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "EE": 20,
    "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GI": 23, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26,
    "IT": 27, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28,
    "PT": 25, "RO": 24, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "VA": 22,
}  # fmt: skip
_FORM = re.compile(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}")
_BIC = re.compile(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?")


def normalize(value: str) -> str:
    """Leerzeichen entfernen, Großbuchstaben."""
    return re.sub(r"\s+", "", value).upper()


def check(value: str) -> str | None:
    """Fehlermeldung oder ``None``, wenn die IBAN gültig ist (``value`` normalisiert)."""
    if not _FORM.fullmatch(value):
        return "Keine gültige IBAN (Aufbau: Ländercode, Prüfziffer, Kontoangaben)"
    expected = IBAN_LENGTHS.get(value[:2])
    if expected is not None and len(value) != expected:
        return f"Eine IBAN aus {value[:2]} hat {expected} Zeichen, nicht {len(value)}"
    digits = "".join(str(int(ch, 36)) for ch in value[4:] + value[:4])
    if int(digits) % 97 != 1:
        return "Die Prüfziffer der IBAN stimmt nicht – bitte auf Tippfehler prüfen"
    return None


def check_bic(value: str) -> str | None:
    return None if _BIC.fullmatch(value) else "Keine gültige BIC (8 oder 11 Zeichen)"


def mask(value: str) -> str:
    """Ländercode, Prüfziffer und die letzten vier Zeichen, z. B. „DE89 … 3000“."""
    return f"{value[:4]} … {value[-4:]}"


def group(value: str) -> str:
    """In Vierergruppen zur Anzeige, z. B. „DE89 3704 0044 0532 0130 00“."""
    return " ".join(value[i : i + 4] for i in range(0, len(value), 4))
