"""Zuordnungsvorschläge für Zahlungseingänge (Phase 0.4.3, V-F-07, F-7, docs/KONZEPT_PHASE_0.4.md §7).

Reine Logik ohne Datenbank: Aus einem Zahlungseingang (Verwendungszweck, IBAN, Referenzen, Rest) und den offenen
Forderungen entstehen Vorschläge mit Begründung. Vorschläge werden **nie automatisch** übernommen (F-7); bei
Mehrdeutigkeit gibt es keinen „sicheren“ Vorschlag (K-24).

Regeln (K-23 bis K-26):
- Ein Vorschlag braucht mindestens eine **Referenz**: Rechnungsnummer im Verwendungszweck, Mitglieds- oder
  Debitorennummer im Verwendungszweck, IBAN des Zahlers aus den Bankverbindungen des Mitglieds oder Mandatsreferenz.
  Der Betrag allein reicht nie.
- Passt die Summe aller offenen Forderungen eines Zahlers genau zum Rest, entsteht ein **Sammelvorschlag**.
- Ist der Rest kleiner als die offene Forderung, wird eine **Teilzahlung** vorgeschlagen; ist er größer, wird nur
  der offene Betrag zugeordnet und der Rest bleibt am Umsatz.
"""

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

CENT = Decimal("0.01")

# Gewichte der Merkmale (K-23)
W_INVOICE_NUMBER = 60
W_MANDATE = 40
W_MEMBER_NUMBER = 30
W_IBAN = 30
W_AMOUNT_EXACT = 25
W_SUM_EXACT = 20
W_AMOUNT_PARTIAL = 5

SIGNAL_LABELS = {
    "invoice_number": "Rechnungsnummer im Verwendungszweck",
    "member_number": "Mitglieds- bzw. Debitorennummer im Verwendungszweck",
    "iban": "IBAN des Zahlers ist beim Mitglied hinterlegt",
    "mandate": "Mandatsreferenz passt",
    "amount_exact": "Betrag entspricht dem offenen Betrag",
    "sum_exact": "Betrag entspricht der Summe der offenen Rechnungen",
    "partial": "Teilzahlung (Betrag kleiner als offen)",
    "overpaid": "Überzahlung: Rest bleibt am Umsatz",
}
CONFIDENCE_LABELS = {"sure": "sicher", "likely": "wahrscheinlich", "possible": "möglich"}


@dataclass(frozen=True)
class OpenInvoice:
    id: uuid.UUID
    number: str
    open_amount: Decimal
    #: Kontakte, deren Referenzen zur Rechnung passen (Mitglied und Rechnungsempfänger)
    contact_ids: tuple[uuid.UUID, ...]
    payer_id: uuid.UUID


@dataclass(frozen=True)
class Payment:
    id: uuid.UUID
    rest: Decimal
    purpose: str
    #: Kontakte mit der IBAN des Zahlers (Abgleich über HMAC)
    iban_contacts: tuple[uuid.UUID, ...] = ()
    #: Kontakte mit der Mandatsreferenz des Umsatzes
    mandate_contacts: tuple[uuid.UUID, ...] = ()


@dataclass
class Suggestion:
    transaction_id: uuid.UUID
    #: (Rechnung, zuzuordnender Betrag)
    allocations: list[tuple[uuid.UUID, Decimal]]
    signals: list[str]
    score: int
    confidence: str = "possible"
    ambiguous: bool = False

    @property
    def key(self) -> str:
        """Kennung zum Übernehmen: Umsatz und Zuordnungen (ändert sich, sobald sich der Vorschlag ändert)."""
        parts = sorted(f"{i}:{a}" for i, a in self.allocations)
        return f"{self.transaction_id}|{'|'.join(parts)}"


@dataclass
class Index:
    """Nachschlagetabellen über die offenen Forderungen (einmal je Abruf aufgebaut)."""

    invoices: dict[uuid.UUID, OpenInvoice] = field(default_factory=dict)
    #: kompakte Rechnungsnummer (nur Buchstaben und Ziffern, groß) → Rechnung
    numbers: dict[str, uuid.UUID] = field(default_factory=dict)
    #: Kontakt → offene Rechnungen (als Mitglied oder Empfänger)
    by_contact: dict[uuid.UUID, list[uuid.UUID]] = field(default_factory=dict)
    #: Kontakt → Mitglieds- und Debitorennummern
    contact_numbers: dict[uuid.UUID, list[str]] = field(default_factory=dict)


def compact(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _number_pattern(number: str) -> re.Pattern[str]:
    """Rechnungsnummer mit beliebigen Trennzeichen und Zeilenumbrüchen der Bank, aber mit Wortgrenzen."""
    groups = re.findall(r"[A-Za-z0-9]+", number)
    body = r"[\s\-_/.]*".join(r"\s?".join(re.escape(ch) for ch in g) for g in groups)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![0-9])", re.IGNORECASE)


def _contact_number_pattern(number: str) -> re.Pattern[str]:
    """Mitglieds-/Debitorennummer als eigenes Wort; „10.081“ auch ohne Tausenderpunkt („10081“)."""
    variants = [re.escape(number)]
    digits = number.replace(".", "")
    if digits != number and digits.isdigit() and len(digits) >= 4:
        variants.append(re.escape(digits))
    body = "|".join(variants)
    return re.compile(rf"(?<![A-Za-z0-9.,])(?:{body})(?![A-Za-z0-9]|[.,]\d)", re.IGNORECASE)


def build_index(invoices: Iterable[OpenInvoice], contact_numbers: dict[uuid.UUID, list[str]]) -> Index:
    idx = Index()
    for inv in invoices:
        if inv.open_amount <= 0:
            continue
        idx.invoices[inv.id] = inv
        idx.numbers[compact(inv.number)] = inv.id
        for c in inv.contact_ids:
            idx.by_contact.setdefault(c, []).append(inv.id)
    idx.contact_numbers = {
        c: [n for n in nums if n and len(compact(n)) >= 3] for c, nums in contact_numbers.items() if c in idx.by_contact
    }
    return idx


def _invoice_hits(idx: Index, purpose: str) -> set[uuid.UUID]:
    text = compact(purpose)
    hits: set[uuid.UUID] = set()
    if not text:
        return hits
    for num, inv_id in idx.numbers.items():
        if num and num in text and _number_pattern(idx.invoices[inv_id].number).search(purpose):
            hits.add(inv_id)
    return hits


def _contact_hits(idx: Index, purpose: str) -> set[uuid.UUID]:
    text = compact(purpose)
    hits: set[uuid.UUID] = set()
    if not text:
        return hits
    for contact_id, numbers in idx.contact_numbers.items():
        for n in numbers:
            if compact(n) in text and _contact_number_pattern(n).search(purpose):
                hits.add(contact_id)
                break
    return hits


def _confidence(s: Suggestion) -> str:
    strong = "invoice_number" in s.signals or "mandate" in s.signals
    exact = "amount_exact" in s.signals or "sum_exact" in s.signals
    if strong and exact:
        return "sure"
    if s.score >= 55:
        return "likely"
    return "possible"


def suggest(payment: Payment, idx: Index, limit: int = 5) -> list[Suggestion]:
    """Vorschläge für einen Zahlungseingang, bester zuerst."""
    rest = payment.rest.quantize(CENT)
    if rest <= 0:
        return []
    purpose = payment.purpose or ""
    by_invoice: dict[uuid.UUID, set[str]] = {}

    def mark(inv_ids: Iterable[uuid.UUID], signal: str) -> None:
        for i in inv_ids:
            by_invoice.setdefault(i, set()).add(signal)

    mark(_invoice_hits(idx, purpose), "invoice_number")
    for contact_id in _contact_hits(idx, purpose):
        mark(idx.by_contact.get(contact_id, []), "member_number")
    for contact_id in payment.iban_contacts:
        mark(idx.by_contact.get(contact_id, []), "iban")
    for contact_id in payment.mandate_contacts:
        mark(idx.by_contact.get(contact_id, []), "mandate")

    weights = {"invoice_number": W_INVOICE_NUMBER, "member_number": W_MEMBER_NUMBER, "iban": W_IBAN,
               "mandate": W_MANDATE}  # fmt: skip
    out: list[Suggestion] = []
    for inv_id, signals in by_invoice.items():
        inv = idx.invoices[inv_id]
        sig = sorted(signals, key=list(SIGNAL_LABELS).index)
        score = sum(weights[s] for s in sig)
        if rest == inv.open_amount:
            sig.append("amount_exact")
            score += W_AMOUNT_EXACT
            amount = rest
        elif rest < inv.open_amount:
            sig.append("partial")
            score += W_AMOUNT_PARTIAL
            amount = rest
        else:
            sig.append("overpaid")
            amount = inv.open_amount
        out.append(Suggestion(payment.id, [(inv_id, amount)], sig, score))

    # Sammelzahlung: mehrere offene Rechnungen desselben Zahlers, deren Summe genau dem Rest entspricht
    groups: dict[uuid.UUID, list[uuid.UUID]] = {}
    for inv_id in by_invoice:
        groups.setdefault(idx.invoices[inv_id].payer_id, []).append(inv_id)
    for inv_ids in groups.values():
        if len(inv_ids) < 2:
            continue
        total = sum((idx.invoices[i].open_amount for i in inv_ids), Decimal("0")).quantize(CENT)
        if total != rest:
            continue
        common = set.intersection(*(by_invoice[i] for i in inv_ids))
        signals = set().union(*(by_invoice[i] for i in inv_ids))
        sig = sorted(signals, key=list(SIGNAL_LABELS).index) + ["sum_exact"]
        score = max(weights[s] for s in common) if common else max(weights[s] for s in signals) - 10
        score += W_SUM_EXACT
        ordered = sorted(inv_ids, key=lambda i: idx.invoices[i].number)
        out.append(Suggestion(payment.id, [(i, idx.invoices[i].open_amount) for i in ordered], sig, score))

    out.sort(key=lambda s: (-s.score, len(s.allocations), s.key))
    for s in out:
        s.confidence = _confidence(s)
    # Mehrdeutig: gleich gute Spitze (K-24) – dann ist kein Vorschlag „sicher“
    if len(out) > 1 and out[0].score == out[1].score:
        top = out[0].score
        for s in out:
            if s.score == top:
                s.ambiguous = True
                if s.confidence == "sure":
                    s.confidence = "likely"
    return out[:limit]
