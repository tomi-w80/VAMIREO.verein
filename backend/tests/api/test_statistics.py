"""Mitgliederstatistik, Beitrags-Soll/Ist und XLSX-Export (Phase 0.7.0, V-A-02, AA-1 bis AA-8).

Ausschließlich erfundene Personen und Beträge (V-X-04).
"""

import csv
import io
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.models import AuditEntry, BrandingAsset, Contact, ContactFunction, MemberFunction
from app.services import report_pdf, statistics
from app.services import reports as rp
from tests.api.test_billing import _assign, _type
from tests.api.test_finance import FIN, _cash, _entry, _invoice, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import _approved, _cancel, fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import login, make_role, make_user

STAT = "/api/internal/v1/statistics"
YEAR = {"date_from": "2027-01-01", "date_to": "2027-12-31"}


def _csv_rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))


def _xlsx_rows(data: bytes) -> list[list[object]]:
    ws = load_workbook(io.BytesIO(data)).active
    return [tuple(row) for row in ws.iter_rows(values_only=True)]


def _same_table(csv_data: bytes, xlsx_data: bytes) -> None:
    """CSV und XLSX enthalten dieselben Zeilen; Beträge und Zahlen sind in XLSX echte Zahlen (V-A-02)."""
    rows_csv = [r for r in _csv_rows(csv_data) if any(r)]
    rows_xlsx = [[v for v in r] for r in _xlsx_rows(xlsx_data) if any(v is not None for v in r)]
    assert len(rows_csv) == len(rows_xlsx)
    for a, b in zip(rows_csv, rows_xlsx, strict=True):
        b = [v for v in b]
        while b and b[-1] is None:
            b.pop()
        a = list(a)
        while a and a[-1] == "":
            a.pop()
        assert len(a) == len(b), (a, b)
        for x, y in zip(a, b, strict=True):
            if y is None:
                assert x == ""
            elif isinstance(y, (int, float)) and not isinstance(y, bool):
                assert Decimal(x.replace(",", ".")) == Decimal(str(y)), (x, y)
            elif isinstance(y, datetime):
                assert x == y.strftime("%d.%m.%Y")
            else:
                assert x.lstrip("'") == y, (x, y)


# ------------------------------------------------------------------------------------------ Mitgliederstatistik


def _member(db, last: str, kind: str = "person", **values) -> Contact:  # noqa: ANN001, ANN003
    c = Contact(kind=kind, is_member=values.pop("is_member", True), last_name=last, **values)
    db.add(c)
    db.flush()
    return c


@pytest.fixture
def members(db, staff):  # noqa: ANN001, ANN201, F811
    a = _member(db, "Aktiv", entry_date=date(2020, 3, 1), birth_date=date(1990, 5, 10))
    b = _member(db, "Neu", entry_date=date(2027, 2, 15), birth_date=date(2015, 1, 1))
    c = _member(db, "Ausgetreten", entry_date=date(2010, 1, 1), exit_date=date(2027, 6, 30))
    d = _member(db, "Beispielverein Sport", kind="organization", entry_date=date(2019, 1, 1))
    _member(db, "Ohne Datum")
    _member(db, "Archiviert", entry_date=date(2015, 1, 1), archived_at=datetime(2026, 1, 1, tzinfo=UTC))
    _member(db, "Kontakt", is_member=False, entry_date=date(2015, 1, 1))
    _member(db, "Künftig", entry_date=date(2028, 1, 10))
    board = MemberFunction(name="Vorstand", sort_order=1)
    honor = MemberFunction(name="Ehrenmitglied", sort_order=2)
    db.add_all([board, honor])
    db.flush()
    db.add_all(
        [
            ContactFunction(contact_id=a.id, function_id=board.id, valid_from=date(2025, 1, 1)),
            ContactFunction(contact_id=a.id, function_id=honor.id),
            ContactFunction(contact_id=d.id, function_id=honor.id, valid_to=date(2026, 12, 31)),
        ]
    )
    db.commit()
    t = _type(staff, "Normaltarif Statistik", "40.00")
    for x in (a, c):
        _assign(staff, str(x.id), t["id"], valid_from="2025-01-01", next_invoice_date="2030-01-01")
    return {"a": a, "b": b, "c": c, "d": d, "type": t}


def test_member_statistics_counts_and_previous_year(db, members, staff):  # noqa: ANN001, F811
    r = staff.client.get(f"{STAT}/members", params={**YEAR, "compare": True})
    assert r.status_code == 200, r.text
    st = r.json()
    assert (st["active"], st["entries"], st["exits"], st["future"], st["without_entry"]) == (3, 1, 1, 1, 1)
    assert (st["previous_active"], st["previous_entries"], st["previous_exits"]) == (3, 0, 0)
    assert (st["previous_from"], st["previous_to"]) == ("2026-01-01", "2026-12-31")
    kinds = {x["key"]: (x["value"], x["previous"]) for x in st["by_kind"]}
    assert kinds == {"person": (2, 2), "organization": (1, 1)}
    ages = {x["key"]: (x["value"], x["previous"]) for x in st["by_age"]}
    assert ages == {"u18": (1, 0), "30_49": (1, 1), "no_birth_date": (0, 1), "organization": (1, 1)}
    contrib = {x["label"]: (x["value"], x["previous"]) for x in st["by_contribution"]}
    assert contrib == {"Normaltarif Statistik": (1, 2), "ohne Beitrag": (2, 1)}
    funcs = {x["label"]: (x["value"], x["previous"]) for x in st["by_function"]}
    # Mehrfachzählung: Mitglied „Aktiv“ ist Vorstand und Ehrenmitglied; die Funktion von D endete 2026
    assert funcs == {"Vorstand": (1, 1), "Ehrenmitglied": (1, 2), "ohne Funktion": (2, 1)}
    months = {m["month"]: (m["active"], m["entries"], m["exits"]) for m in st["months"]}
    assert len(months) == 12
    assert months["2027-01-01"] == (3, 0, 0)
    assert months["2027-02-01"] == (4, 1, 0)
    assert months["2027-06-01"] == (4, 0, 1)  # Austritt am 30.06.: am Monatsende noch aktiv
    assert months["2027-07-01"] == (3, 0, 0)


def test_member_statistics_rights_and_downloads(db, members, client_factory):  # noqa: ANN001
    make_role(db, "stat_read", ["members.read"])
    make_role(db, "stat_export", ["members.read", "members.export"])
    make_user(db, "stat.lesen", roles=["stat_read"])
    make_user(db, "stat.export", roles=["stat_export"])
    make_user(db, "stat.fremd", roles=["accounting"])
    reader, exporter = login(client_factory(), "stat.lesen"), login(client_factory(), "stat.export")
    other = login(client_factory(), "stat.fremd")
    assert other.client.get(f"{STAT}/members", params=YEAR).status_code == 403
    assert reader.client.get(f"{STAT}/members", params=YEAR).status_code == 200
    assert reader.client.get(f"{STAT}/members/export", params={**YEAR, "format": "csv"}).status_code == 403
    files = {}
    for fmt in ("pdf", "csv", "xlsx"):
        r = exporter.client.get(f"{STAT}/members/export", params={**YEAR, "format": fmt, "compare": True})
        assert r.status_code == 200, r.text
        assert r.headers["cache-control"] == "no-store"
        files[fmt] = r.content
    assert files["pdf"].startswith(b"%PDF")
    assert (
        "spreadsheetml"
        in exporter.client.get(f"{STAT}/members/export", params={**YEAR, "format": "xlsx"}).headers["content-type"]
    )
    _same_table(files["csv"], files["xlsx"])
    rows = _csv_rows(files["csv"])
    assert rows[0] == ["Mitgliederstatistik"]
    assert ["Übersicht", "Aktive Mitglieder am Stichtag", "3", "3"] in rows
    entries = [e for e in db.query(AuditEntry).filter(AuditEntry.action == "reports.exported")]
    assert {e.details["report"] for e in entries} == {"member_statistics"}
    assert {e.details["format"] for e in entries} == {"pdf", "csv", "xlsx"}


def test_member_statistics_range_limits(members, staff):  # noqa: ANN001, F811
    r = staff.client.get(f"{STAT}/members", params={"date_from": "2027-12-31", "date_to": "2027-01-01"})
    assert r.status_code == 400
    r = staff.client.get(f"{STAT}/members", params={"date_from": "2010-01-01", "date_to": "2027-01-01"})
    assert r.status_code == 400


def test_previous_year_of_leap_day():
    assert statistics.prev_year(date(2028, 2, 29)) == date(2027, 2, 28)


# ---------------------------------------------------------------------------------------------- Beitrags-Soll/Ist


@pytest.fixture
def invoices(db, staff, treasurer, today):  # noqa: ANN001, ANN201, F811
    a, b, c = (_invoice(db, staff, n) for n in ("Teilzahler", "Erlass", "Offen"))
    kasse = _cash(treasurer)
    tx = _entry(treasurer, kasse, "25.00").json()
    r = treasurer.client.post(
        f"{FIN}/allocations", json={"transaction_id": tx["id"], "invoice_id": a["id"], "amount": "25.00"}
    )
    assert r.status_code == 201, r.text
    r = treasurer.client.post(
        f"{FIN}/settlements",
        json={
            "invoice_id": b["id"],
            "kind": "waiver",
            "amount": "40.00",
            "settled_on": "2027-03-01",
            "reason": "Härte",
        },
    )
    assert r.status_code == 201, r.text
    d = _invoice(db, staff, "Storno")
    assert _cancel(staff, d).status_code == 200
    _approved(staff, "Entwurf")
    return {"a": a, "b": b, "c": c}


def test_contribution_status_sums(invoices, treasurer):  # noqa: ANN001, F811
    r = treasurer.client.get(f"{STAT}/contributions", params={**YEAR, "compare": True})
    assert r.status_code == 200, r.text
    cs = r.json()
    t = cs["total"]
    assert (t["count"], t["target"], t["paid"], t["waived"], t["written_off"], t["open"]) == (
        3,
        "120.00",
        "25.00",
        "40.00",
        "0.00",
        "55.00",
    )
    assert t["base"] == "120.00" and t["additional"] == "0.00"
    assert (cs["pending_count"], cs["pending_sum"], cs["cancelled_count"], cs["cancelled_sum"]) == (
        1,
        "40.00",
        1,
        "40.00",
    )
    assert len(cs["by_type"]) == 3 and cs["previous_total"]["target"] == "0.00"
    january = next(m for m in cs["by_month"] if m["key"] == "2027-01")
    assert january["current"]["target"] == "120.00"
    # Filter auf einen Beitrag
    types = treasurer.client.get(f"{STAT}/contribution-types").json()
    one = next(x for x in types if x["name"] == "Normaltarif Teilzahler")
    r = treasurer.client.get(f"{STAT}/contributions", params={**YEAR, "contribution_type_id": one["id"]})
    assert r.json()["total"]["open"] == "15.00"
    bad = treasurer.client.get(
        f"{STAT}/contributions", params={**YEAR, "contribution_type_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert bad.status_code == 400


def test_contribution_status_rights_and_downloads(db, invoices, treasurer, client_factory):  # noqa: ANN001, F811
    assert treasurer.client.get(f"{STAT}/contributions/export", params={**YEAR, "format": "csv"}).status_code == 403
    make_user(db, "pruef.stat", roles=["cash_audit"])
    make_user(db, "mitglied.stat", roles=["member_management"])
    auditor = login(client_factory(), "pruef.stat")
    assert login(client_factory(), "mitglied.stat").client.get(f"{STAT}/contributions", params=YEAR).status_code == 403
    files = {}
    for fmt in ("pdf", "csv", "xlsx"):
        r = auditor.client.get(f"{STAT}/contributions/export", params={**YEAR, "format": fmt, "compare": True})
        assert r.status_code == 200, r.text
        files[fmt] = r.content
    assert files["pdf"].startswith(b"%PDF")
    _same_table(files["csv"], files["xlsx"])
    rows = _csv_rows(files["csv"])
    total = next(r for r in rows if r[:2] == ["Summe", "alle Beiträge"])
    assert total[2:11] == ["3", "120,00", "0,00", "120,00", "25,00", "40,00", "0,00", "55,00", "0,00"]
    xlsx_total = next(r for r in _xlsx_rows(files["xlsx"]) if r[:2] == ("Summe", "alle Beiträge"))
    assert xlsx_total[5] == 120 and xlsx_total[9] == 55


# ------------------------------------------------------------------------------------------------------- XLSX


def test_xlsx_cells_are_typed_and_never_formulas():
    data = rp.to_xlsx(
        ["Text", "PLZ", "Betrag", "Anzahl", "Datum"],
        [['=HYPERLINK("http://x")', "01234", "-20,50", "7", "31.12.2027"], ["@SUMME(A1)", "0", "1,00", "", "x"]],
        [["Titel"], []],
        sheet="Test/Blatt",
    )
    wb = load_workbook(io.BytesIO(data))
    ws = wb.active
    assert ws.title == "Test Blatt"
    row = list(ws[4])
    assert row[0].data_type == "s" and row[0].value.startswith("=") and row[0].quotePrefix
    assert row[1].value == "01234" and row[1].data_type == "s"
    assert row[2].value == -20.5 and row[2].number_format == "#,##0.00"
    assert row[3].value == 7
    assert row[4].value == datetime(2027, 12, 31) and row[4].number_format == "DD.MM.YYYY"
    xml = __import__("zipfile").ZipFile(io.BytesIO(data)).read("xl/worksheets/sheet1.xml")
    assert b"<f>" not in xml
    assert wb.properties.creator == "VAMIREO.verein"


def test_existing_reports_offer_xlsx(db, client_factory):  # noqa: ANN001
    make_user(db, "pruef.xlsx", roles=["cash_audit"])
    s = login(client_factory(), "pruef.xlsx")
    r = s.client.get(
        "/api/internal/v1/accounting/reports/evaluation/export",
        params={"format": "xlsx", "date_from": "2027-01-01", "date_to": "2027-12-31"},
    )
    assert r.status_code == 200, r.text
    rows = _xlsx_rows(r.content)
    assert rows[0][0] == "Auswertung"
    assert ("Kategorie", "Kosten-/Erlösart", "Verwendung", "Anzahl", "Einnahmen", "Ausgaben", "Saldo") in rows


def test_pdf_header_shows_club_logo_only_when_uploaded(db):  # noqa: ANN001
    assert report_pdf.org_header(db).logo is None
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 16
    db.add(BrandingAsset(key="logo", content_type="image/png", data=png, sha256="0" * 64, updated_at=datetime.now()))
    db.flush()
    org = report_pdf.org_header(db)
    assert org.logo and org.logo.startswith("data:image/png;base64,")
    html = report_pdf.build_html(org_name=org, title="T", subtitle_lines=[], created="x", sections=[])
    assert '<img class="logo"' in html
    plain = report_pdf.build_html(org_name="Verein", title="T", subtitle_lines=[], created="x", sections=[])
    assert "<img" not in plain
