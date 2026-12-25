"""Belegdateien: Inhaltsprüfung (Positivliste P-9) und E-Rechnungen lesen (P-11). Nur erzeugte, fiktive Dateien."""

import io
import struct
import zipfile
import zlib
from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfWriter

from app.domain import einvoice as ei
from app.domain import receipt_files as rf
from tests.unit.test_einvoice_domain import SPONSORING


def blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def tiny_png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def office(main: str, content_type: str, extra: dict[str, bytes] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "[Content_Types].xml",
            f'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Override PartName="/{main}" ContentType="{content_type}"/></Types>',
        )
        z.writestr(main, "<x/>")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
DOCM = "application/vnd.ms-word.document.macroEnabled.main+xml"


def test_detect_allowed_kinds() -> None:
    assert rf.detect(blank_pdf()) == "pdf"
    assert rf.detect(tiny_png()) == "png"
    assert rf.detect(b"\xff\xd8\xff\xe0" + b"\x00" * 20) == "jpeg"
    assert rf.detect(b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8) == "webp"
    assert rf.detect(b'<?xml version="1.0"?><rechnung>fiktiv</rechnung>') == "xml"
    assert rf.detect(office("word/document.xml", DOCX)) == "docx"
    assert rf.detect(office("xl/workbook.xml", XLSX)) == "xlsx"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "leer"),
        (b"MZ\x90\x00" + b"\x00" * 60, "Dateiart nicht erlaubt"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 40, "Alte Office-Formate"),
        (office("word/document.xml", DOCM), "Makros"),
        (office("word/document.xml", DOCX, {"word/vbaProject.bin": b"\x00"}), "Makros"),
        (office("readme.txt", "text/plain"), "nur Word"),
        (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>', "DTD"),
        (b"<nicht wohlgeformt", "nicht wohlgeformt"),
    ],
)
def test_detect_rejects(data: bytes, message: str) -> None:
    with pytest.raises(rf.DocumentFileError, match=message):
        rf.detect(data)


def test_plain_zip_rejected() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("daten.csv", "a;b")
    with pytest.raises(rf.DocumentFileError, match="ZIP-Archive nicht"):
        rf.detect(buf.getvalue())


def test_size_limit() -> None:
    with pytest.raises(rf.DocumentFileError, match="größer als 20 MB"):
        rf.detect(b"%PDF-" + b"0" * rf.MAX_FILE_BYTES)


def test_read_cii_xml() -> None:
    got = rf.read_einvoice("xml", ei.build_cii(SPONSORING))
    assert got is not None
    assert got.syntax == "cii"
    assert got.number == "RE-2027-00002"
    assert got.issue_date == date(2027, 2, 1)
    assert got.amount == Decimal("300.00")
    assert got.issuer == SPONSORING.seller.name


def test_read_ubl_xml() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cbc:ID>LF-4711</cbc:ID><cbc:IssueDate>2027-02-14</cbc:IssueDate>
 <cac:AccountingSupplierParty><cac:Party><cac:PartyLegalEntity>
  <cbc:RegistrationName>Muster Druckerei GmbH</cbc:RegistrationName>
 </cac:PartyLegalEntity></cac:Party></cac:AccountingSupplierParty>
 <cac:LegalMonetaryTotal><cbc:PayableAmount currencyID="EUR">119.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
</Invoice>"""
    got = rf.read_einvoice("xml", xml)
    assert got == rf.IncomingInvoice("ubl", "Muster Druckerei GmbH", "LF-4711", date(2027, 2, 14), Decimal("119.00"))


def test_read_zugferd_pdf_and_plain() -> None:
    from app.services.document_pdf import embed_zugferd

    hybrid = embed_zugferd(blank_pdf(), ei.build_cii(SPONSORING), SPONSORING.number, "Fiktiver Verein")
    got = rf.read_einvoice("pdf", hybrid)
    assert got is not None and got.number == "RE-2027-00002" and got.syntax == "cii"
    assert rf.read_einvoice("pdf", blank_pdf()) is None
    assert rf.read_einvoice("xml", b"<rechnung/>") is None
    assert rf.read_einvoice("png", tiny_png()) is None


def test_retain_until() -> None:
    assert rf.retain_until(date(2027, 3, 15)) == date(2035, 12, 31)
    assert rf.retain_until(date(2027, 12, 31)) == date(2035, 12, 31)
