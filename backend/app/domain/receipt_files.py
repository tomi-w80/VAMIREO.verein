"""Belegdateien prüfen und E-Rechnungen lesen (Phase 0.5.2, V-D-01, P-9, P-11).

- ``detect``: Dateiart aus dem **Inhalt** bestimmen (nicht aus Endung oder Browserangabe) und gegen die Positivliste
  prüfen: PDF, XML, JPEG, PNG, WebP, Word (DOCX) und Excel (XLSX). Office-Dateien nur ohne Makros; alte Formate
  (DOC, XLS) und makrofähige Varianten (DOCM, XLSM) werden abgelehnt. ZIP-Container werden nur anhand des
  Inhaltsverzeichnisses geprüft (kein Entpacken), mit Grenzen gegen Archivbomben.
- ``read_einvoice``: Aussteller, Rechnungsnummer, Datum und Betrag aus einer XRechnung bzw. ZUGFeRD lesen (UBL oder
  CII, auch eingebettet in ein PDF). Nur Vorbelegung; keine Prüfung mit dem KoSIT-Werkzeug (P-11).
"""

import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeET

MAX_FILE_BYTES = 20 * 1024 * 1024
#: Grenzen für Office-Container (Inhaltsverzeichnis, ohne Entpacken)
MAX_ZIP_ENTRIES = 5000
MAX_ZIP_UNCOMPRESSED = 200 * 1024 * 1024

MIME = {
    "pdf": "application/pdf",
    "xml": "application/xml",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
#: Arten, die im Browser als Vorschau angezeigt werden dürfen (Office-Dateien nur zum Herunterladen)
PREVIEWABLE = ("pdf", "jpeg", "png", "webp")


class DocumentFileError(ValueError):
    """Datei nicht zulässig; die Meldung ist für die Oberfläche bestimmt."""


def _office(data: bytes) -> str:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        infos = zf.infolist()
    except (zipfile.BadZipFile, ValueError, OSError):
        raise DocumentFileError("Die Datei ist kein gültiges Word- oder Excel-Dokument.") from None
    if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
        raise DocumentFileError("Die Datei ist zu groß oder enthält zu viele Teile.")
    names = {i.filename.lower() for i in infos}
    if any(n.endswith("vbaproject.bin") for n in names):
        raise DocumentFileError("Office-Dateien mit Makros sind nicht erlaubt.")
    if "[content_types].xml" not in names:
        raise DocumentFileError("Erlaubt sind nur Word- (DOCX) und Excel-Dateien (XLSX); ZIP-Archive nicht.")
    try:
        types = zf.read("[Content_Types].xml")
    except KeyError:
        types = next(zf.read(i) for i in infos if i.filename.lower() == "[content_types].xml")
    if b"macroenabled" in types.lower():
        raise DocumentFileError("Office-Dateien mit Makros (DOCM, XLSM) sind nicht erlaubt.")
    if "word/document.xml" in names:
        return "docx"
    if "xl/workbook.xml" in names:
        return "xlsx"
    raise DocumentFileError("Erlaubt sind nur Word- (DOCX) und Excel-Dateien (XLSX).")


def _xml_root(data: bytes) -> Element:
    try:
        root: Element = SafeET.fromstring(data, forbid_dtd=True)
    except Exception:  # noqa: BLE001 – jede Parserablehnung (auch DTD/Entitäten) ist eine unzulässige Datei
        raise DocumentFileError("Die XML-Datei ist nicht wohlgeformt oder enthält eine DTD.") from None
    return root


def detect(data: bytes) -> str:
    """Dateiart aus dem Inhalt; ``DocumentFileError`` bei nicht erlaubten Dateien."""
    if not data:
        raise DocumentFileError("Die Datei ist leer.")
    if len(data) > MAX_FILE_BYTES:
        raise DocumentFileError(f"Die Datei ist größer als {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    head = data[:16]
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"PK\x03\x04"):
        return _office(data)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise DocumentFileError(
            "Alte Office-Formate (DOC, XLS) und verschlüsselte Office-Dateien sind nicht erlaubt. "
            "Bitte als PDF, DOCX oder XLSX speichern."
        )
    stripped = data.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped.startswith(b"<"):
        _xml_root(data)
        return "xml"
    raise DocumentFileError("Dateiart nicht erlaubt. Erlaubt sind PDF, XML, JPEG, PNG, WebP, DOCX und XLSX.")


# ------------------------------------------------------------------------------------- E-Rechnung lesen (P-11)

_UBL = {
    "inv": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cn": "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}
_CII = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
#: Namen eingebetteter Rechnungsdateien in ZUGFeRD-/Factur-X-PDFs
_EMBEDDED = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "zugferd_invoice.xml")


@dataclass(frozen=True)
class IncomingInvoice:
    syntax: str  # "ubl" oder "cii"
    issuer: str | None
    number: str | None
    issue_date: date | None
    amount: Decimal | None


def _text(el: Element | None) -> str | None:
    if el is None or el.text is None:
        return None
    value = el.text.strip()
    return value or None


def _decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(value).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _date(value: str | None, fmt: str) -> date | None:
    if value is None:
        return None
    try:
        return datetime.strptime(value[: len(datetime(2000, 1, 1).strftime(fmt))], fmt).date()
    except ValueError:
        return None


def _ubl(root: Element) -> IncomingInvoice | None:
    ns = _UBL
    if root.tag not in (f"{{{ns['inv']}}}Invoice", f"{{{ns['cn']}}}CreditNote"):
        return None
    party = root.find("cac:AccountingSupplierParty/cac:Party", ns)
    issuer = None
    if party is not None:
        issuer = _text(party.find("cac:PartyLegalEntity/cbc:RegistrationName", ns)) or _text(
            party.find("cac:PartyName/cbc:Name", ns)
        )
    total = root.find("cac:LegalMonetaryTotal", ns)
    amount = None
    if total is not None:
        amount = _decimal(_text(total.find("cbc:PayableAmount", ns))) or _decimal(
            _text(total.find("cbc:TaxInclusiveAmount", ns))
        )
    return IncomingInvoice(
        "ubl",
        issuer,
        _text(root.find("cbc:ID", ns)),
        _date(_text(root.find("cbc:IssueDate", ns)), "%Y-%m-%d"),
        amount,
    )


def _cii(root: Element) -> IncomingInvoice | None:
    ns = _CII
    if root.tag != f"{{{ns['rsm']}}}CrossIndustryInvoice":
        return None
    trade = root.find("rsm:SupplyChainTradeTransaction", ns)
    issuer = amount = None
    if trade is not None:
        issuer = _text(trade.find("ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:Name", ns))
        summ = trade.find("ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation", ns)
        if summ is not None:
            amount = _decimal(_text(summ.find("ram:DuePayableAmount", ns))) or _decimal(
                _text(summ.find("ram:GrandTotalAmount", ns))
            )
    raw_date = _text(root.find("rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString", ns))
    return IncomingInvoice(
        "cii", issuer, _text(root.find("rsm:ExchangedDocument/ram:ID", ns)), _date(raw_date, "%Y%m%d"), amount
    )


def _from_xml(data: bytes) -> IncomingInvoice | None:
    try:
        root = _xml_root(data)
    except DocumentFileError:
        return None
    return _ubl(root) or _cii(root)


def _embedded_xml(data: bytes) -> bytes | None:
    from pypdf import PdfReader

    try:
        attachments = PdfReader(io.BytesIO(data)).attachments
    except Exception:  # noqa: BLE001 – beschädigte oder ungewöhnliche PDFs: keine Vorbelegung, Beleg bleibt gültig
        return None
    for name, contents in attachments.items():
        if name.lower() in _EMBEDDED and contents:
            return contents[0]
    return None


def read_einvoice(kind: str, data: bytes) -> IncomingInvoice | None:
    """E-Rechnung aus XML bzw. ZUGFeRD-PDF lesen; ``None``, wenn keine erkannt wird."""
    if kind == "xml":
        return _from_xml(data)
    if kind == "pdf":
        xml = _embedded_xml(data)
        return _from_xml(xml) if xml else None
    return None


def retain_until(base: date, years: int = 8) -> date:
    """Ende der Aufbewahrung: 31.12. des Jahres ``base.year + years`` (OE-15, S-6)."""
    return date(base.year + years, 12, 31)
