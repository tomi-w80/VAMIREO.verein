"""Berechnung von Rechnungen über Erlöse (Phase 0.3.5, Festlegung S-2 vom 21.12.2026).

Der Verein hinterlegt je Erlös Bezeichnung, Nettopreis und die steuerliche Behandlung; die Anwendung entscheidet
nichts selbst (keine Umsatzsteuerautomatik). Steuerliche Behandlung nach den Kategorien der E-Rechnung (EN 16931,
UNTDID 5305), damit die E-Rechnung (0.3.6) dieselben Zahlen verwendet:

* ``S`` – Umsatzsteuer zum hinterlegten Satz (z. B. 19 % oder 7 %),
* ``E`` – steuerbefreit, mit Pflichthinweis (z. B. „Steuerfrei nach § 4 Nr. 22 UStG“ oder Kleinunternehmer § 19 UStG),
* ``O`` – nicht steuerbar, mit Hinweis.

Rechenregel (EN 16931, BR-CO-10, BR-S-08, BR-S-09): Positionsbetrag netto = Menge × Einzelpreis, kaufmännisch auf
Cent gerundet; Umsatzsteuer je Steuersatz = Summe der Nettobeträge dieses Satzes × Satz, gerundet. Gesamtbetrag =
Summe netto + Summe Umsatzsteuer. Geldbeträge sind ``Decimal`` (V-K-01).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

TaxCategory = Literal["S", "E", "O"]
TAX_CATEGORIES: tuple[str, ...] = ("S", "E", "O")
TAX_CATEGORY_LABELS = {
    "S": "Umsatzsteuer",
    "E": "steuerfrei (0 %)",
    "O": "nicht steuerbar (0 %)",
}
CENT = Decimal("0.01")
HUNDRED = Decimal(100)


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_rate(rate: Decimal) -> str:
    """19.00 → „19 %“, 5.50 → „5,5 %“."""
    text = f"{rate.normalize():f}".replace(".", ",")
    return f"{text} %"


def tax_label(category: str, rate: Decimal) -> str:
    return f"{format_rate(rate)} USt." if category == "S" else TAX_CATEGORY_LABELS[category]


@dataclass(frozen=True)
class Line:
    quantity: Decimal
    unit_price: Decimal
    tax_category: str
    tax_rate: Decimal
    tax_note: str | None = None

    @property
    def net(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass(frozen=True)
class TaxGroup:
    category: str
    rate: Decimal
    net: Decimal
    tax: Decimal
    note: str | None

    @property
    def label(self) -> str:
        return tax_label(self.category, self.rate)

    def as_dict(self) -> dict[str, str | None]:
        return {
            "category": self.category,
            "rate": f"{self.rate:.2f}",
            "net": f"{self.net:.2f}",
            "tax": f"{self.tax:.2f}",
            "note": self.note,
        }


@dataclass(frozen=True)
class Totals:
    net: Decimal
    tax: Decimal
    groups: tuple[TaxGroup, ...]

    @property
    def gross(self) -> Decimal:
        return self.net + self.tax


def totals(lines: Iterable[Line]) -> Totals:
    """Summen und Steuerausweis je Kategorie, Satz und Hinweis (Reihenfolge: erstes Vorkommen)."""
    groups: dict[tuple[str, Decimal, str | None], Decimal] = {}
    for line in lines:
        key = (line.tax_category, line.tax_rate, line.tax_note if line.tax_category != "S" else None)
        groups[key] = groups.get(key, Decimal("0.00")) + line.net
    result = tuple(
        TaxGroup(cat, rate, net, money(net * rate / HUNDRED) if cat == "S" else Decimal("0.00"), note)
        for (cat, rate, note), net in groups.items()
    )
    net_sum = sum((g.net for g in result), Decimal("0.00"))
    tax_sum = sum((g.tax for g in result), Decimal("0.00"))
    return Totals(net_sum, tax_sum, result)


def check_tax(category: str, rate: Decimal, note: str | None) -> dict[str, str]:
    """Plausibilität der steuerlichen Angaben eines Erlöses; leeres Ergebnis, wenn alles passt."""
    errors: dict[str, str] = {}
    if category not in TAX_CATEGORIES:
        errors["tax_category"] = "Unbekannte steuerliche Behandlung."
    elif category == "S":
        if not (Decimal("0") < rate < HUNDRED):
            errors["tax_rate"] = "Bitte einen Steuersatz über 0 und unter 100 % angeben."
    else:
        if rate != 0:
            errors["tax_rate"] = "Steuerbefreite und nicht steuerbare Erlöse haben den Satz 0 %."
        if not (note or "").strip():
            errors["tax_note"] = "Bitte den Hinweis angeben, der auf der Rechnung erscheinen muss."
    return errors
