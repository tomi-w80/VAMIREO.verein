"""SEPA-Lastschriftdatei pain.008.001.08 (ISO 20022, DK-Datenformat; Entscheidung F-6) und TARGET2-Kalender.

Die Datei wird nur erzeugt, wenn sie gegen das ISO-Schema (``app/schemas/sepa/pain.008.001.08.xsd``) gültig ist.
Texte werden auf den SEPA-Zeichensatz gebracht (Umlaute umschrieben, unzulässige Zeichen ersetzt), damit die Bank die
Datei nicht wegen einzelner Namen ablehnt. Basislastschrift (CORE); Folgelastschriften als ``RCUR`` (seit dem
EPC-Regelwerk 2016 auch für die erste Lastschrift zulässig, K-15), einmalige Mandate als ``OOFF``.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import cache
from pathlib import Path
from xml.etree import ElementTree as ET

NS = "urn:iso:std:iso:20022:tech:xsd:pain.008.001.08"
SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "sepa" / "pain.008.001.08.xsd"
SEQUENCES = ("RCUR", "OOFF")

_TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "&": "+"})
_ALLOWED = re.compile(r"[^A-Za-z0-9/\-?:().,'+ ]")


class Pain008Error(ValueError):
    """Die Lastschriftdatei ließe sich nicht gültig erzeugen."""


def sepa_text(value: str | None, max_len: int) -> str:
    """Text im SEPA-Zeichensatz (Latin-Grundzeichen), Umlaute umschrieben, Leerzeichen zusammengefasst."""
    text = (value or "").translate(_TRANSLIT)
    text = _ALLOWED.sub(".", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len].rstrip()


# ------------------------------------------------------------------------------------------- TARGET2-Kalender


def _easter(year: int) -> date:
    """Ostersonntag (gregorianisch, Algorithmus nach Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    day = (h + m - 7 * n + 114) % 31 + 1
    return date(year, month, day)


def target2_holidays(year: int) -> set[date]:
    """Tage ohne SEPA-Abwicklung: Neujahr, Karfreitag, Ostermontag, 1. Mai, 25. und 26. Dezember."""
    easter = _easter(year)
    return {
        date(year, 1, 1),
        easter - timedelta(days=2),
        easter + timedelta(days=1),
        date(year, 5, 1),
        date(year, 12, 25),
        date(year, 12, 26),
    }


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in target2_holidays(d.year)


def next_business_day(d: date) -> date:
    """``d`` selbst, wenn Geschäftstag, sonst der nächste TARGET2-Geschäftstag."""
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


# ------------------------------------------------------------------------------------------------------ Datei


@dataclass(frozen=True)
class Creditor:
    name: str
    iban: str
    bic: str | None
    creditor_id: str


@dataclass(frozen=True)
class Amendment:
    """Änderung seit dem letzten Einzug: ursprüngliche IBAN (gleiches Institut) bzw. ``SMNDA`` (anderes Institut)
    und/oder ursprüngliche Gläubiger-ID."""

    original_iban: str | None = None
    new_debtor_agent: bool = False
    original_creditor_id: str | None = None


@dataclass(frozen=True)
class Debit:
    end_to_end_id: str
    amount: Decimal
    mandate_id: str
    signed_on: date
    debtor_name: str
    debtor_iban: str
    debtor_bic: str | None
    remittance: str
    sequence: str = "RCUR"
    amendment: Amendment | None = None


@dataclass
class Pain008:
    message_id: str
    created: datetime
    collection_date: date
    creditor: Creditor
    debits: list[Debit] = field(default_factory=list)

    @property
    def control_sum(self) -> Decimal:
        return sum((d.amount for d in self.debits), Decimal("0.00"))


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, f"{{{NS}}}{tag}", attrs)
    if text is not None:
        el.text = text
    return el


def _path(parent: ET.Element, *tags: str, text: str | None = None) -> ET.Element:
    el = parent
    for tag in tags:
        el = _sub(el, tag)
    if text is not None:
        el.text = text
    return el


def _agent(parent: ET.Element, tag: str, bic: str | None) -> None:
    inst = _path(parent, tag, "FinInstnId")
    if bic:
        _sub(inst, "BICFI", bic)
    else:
        _path(inst, "Othr", "Id", text="NOTPROVIDED")


def _creditor_scheme(parent: ET.Element, tag: str, creditor_id: str) -> None:
    othr = _path(parent, tag, "Id", "PrvtId", "Othr")
    _sub(othr, "Id", creditor_id)
    _path(othr, "SchmeNm", "Prtry", text="SEPA")


def _amount(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01')):.2f}"


def build(doc: Pain008) -> bytes:
    """pain.008.001.08 als UTF-8-XML; je Sequenztyp ein Zahlungsblock (PmtInf). Prüft gegen das Schema."""
    if not doc.debits:
        raise Pain008Error("Der Stapel enthält keine Lastschrift.")
    ET.register_namespace("", NS)
    root = ET.Element(f"{{{NS}}}Document")
    init = _sub(root, "CstmrDrctDbtInitn")
    hdr = _sub(init, "GrpHdr")
    _sub(hdr, "MsgId", doc.message_id)
    _sub(hdr, "CreDtTm", doc.created.replace(microsecond=0).isoformat())
    _sub(hdr, "NbOfTxs", str(len(doc.debits)))
    _sub(hdr, "CtrlSum", _amount(doc.control_sum))
    _path(hdr, "InitgPty", "Nm", text=sepa_text(doc.creditor.name, 70))
    for seq in SEQUENCES:
        debits = [d for d in doc.debits if d.sequence == seq]
        if not debits:
            continue
        pmt = _sub(init, "PmtInf")
        _sub(pmt, "PmtInfId", f"{doc.message_id}-{seq}"[:35])
        _sub(pmt, "PmtMtd", "DD")
        _sub(pmt, "NbOfTxs", str(len(debits)))
        _sub(pmt, "CtrlSum", _amount(sum((d.amount for d in debits), Decimal("0.00"))))
        tp = _sub(pmt, "PmtTpInf")
        _path(tp, "SvcLvl", "Cd", text="SEPA")
        _path(tp, "LclInstrm", "Cd", text="CORE")
        _sub(tp, "SeqTp", seq)
        _sub(pmt, "ReqdColltnDt", doc.collection_date.isoformat())
        _path(pmt, "Cdtr", "Nm", text=sepa_text(doc.creditor.name, 70))
        _path(pmt, "CdtrAcct", "Id", "IBAN", text=doc.creditor.iban)
        _agent(pmt, "CdtrAgt", doc.creditor.bic)
        _sub(pmt, "ChrgBr", "SLEV")
        _creditor_scheme(pmt, "CdtrSchmeId", doc.creditor.creditor_id)
        for d in debits:
            tx = _sub(pmt, "DrctDbtTxInf")
            _path(tx, "PmtId", "EndToEndId", text=d.end_to_end_id)
            _sub(tx, "InstdAmt", _amount(d.amount), Ccy="EUR")
            mndt = _path(tx, "DrctDbtTx", "MndtRltdInf")
            _sub(mndt, "MndtId", d.mandate_id)
            _sub(mndt, "DtOfSgntr", d.signed_on.isoformat())
            am = d.amendment
            if am and (am.original_iban or am.new_debtor_agent or am.original_creditor_id):
                _sub(mndt, "AmdmntInd", "true")
                det = _sub(mndt, "AmdmntInfDtls")
                if am.original_creditor_id:
                    _creditor_scheme(det, "OrgnlCdtrSchmeId", am.original_creditor_id)
                if am.new_debtor_agent:
                    _path(det, "OrgnlDbtrAcct", "Id", "Othr", "Id", text="SMNDA")
                elif am.original_iban:
                    _path(det, "OrgnlDbtrAcct", "Id", "IBAN", text=am.original_iban)
            else:
                _sub(mndt, "AmdmntInd", "false")
            _agent(tx, "DbtrAgt", d.debtor_bic)
            _path(tx, "Dbtr", "Nm", text=sepa_text(d.debtor_name, 70) or "Unbekannt")
            _path(tx, "DbtrAcct", "Id", "IBAN", text=d.debtor_iban)
            _path(tx, "RmtInf", "Ustrd", text=sepa_text(d.remittance, 140))
    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    if problems := validate(data):
        raise Pain008Error("Die Lastschriftdatei entspricht nicht dem Schema: " + "; ".join(problems[:3]))
    return data


@cache
def _schema():  # noqa: ANN202 – lxml-Objekt
    from lxml import etree  # type: ignore[import-untyped]

    return etree.XMLSchema(etree.parse(str(SCHEMA_PATH)))


def validate(data: bytes) -> list[str]:
    """Fehlermeldungen der Schemaprüfung (leer = gültig)."""
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        tree = etree.fromstring(data, parser)
    except etree.XMLSyntaxError as exc:
        return [str(exc)]
    schema = _schema()
    if schema.validate(tree):
        return []
    return [f"Zeile {e.line}: {e.message}" for e in schema.error_log]
