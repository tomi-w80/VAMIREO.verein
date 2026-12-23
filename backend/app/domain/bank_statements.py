"""Kontoauszüge lesen: CAMT.052/053/054 (auch als ZIP), MT940 und CSV (Phase 0.4.1, V-F-05).

Reine Funktionen ohne Datenbank. Ergebnis ist eine Liste von Umsätzen (``Entry``) mit normalisierten Werten und den
Salden je Auszug (``Statement``). Fehler einer einzelnen Zeile stehen am Umsatz (``errors``), Fehler der ganzen Datei
werfen ``StatementFormatError``.

Sicherheit: XML wird mit ``defusedxml`` ohne DTD, Entitäten und externe Verweise gelesen; Datei-, ZIP- und
Mengengrenzen verhindern Speicherfresser (TA-X02). Beträge sind ``Decimal`` (V-K-01).
"""

import csv
import hashlib
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeET

from app.domain import sepa

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ENTRIES = 20_000
MAX_ZIP_MEMBERS = 100
MAX_ZIP_TOTAL = 50 * 1024 * 1024
CENT = Decimal("0.01")

FORMAT_LABELS = {
    "camt.053": "CAMT.053 (Tagesauszug)",
    "camt.052": "CAMT.052 (Umsatzinformation)",
    "camt.054": "CAMT.054 (Sammelbuchungsdatei)",
    "mt940": "MT940",
    "csv": "CSV",
}
_CAMT_ROOTS = {"BkToCstmrStmt": ("camt.053", "Stmt"), "BkToCstmrAcctRpt": ("camt.052", "Rpt"),
               "BkToCstmrDbtCdtNtfctn": ("camt.054", "Ntfctn")}  # fmt: skip
_BIC = re.compile(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?")


class StatementFormatError(ValueError):
    """Die Datei lässt sich als Ganzes nicht lesen (Meldung für die Oberfläche)."""


@dataclass
class Entry:
    position: int
    booking_date: date | None = None
    value_date: date | None = None
    amount: Decimal | None = None  # Vorzeichen: + Eingang, − Ausgang
    currency: str = "EUR"
    counterparty_name: str | None = None
    counterparty_iban: str | None = None
    counterparty_bic: str | None = None
    purpose: str | None = None
    booking_text: str | None = None
    bank_reference: str | None = None  # starke Bankreferenz (CAMT AcctSvcrRef, CSV-Referenzspalte)
    end_to_end_id: str | None = None
    mandate_reference: str | None = None
    pending: bool = False
    reversal: bool = False
    own_iban: str | None = None  # Auftragskonto laut Zeile (CSV)
    errors: list[str] = field(default_factory=list)

    def as_values(self) -> dict[str, Any]:
        """JSON-fähige Werte für die Vorschau."""
        return {
            "booking_date": self.booking_date.isoformat() if self.booking_date else None,
            "value_date": self.value_date.isoformat() if self.value_date else None,
            "amount": str(self.amount) if self.amount is not None else None,
            "currency": self.currency,
            "counterparty_name": self.counterparty_name,
            "counterparty_iban": self.counterparty_iban,
            "counterparty_bic": self.counterparty_bic,
            "purpose": self.purpose,
            "booking_text": self.booking_text,
            "bank_reference": self.bank_reference,
            "end_to_end_id": self.end_to_end_id,
            "mandate_reference": self.mandate_reference,
            "pending": self.pending,
            "reversal": self.reversal,
        }


@dataclass
class Statement:
    account_iban: str | None = None
    account_ref: str | None = None  # Rohangabe des Kontos (MT940 :25:)
    statement_id: str | None = None
    opening_balance: Decimal | None = None
    opening_date: date | None = None
    closing_balance: Decimal | None = None
    closing_date: date | None = None
    entry_sum: Decimal = Decimal("0.00")  # Summe der gebuchten Umsätze dieses Auszugs
    entry_count: int = 0

    @property
    def balance_ok(self) -> bool | None:
        """Anfangssaldo + Umsätze = Endsaldo? ``None``, wenn die Datei keine Salden enthält."""
        if self.opening_balance is None or self.closing_balance is None:
            return None
        return self.opening_balance + self.entry_sum == self.closing_balance

    def as_values(self) -> dict[str, Any]:
        def d(v: date | None) -> str | None:
            return v.isoformat() if v else None

        def m(v: Decimal | None) -> str | None:
            return str(v) if v is not None else None

        return {
            "account_iban": self.account_iban,
            "account_ref": self.account_ref,
            "statement_id": self.statement_id,
            "opening_balance": m(self.opening_balance),
            "opening_date": d(self.opening_date),
            "closing_balance": m(self.closing_balance),
            "closing_date": d(self.closing_date),
            "entry_sum": str(self.entry_sum),
            "entry_count": self.entry_count,
            "balance_ok": self.balance_ok,
        }


@dataclass
class ParseResult:
    format: str
    statements: list[Statement] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)  # nur CSV
    csv_delimiter: str | None = None
    csv_header_row: int | None = None
    csv_columns: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------------------------------------------------
# Gemeinsame Hilfen


def _clean(value: str | None, limit: int = 500) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split())
    return text[:limit] or None


def _money(text: str) -> Decimal:
    value = Decimal(text)
    if value != value.quantize(CENT):
        raise InvalidOperation
    return value.quantize(CENT)


def iban_or_none(value: str | None) -> str | None:
    if not value:
        return None
    v = sepa.normalize(value)
    return v if sepa.is_valid_iban(v) else None


def bic_or_none(value: str | None) -> str | None:
    if not value:
        return None
    v = sepa.normalize(value)
    return v if _BIC.fullmatch(v) else None


def normalize_purpose(value: str | None) -> str:
    """Für Fingerabdrücke: Kleinschreibung, nur Buchstaben und Ziffern (Zeilenumbrüche der Banken egal)."""
    text = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(ch for ch in text if ch.isalnum())


def fingerprint(entry: Entry) -> str | None:
    """Fingerabdruck aus Buchungstag, Betrag, Gegen-IBAN und normalisiertem Verwendungszweck (V-F-05)."""
    if entry.booking_date is None or entry.amount is None:
        return None
    raw = "|".join(
        (entry.booking_date.isoformat(), str(entry.amount), entry.counterparty_iban or "",
         normalize_purpose(entry.purpose))
    )  # fmt: skip
    return hashlib.sha256(raw.encode()).hexdigest()


def loose_key(entry: Entry) -> str | None:
    """Grober Schlüssel (Tag und Betrag) für vermutliche Dubletten über Formatgrenzen hinweg: CAMT, MT940 und CSV
    derselben Bank liefern Gegenseite und Verwendungszweck nicht immer gleich."""
    if entry.booking_date is None or entry.amount is None:
        return None
    return f"{entry.booking_date.isoformat()}|{entry.amount}"


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def detect_format(data: bytes) -> str:
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if head.startswith(b"<"):
        return "camt"
    text = head.decode("latin-1")
    if re.search(r"(^|\n|\{4:\r?\n?):20:", text) and (":25:" in text or ":60" in text):
        return "mt940"
    return "csv"


def parse(data: bytes, *, own_iban: str | None = None, csv_mapping: dict[str, Any] | None = None) -> ParseResult:
    """Datei lesen; Format wird am Inhalt erkannt. ``own_iban`` hilft bei CAMT, die Gegenseite zu bestimmen."""
    if not data:
        raise StatementFormatError("Die Datei ist leer.")
    if len(data) > MAX_FILE_BYTES:
        raise StatementFormatError(f"Die Datei ist größer als {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    kind = detect_format(data)
    if kind == "zip":
        result = _parse_zip(data, own_iban)
    elif kind == "camt":
        result = parse_camt(data, own_iban)
    elif kind == "mt940":
        result = parse_mt940(data)
    else:
        result = parse_csv(data, csv_mapping or {})
    if len(result.entries) > MAX_ENTRIES:
        raise StatementFormatError(f"Die Datei enthält mehr als {MAX_ENTRIES} Umsätze; bitte aufteilen.")
    return result


# ---------------------------------------------------------------------------------------------------------------------
# CAMT (ISO 20022), namensraumunabhängig für alle Versionen


def _ln(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _kids(el: Element | None, name: str) -> list[Element]:
    return [c for c in el if _ln(c.tag) == name] if el is not None else []


def _kid(el: Element | None, *path: str) -> Element | None:
    for name in path:
        found = _kids(el, name)
        if not found:
            return None
        el = found[0]
    return el


def _txt(el: Element | None, *path: str) -> str | None:
    found = _kid(el, *path)
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def _camt_date(el: Element | None) -> date | None:
    raw = _txt(el, "Dt") or _txt(el, "DtTm")
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _camt_amount(el: Element | None) -> tuple[Decimal | None, str | None]:
    if el is None or el.text is None:
        return None, None
    try:
        return _money(el.text.strip()), el.get("Ccy")
    except (InvalidOperation, ValueError):
        return None, el.get("Ccy")


def _party_name(party: Element | None) -> str | None:
    return _txt(party, "Nm") or _txt(party, "Pty", "Nm")


def _account_iban(acct: Element | None) -> str | None:
    return _txt(acct, "Id", "IBAN")


def _agent_bic(agent: Element | None) -> str | None:
    return _txt(agent, "FinInstnId", "BIC") or _txt(agent, "FinInstnId", "BICFI")


def _load_xml(data: bytes) -> Element:
    try:
        return SafeET.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except DefusedXmlException:
        raise StatementFormatError(
            "Die XML-Datei enthält eine DTD oder Entitäten und wird aus Sicherheitsgründen nicht gelesen."
        ) from None
    except ParseError as exc:
        raise StatementFormatError(f"Die XML-Datei ist nicht wohlgeformt ({exc}).") from None


def parse_camt(data: bytes, own_iban: str | None = None) -> ParseResult:
    root = _load_xml(data)
    body = next((c for c in root if _ln(c.tag) in _CAMT_ROOTS), None) if _ln(root.tag) == "Document" else None
    if body is None:
        raise StatementFormatError(
            "Die XML-Datei ist kein Kontoauszug im CAMT-Format (erwartet camt.052, camt.053 oder camt.054)."
        )
    fmt, container = _CAMT_ROOTS[_ln(body.tag)]
    result = ParseResult(format=fmt)
    _camt_into(result, body, container, own_iban)
    return result


def _camt_into(result: ParseResult, body: Element, container: str, own_iban: str | None) -> None:
    for stmt_el in _kids(body, container):
        stmt = Statement(
            account_iban=iban_or_none(_account_iban(_kid(stmt_el, "Acct")))
            or _clean(_account_iban(_kid(stmt_el, "Acct"))),
            account_ref=_txt(stmt_el, "Acct", "Id", "Othr", "Id"),
            statement_id=_txt(stmt_el, "Id"),
        )
        for bal in _kids(stmt_el, "Bal"):
            code = _txt(bal, "Tp", "CdOrPrtry", "Cd")
            amount, _ = _camt_amount(_kid(bal, "Amt"))
            if amount is None:
                continue
            if _txt(bal, "CdtDbtInd") == "DBIT":
                amount = -amount
            day = _camt_date(_kid(bal, "Dt"))
            if code == "OPBD" or (code == "PRCD" and stmt.opening_balance is None):
                stmt.opening_balance, stmt.opening_date = amount, day
            elif code == "CLBD":
                stmt.closing_balance, stmt.closing_date = amount, day
        iban = stmt.account_iban or own_iban
        for ntry in _kids(stmt_el, "Ntry"):
            for entry in _camt_entries(ntry, iban, len(result.entries)):
                result.entries.append(entry)
                if not entry.pending and entry.amount is not None and not entry.errors:
                    stmt.entry_sum += entry.amount
                    stmt.entry_count += 1
        result.statements.append(stmt)


def _status(ntry: Element) -> str | None:
    sts = _kid(ntry, "Sts")
    if sts is None:
        return None
    return _txt(sts, "Cd") or (sts.text or "").strip() or None


def _camt_entries(ntry: Element, own_iban: str | None, offset: int) -> Iterable[Entry]:
    amount, ccy = _camt_amount(_kid(ntry, "Amt"))
    sign = -1 if _txt(ntry, "CdtDbtInd") == "DBIT" else 1
    status = _status(ntry)
    base = {
        "booking_date": _camt_date(_kid(ntry, "BookgDt")),
        "value_date": _camt_date(_kid(ntry, "ValDt")),
        "currency": ccy or "EUR",
        "booking_text": _clean(_txt(ntry, "AddtlNtryInf"), 140),
        "pending": status not in (None, "BOOK"),
        "reversal": (_txt(ntry, "RvslInd") or "").lower() == "true",
    }
    account_ref = _txt(ntry, "AcctSvcrRef")
    txs = [tx for dtls in _kids(ntry, "NtryDtls") for tx in _kids(dtls, "TxDtls")]
    tx_amounts = [_camt_amount(_kid(tx, "AmtDtls", "TxAmt", "Amt") or _kid(tx, "Amt"))[0] for tx in txs]
    split = (
        len(txs) > 1
        and amount is not None
        and all(a is not None for a in tx_amounts)
        and sum(a for a in tx_amounts if a is not None) == amount
    )
    if split:
        for i, (tx, tx_amount) in enumerate(zip(txs, tx_amounts, strict=True), start=1):
            assert tx_amount is not None
            entry = Entry(position=offset + i, amount=sign * tx_amount, **base)  # type: ignore[arg-type]
            _fill_from_tx(entry, tx, own_iban)
            entry.bank_reference = _clean(_txt(tx, "Refs", "AcctSvcrRef"), 140) or (
                f"{account_ref}/{i}" if account_ref else None
            )
            _check_entry(entry)
            yield entry
        return
    entry = Entry(position=offset + 1, amount=None if amount is None else sign * amount, **base)  # type: ignore[arg-type]
    if amount is None:
        entry.errors.append("Betrag fehlt oder ist ungültig.")
    if len(txs) == 1:
        _fill_from_tx(entry, txs[0], own_iban)
    elif txs:
        purposes = [" ".join(_ustrd(tx)) for tx in txs]
        entry.purpose = _clean(" | ".join(p for p in purposes if p))
    entry.bank_reference = _clean(account_ref, 140) or (
        _clean(_txt(txs[0], "Refs", "AcctSvcrRef"), 140) if len(txs) == 1 else None
    )
    if not entry.purpose:
        entry.purpose = entry.booking_text
    _check_entry(entry)
    yield entry


def _ustrd(tx: Element) -> list[str]:
    rmt = _kid(tx, "RmtInf")
    lines = [(u.text or "").strip() for u in _kids(rmt, "Ustrd")]
    if not any(lines):
        ref = _txt(rmt, "Strd", "CdtrRefInf", "Ref")
        lines = [ref] if ref else []
    return [line for line in lines if line]


def _fill_from_tx(entry: Entry, tx: Element, own_iban: str | None) -> None:
    parties = _kid(tx, "RltdPties")
    agents = _kid(tx, "RltdAgts")
    dbtr_iban = _account_iban(_kid(parties, "DbtrAcct"))
    cdtr_iban = _account_iban(_kid(parties, "CdtrAcct"))
    own = sepa.normalize(own_iban) if own_iban else None
    if own and dbtr_iban and sepa.normalize(dbtr_iban) == own:
        use_debtor = False
    elif own and cdtr_iban and sepa.normalize(cdtr_iban) == own:
        use_debtor = True
    else:
        use_debtor = (entry.amount or 0) > 0
    if use_debtor:
        name = _party_name(_kid(parties, "Dbtr")) or _party_name(_kid(parties, "UltmtDbtr"))
        iban, bic = dbtr_iban, _agent_bic(_kid(agents, "DbtrAgt"))
    else:
        name = _party_name(_kid(parties, "Cdtr")) or _party_name(_kid(parties, "UltmtCdtr"))
        iban, bic = cdtr_iban, _agent_bic(_kid(agents, "CdtrAgt"))
    entry.counterparty_name = _clean(name, 140)
    entry.counterparty_iban = iban_or_none(iban)
    entry.counterparty_bic = bic_or_none(bic)
    purpose = " ".join(_ustrd(tx))
    entry.purpose = _clean(purpose) or _clean(_txt(tx, "AddtlTxInf"))
    e2e = _txt(tx, "Refs", "EndToEndId")
    entry.end_to_end_id = _clean(e2e, 140) if e2e and e2e.upper() != "NOTPROVIDED" else None
    entry.mandate_reference = _clean(_txt(tx, "Refs", "MndtId"), 140)


def _check_entry(entry: Entry) -> None:
    if entry.booking_date is None:
        entry.errors.append("Buchungstag fehlt oder ist ungültig.")
    if entry.amount is not None and entry.amount == 0:
        entry.errors.append("Betrag 0,00 wird nicht übernommen.")
    if entry.currency != "EUR":
        entry.errors.append(f"Währung {entry.currency} wird nicht unterstützt (nur EUR).")


def _parse_zip(data: bytes, own_iban: str | None) -> ParseResult:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise StatementFormatError("Die ZIP-Datei ist beschädigt.") from None
    members = [i for i in zf.infolist() if not i.is_dir()]
    if len(members) > MAX_ZIP_MEMBERS:
        raise StatementFormatError(f"Die ZIP-Datei enthält mehr als {MAX_ZIP_MEMBERS} Dateien.")
    xml_members = sorted((i for i in members if i.filename.lower().endswith(".xml")), key=lambda i: i.filename)
    if not xml_members:
        raise StatementFormatError("Die ZIP-Datei enthält keine CAMT-Datei (.xml).")
    total = 0
    result: ParseResult | None = None
    for info in xml_members:
        if info.flag_bits & 0x1:
            raise StatementFormatError("Verschlüsselte ZIP-Dateien werden nicht unterstützt.")
        total += info.file_size
        if total > MAX_ZIP_TOTAL or info.file_size > MAX_FILE_BYTES:
            raise StatementFormatError("Der Inhalt der ZIP-Datei ist zu groß.")
        with zf.open(info) as fh:
            content = fh.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise StatementFormatError("Der Inhalt der ZIP-Datei ist zu groß.")
        part = parse_camt(content, own_iban)
        if result is None:
            result = ParseResult(format=part.format)
        elif part.format != result.format:
            raise StatementFormatError("Die ZIP-Datei mischt verschiedene CAMT-Arten.")
        offset = len(result.entries)
        for e in part.entries:
            e.position += offset
        result.entries.extend(part.entries)
        result.statements.extend(part.statements)
        if len(result.entries) > MAX_ENTRIES:
            raise StatementFormatError(f"Die Datei enthält mehr als {MAX_ENTRIES} Umsätze; bitte aufteilen.")
    assert result is not None
    return result


# ---------------------------------------------------------------------------------------------------------------------
# MT940 (SWIFT, deutsche Belegung von Feld 86 nach DFÜ-Abkommen)

_FIELD = re.compile(r"^:(\d{2}[A-Z]?):(.*)$")
_BAL = re.compile(r"^([CD])(\d{6})([A-Z]{3})(\d+,\d{0,2})$")
_F61 = re.compile(
    r"^(?P<vd>\d{6})(?P<bd>\d{4})?(?P<mark>RC|RD|C|D)(?P<fund>[A-Z])?(?P<amt>\d+,\d{0,2})"
    r"(?P<type>[NFS][A-Z0-9]{3})(?P<cref>.*?)(?://(?P<bref>.*))?$"
)
_SEPA_TAGS = ("EREF", "KREF", "MREF", "CRED", "DEBT", "COAM", "OAMT", "SVWZ", "ABWA", "ABWE", "IBAN", "BIC")
_SEPA_SPLIT = re.compile(r"(" + "|".join(_SEPA_TAGS) + r")\+")


def _yymmdd(raw: str) -> date:
    return date(2000 + int(raw[:2]), int(raw[2:4]), int(raw[4:6]))


def _mt_amount(raw: str) -> Decimal:
    whole, _, frac = raw.partition(",")
    return _money(f"{whole}.{(frac or '0')}")


def _statements_mt940(text: str) -> list[list[tuple[str, str]]]:
    if "{4:" in text:  # SWIFT-Umschlag entfernen
        blocks = re.findall(r"\{4:(.*?)-\}", text, flags=re.S)
        text = "\n".join(blocks) if blocks else text
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    statements: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    for line in text.split("\n"):
        if line.strip() == "-" or line.startswith("-}"):
            if current:
                statements.append(current)
            current = []
            continue
        m = _FIELD.match(line)
        if m:
            if m.group(1) == "20" and current and any(t == "61" or t.startswith("62") for t, _ in current):
                statements.append(current)
                current = []
            current.append((m.group(1), m.group(2)))
        elif current and line.strip():
            tag, value = current[-1]
            current[-1] = (tag, value + "\n" + line)
    if current:
        statements.append(current)
    return [s for s in statements if any(t == "20" for t, _ in s)]


def _mt_balance(raw: str) -> tuple[Decimal, date, str] | None:
    m = _BAL.match(raw.strip().replace("\n", ""))
    if not m:
        return None
    value = _mt_amount(m.group(4))
    return (-value if m.group(1) == "D" else value), _yymmdd(m.group(2)), m.group(3)


def _parse_86(entry: Entry, raw: str) -> None:
    text = raw.replace("\n", "")
    if len(text) > 4 and text[:3].isdigit() and not text[3].isalnum():
        sep = text[3]
        parts = re.split(re.escape(sep) + r"(\d{2})", text[3:])
        fields: dict[str, str] = {}
        for key, value in zip(parts[1::2], parts[2::2], strict=False):
            fields[key] = fields.get(key, "") + value
        purpose = "".join(fields.get(f"{n:02d}", "") for n in [*range(20, 30), *range(60, 64)])
        entry.booking_text = _clean(fields.get("00"), 140)
        entry.counterparty_name = _clean(fields.get("32", "") + fields.get("33", ""), 140)
        entry.counterparty_iban = iban_or_none(fields.get("31"))
        entry.counterparty_bic = bic_or_none(fields.get("30"))
    else:
        purpose = " ".join(raw.split())
    pieces = _SEPA_SPLIT.split(purpose)
    if len(pieces) > 1:
        tags = {tag: value.strip() for tag, value in zip(pieces[1::2], pieces[2::2], strict=False)}
        lead = pieces[0].strip()
        entry.purpose = _clean(tags.get("SVWZ") or lead or purpose)
        eref = tags.get("EREF")
        entry.end_to_end_id = _clean(eref, 140) if eref and eref.upper() != "NOTPROVIDED" else None
        entry.mandate_reference = _clean(tags.get("MREF"), 140)
        if not entry.counterparty_iban:
            entry.counterparty_iban = iban_or_none(tags.get("IBAN"))
    else:
        entry.purpose = _clean(purpose)
    if not entry.purpose:
        entry.purpose = entry.booking_text


def parse_mt940(data: bytes) -> ParseResult:
    text = _decode(data)
    if ":34F:" in text:
        raise StatementFormatError("MT942 (Vormerkposten) wird nicht unterstützt; bitte MT940 oder CAMT.053 verwenden.")
    blocks = _statements_mt940(text)
    if not blocks:
        raise StatementFormatError("Die Datei enthält keinen MT940-Auszug (Feld :20: fehlt).")
    result = ParseResult(format="mt940")
    for block in blocks:
        stmt = Statement()
        last: Entry | None = None
        for tag, value in block:
            if tag == "25":
                raw = value.strip().replace("\n", "")
                stmt.account_ref = raw
                stmt.account_iban = iban_or_none(re.sub(r"[A-Z]{3}$", "", raw)) or iban_or_none(raw)
            elif tag == "28C":
                stmt.statement_id = value.strip()
            elif tag in ("60F", "60M"):
                bal = _mt_balance(value)
                if bal:
                    stmt.opening_balance, stmt.opening_date = bal[0], bal[1]
                    if bal[2] != "EUR":
                        result.warnings.append(f"Auszug in Währung {bal[2]}; nur EUR wird übernommen.")
            elif tag in ("62F", "62M"):
                bal = _mt_balance(value)
                if bal:
                    stmt.closing_balance, stmt.closing_date = bal[0], bal[1]
            elif tag == "61":
                last = _mt_entry(value, len(result.entries) + 1)
                result.entries.append(last)
            elif tag == "86" and last is not None:
                _parse_86(last, value)
        for e in result.entries[len(result.entries) - sum(1 for t, _ in block if t == "61") :]:
            _check_entry(e)
            if e.amount is not None and not e.errors:
                stmt.entry_sum += e.amount
                stmt.entry_count += 1
        result.statements.append(stmt)
    return result


def _mt_entry(raw: str, position: int) -> Entry:
    first = raw.split("\n", 1)[0].strip()
    entry = Entry(position=position)
    m = _F61.match(first)
    if not m:
        entry.errors.append("Umsatzzeile (:61:) ist nicht lesbar.")
        return entry
    try:
        value_date = _yymmdd(m.group("vd"))
        entry.value_date = value_date
        bd = m.group("bd")
        if bd:
            month, day = int(bd[:2]), int(bd[2:])
            year = value_date.year
            if month == 12 and value_date.month == 1:
                year -= 1
            elif month == 1 and value_date.month == 12:
                year += 1
            entry.booking_date = date(year, month, day)
        else:
            entry.booking_date = value_date
    except ValueError:
        entry.errors.append("Datum in der Umsatzzeile ist ungültig.")
    try:
        amount = _mt_amount(m.group("amt"))
        entry.amount = -amount if m.group("mark") in ("D", "RC") else amount
        entry.reversal = m.group("mark") in ("RC", "RD")
    except InvalidOperation:
        entry.errors.append("Betrag in der Umsatzzeile ist ungültig.")
    return entry


# ---------------------------------------------------------------------------------------------------------------------
# CSV mit Spaltenzuordnung (bankabhängige Profile)

CSV_FIELDS = (
    "booking_date", "value_date", "amount", "debit", "credit", "dc_indicator", "currency", "counterparty_name",
    "counterparty_iban", "counterparty_bic", "purpose", "purpose2", "booking_text", "reference", "end_to_end_id",
    "mandate_reference", "status", "own_iban",
)  # fmt: skip
CSV_FIELD_LABELS = {
    "booking_date": "Buchungstag",
    "value_date": "Wertstellung",
    "amount": "Betrag (mit Vorzeichen)",
    "debit": "Betrag Soll (Ausgang)",
    "credit": "Betrag Haben (Eingang)",
    "dc_indicator": "Kennzeichen Soll/Haben",
    "currency": "Währung",
    "counterparty_name": "Name der Gegenseite",
    "counterparty_iban": "IBAN der Gegenseite",
    "counterparty_bic": "BIC der Gegenseite",
    "purpose": "Verwendungszweck",
    "purpose2": "Verwendungszweck (Fortsetzung)",
    "booking_text": "Buchungstext",
    "reference": "Bankreferenz (eindeutig je Umsatz)",
    "end_to_end_id": "Ende-zu-Ende-Referenz",
    "mandate_reference": "Mandatsreferenz",
    "status": "Status (gebucht/vorgemerkt)",
    "own_iban": "IBAN des eigenen Kontos",
}
_SYNONYMS = {
    "booking_date": ("buchungstag", "buchungsdatum", "buchung", "datum"),
    "value_date": ("valutadatum", "valuta", "wertstellung", "wertstellungsdatum", "wertstellungstag"),
    "amount": ("betrag", "betrageur", "betragineur", "umsatz", "umsatzineur"),
    "currency": ("waehrung", "wahrung", "wahrg", "whrung"),
    "counterparty_name": (
        "beguenstigterzahlungspflichtiger",
        "namezahlungsbeteiligter",
        "zahlungsbeteiligter",
        "empfaengerzahlungspflichtiger",
        "auftraggeberempfaenger",
        "auftraggeberbeguenstigter",
        "gegenseite",
        "name",
    ),  # fmt: skip
    "counterparty_iban": ("kontonummeriban", "ibanzahlungsbeteiligter", "iban", "ibangegenkonto", "gegenkontoiban"),
    "counterparty_bic": ("bicswiftcode", "biczahlungsbeteiligter", "bicswiftcodezahlungsbeteiligter", "bic"),
    "purpose": ("verwendungszweck", "verwendungszweck1", "vwz"),
    "purpose2": ("verwendungszweck2",),
    "booking_text": ("buchungstext", "umsatzart", "vorgang"),
    "end_to_end_id": ("kundenreferenzendtoend", "endtoendreferenz", "endezuendereferenz"),
    "mandate_reference": ("mandatsreferenz",),
    "status": ("info", "status", "buchungsstatus"),
    "dc_indicator": ("sollhaben",),
    "own_iban": ("auftragskonto", "ibanauftragskonto"),
}
DEFAULT_PENDING = ("vorgemerkt", "vormerkung", "nicht gebucht", "pending")
DATE_FORMATS = ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y")


def _norm_header(value: str) -> str:
    text = value.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return "".join(ch for ch in text if ch.isalnum())


def _sniff(text: str) -> str:
    first = next((line for line in text.splitlines() if line.strip()), "")
    counts = {d: first.count(d) for d in (";", "\t", ",")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] else ";"


def read_csv_rows(data: bytes, delimiter: str | None = None) -> tuple[list[list[str]], str]:
    text = _decode(data)
    sep = delimiter or _sniff(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=sep, quotechar='"')
    rows: list[list[str]] = []
    try:
        for row in reader:
            rows.append(row)
            if len(rows) > MAX_ENTRIES + 50:
                raise StatementFormatError(f"Die Datei enthält mehr als {MAX_ENTRIES} Zeilen; bitte aufteilen.")
    except csv.Error as exc:
        raise StatementFormatError(f"Die CSV-Datei ist nicht lesbar ({exc}).") from None
    return rows, sep


def guess_header_row(rows: list[list[str]]) -> int:
    known = {s for values in _SYNONYMS.values() for s in values} - {"name", "datum", "info", "status"}
    for index, row in enumerate(rows[:30]):
        if len(row) >= 3 and sum(_norm_header(c) in known for c in row) >= 2:
            return index + 1
    return 1


def suggest_mapping(headers: list[str]) -> dict[str, Any]:
    """Zuordnung anhand der Spaltennamen vorschlagen (bitte prüfen)."""
    normalized = {_norm_header(h): h for h in headers if h.strip()}
    columns: dict[str, str] = {}
    for key, names in _SYNONYMS.items():
        for name in names:
            if name in normalized and normalized[name] not in columns.values():
                columns[key] = normalized[name]
                break
    return {"columns": columns, "date_format": "auto", "decimal": ",", "pending_values": list(DEFAULT_PENDING),
            "debit_values": ["S", "Soll"]}  # fmt: skip


def _parse_date(value: str, fmt: str) -> date | None:
    value = value.strip()
    if not value:
        return None
    for f in DATE_FORMATS if fmt == "auto" else (fmt,):
        try:
            return datetime.strptime(value, f).date()  # noqa: DTZ007 – reines Datum
        except ValueError:
            continue
    return None


def parse_csv_amount(value: str, decimal: str = ",") -> Decimal | None:
    text = value.strip().replace("\u00a0", "").replace(" ", "").replace("€", "").replace("EUR", "")
    if not text:
        return None
    negative = False
    if text.endswith("-"):
        negative, text = True, text[:-1]
    elif text.endswith("+"):
        text = text[:-1]
    if decimal == ",":
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        amount = _money(text)
    except (InvalidOperation, ValueError):
        return None
    return -amount if negative else amount


def parse_csv(data: bytes, mapping: dict[str, Any]) -> ParseResult:
    rows, sep = read_csv_rows(data, mapping.get("delimiter") or None)
    header_row = int(mapping.get("header_row") or guess_header_row(rows))
    if header_row < 1 or header_row > len(rows):
        raise StatementFormatError("Die Kopfzeile liegt außerhalb der Datei.")
    headers = [h.strip() for h in rows[header_row - 1]]
    result = ParseResult(format="csv", headers=headers, csv_delimiter=sep, csv_header_row=header_row)
    given = mapping.get("columns")
    columns: dict[str, str] = dict(given) if given is not None else dict(suggest_mapping(headers)["columns"])
    result.csv_columns = dict(columns)
    index = {h: i for i, h in enumerate(headers) if h}
    missing = [c for c in columns.values() if c not in index]
    if missing:
        raise StatementFormatError("Spalten nicht in der Datei: " + ", ".join(missing))
    has_amount = "amount" in columns or ("debit" in columns or "credit" in columns)
    if "booking_date" not in columns or not has_amount:
        result.warnings.append(
            "Bitte die Spalten für Buchungstag und Betrag (oder Soll/Haben) zuordnen; bis dahin gibt es keine Vorschau."
        )
        return result
    fmt = str(mapping.get("date_format") or "auto")
    dec = "." if mapping.get("decimal") == "." else ","
    pending_values = [str(v).casefold() for v in (mapping.get("pending_values") or DEFAULT_PENDING) if str(v).strip()]
    debit_values = {str(v).casefold() for v in (mapping.get("debit_values") or ("S", "Soll"))}
    stmt = Statement()

    def cell(row: list[str], key: str) -> str:
        col = columns.get(key)
        if col is None:
            return ""
        i = index[col]
        return row[i].strip() if i < len(row) else ""

    position = 0
    for line_no, row in enumerate(rows[header_row:], start=header_row + 1):
        if not any(c.strip() for c in row):
            continue
        position += 1
        entry = Entry(position=position)
        raw_date = cell(row, "booking_date")
        entry.booking_date = _parse_date(raw_date, fmt)
        entry.value_date = _parse_date(cell(row, "value_date"), fmt)
        if "amount" in columns:
            amount = parse_csv_amount(cell(row, "amount"), dec)
        else:
            debit = parse_csv_amount(cell(row, "debit"), dec)
            credit = parse_csv_amount(cell(row, "credit"), dec)
            zero = Decimal("0.00")
            amount = None if debit is None and credit is None else abs(credit or zero) - abs(debit or zero)
        if amount is not None and "dc_indicator" in columns and cell(row, "dc_indicator").casefold() in debit_values:
            amount = -abs(amount)
        entry.amount = amount.quantize(CENT) if amount is not None else None
        entry.currency = (cell(row, "currency") or "EUR").upper()
        entry.counterparty_name = _clean(cell(row, "counterparty_name"), 140)
        raw_iban = cell(row, "counterparty_iban")
        entry.counterparty_iban = iban_or_none(raw_iban)
        entry.counterparty_bic = bic_or_none(cell(row, "counterparty_bic"))
        entry.purpose = _clean(" ".join(p for p in (cell(row, "purpose"), cell(row, "purpose2")) if p))
        entry.booking_text = _clean(cell(row, "booking_text"), 140)
        entry.bank_reference = _clean(cell(row, "reference"), 140)
        e2e = cell(row, "end_to_end_id")
        entry.end_to_end_id = _clean(e2e, 140) if e2e and e2e.upper() != "NOTPROVIDED" else None
        entry.mandate_reference = _clean(cell(row, "mandate_reference"), 140)
        status = cell(row, "status").casefold()
        entry.pending = bool(status) and any(v in status for v in pending_values)
        entry.own_iban = iban_or_none(cell(row, "own_iban"))
        if entry.booking_date is None:
            entry.errors.append(f"Zeile {line_no}: Buchungstag „{raw_date}“ ist nicht lesbar.")
        if entry.amount is None:
            entry.errors.append(f"Zeile {line_no}: Betrag ist nicht lesbar.")
        elif entry.amount == 0:
            entry.errors.append(f"Zeile {line_no}: Betrag 0,00 wird nicht übernommen.")
        if entry.currency != "EUR":
            entry.errors.append(f"Zeile {line_no}: Währung {entry.currency} wird nicht unterstützt (nur EUR).")
        if not entry.purpose:
            entry.purpose = entry.booking_text
        result.entries.append(entry)
        if not entry.pending and not entry.errors and entry.amount is not None:
            stmt.entry_sum += entry.amount
            stmt.entry_count += 1
    ibans = {e.own_iban for e in result.entries if e.own_iban}
    if len(ibans) == 1:
        stmt.account_iban = ibans.pop()
    elif len(ibans) > 1:
        raise StatementFormatError("Die CSV-Datei enthält Umsätze mehrerer eigener Konten; bitte je Konto exportieren.")
    result.statements.append(stmt)
    return result
