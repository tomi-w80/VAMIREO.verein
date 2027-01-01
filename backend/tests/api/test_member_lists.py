"""Listen aus der Mitgliederliste (Phase 0.7.4, V-M-05, G-7): Adress-, Geburtstags- und Unterschriftenliste,
Adressetiketten.

Ausschließlich erfundene Personen und Anschriften (V-X-04).
"""

import csv
import io
from datetime import UTC, date, datetime

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AuditEntry, Contact
from app.services import member_lists
from tests.conftest import login, make_role, make_user

LISTS = "/api/internal/v1/members/lists"


def _csv_rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))


def _pdf_text(content: bytes) -> str:
    return " ".join(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(content)).pages).split())


def _c(db, last: str, **values) -> Contact:  # noqa: ANN001, ANN003
    c = Contact(kind=values.pop("kind", "person"), is_member=values.pop("is_member", True), last_name=last, **values)
    db.add(c)
    db.flush()
    return c


@pytest.fixture
def people(db):  # noqa: ANN001, ANN201
    out = {
        "erika": _c(db, "Beispiel", first_name="Erika", number="10.001", street="Musterweg 1", postal_code="01234",
                    city="Teststadt", district="Probedorf", salutation="Frau", phone1="01234 5678",
                    email="erika@example.invalid", birth_date=date(1957, 2, 10), entry_date=date(2000, 1, 1)),
        "max": _c(db, "Mustermann", first_name="Max", number="10.002", street="Probeweg 2", postal_code="09876",
                  city="Beispielort", salutation="Herr", birth_date=date(1980, 2, 29), entry_date=date(2010, 1, 1)),
        "ohne": _c(db, "Ohneanschrift", first_name="Otto", number="10.003", birth_date=date(2000, 3, 5)),
        "org": _c(db, "Beispielverein Sport", kind="organization", number="10.004", street="Am Platz 3",
                  postal_code="01234", city="Teststadt"),
        "kontakt": _c(db, "Spender", first_name="Sven", is_member=False, street="Weg 4", postal_code="01234",
                      city="Teststadt"),
        "anon": _c(db, "Anonymisiert", number="10.005", anonymized_at=datetime(2026, 1, 1, tzinfo=UTC)),
    }  # fmt: skip
    db.commit()
    return out


@pytest.fixture
def exporter(db, client_factory):  # noqa: ANN001, ANN201
    make_role(db, "lists_export", ["members.read", "members.export"])
    make_user(db, "listen.export", roles=["lists_export"])
    return login(client_factory(), "listen.export")


def test_lists_need_export_right(db, people, client_factory):  # noqa: ANN001
    make_role(db, "lists_read", ["members.read"])
    make_user(db, "listen.lesen", roles=["lists_read"])
    reader = login(client_factory(), "listen.lesen")
    for kind in member_lists.KINDS:
        assert reader.client.get(f"{LISTS}/{kind}").status_code == 403


def test_address_list_csv_pdf_xlsx(db, people, exporter):  # noqa: ANN001
    r = exporter.client.get(f"{LISTS}/address", params={"format": "csv", "with_phone": True, "with_email": True})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    rows = _csv_rows(r.content)
    assert rows[0] == ["Adressliste"]
    assert ["Auswahl: Mitglieder"] in rows
    header = rows.index(["Nr.", "Name", "Anschrift", "Telefon", "E-Mail"])
    data = rows[header + 1 :]
    names = [r[1] for r in data]
    # Mitglieder ohne Kontakte ohne Mitgliedschaft, nie anonymisierte; sortiert nach Name
    assert names == ["Beispiel, Erika", "Beispielverein Sport", "Mustermann, Max", "Ohneanschrift, Otto"]
    assert data[0][2:] == ["Musterweg 1, 01234 Teststadt OT Probedorf", "01234 5678", "erika@example.invalid"]
    assert data[0][0].lstrip("'") == "10.001"
    pdf = exporter.client.get(f"{LISTS}/address", params={"sort": "postal_code"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    text = _pdf_text(pdf.content)
    assert "Adressliste" in text and "Sortiert nach Postleitzahl" in text and "4 Einträge" in text
    assert "Telefon" not in text  # ohne Wahl keine Telefonspalte
    x = exporter.client.get(f"{LISTS}/address", params={"format": "xlsx"})
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    # Filter der Mitgliederliste gilt: Suche
    q = _csv_rows(exporter.client.get(f"{LISTS}/address", params={"format": "csv", "q": "Muster"}).content)
    assert ["Suche: Muster"] in q
    assert [r[1] for r in q[q.index(["Nr.", "Name", "Anschrift"]) + 1 :] if r] == ["Mustermann, Max"]
    entries = db.scalars(select(AuditEntry).where(AuditEntry.action == "members.list_exported")).all()
    assert len(entries) == 4
    assert entries[0].details["list"] == "address" and entries[0].details["count"] == 4


def test_address_list_rejects_unknown_options(db, people, exporter):  # noqa: ANN001
    assert exporter.client.get(f"{LISTS}/address", params={"sort": "birth_date"}).status_code == 400
    assert exporter.client.get(f"{LISTS}/address", params={"format": "docx"}).status_code == 400
    assert exporter.client.get(f"{LISTS}/labels", params={"format": "csv"}).status_code == 400
    assert exporter.client.get(f"{LISTS}/unbekannt").status_code == 400


def test_birthday_list_range_leap_day_and_round(db, people, exporter):  # noqa: ANN001
    p = {"format": "csv", "date_from": "2027-02-01", "date_to": "2027-03-31"}
    rows = _csv_rows(exporter.client.get(f"{LISTS}/birthdays", params=p).content)
    assert ["Geburtstage vom 01.02.2027 bis 31.03.2027"] in rows
    header = rows.index(["Geburtstag", "Tag", "Name", "Nr.", "Alter", "Runder Geburtstag"])
    data = [r for r in rows[header + 1 :] if r]
    # 29.02. im Gemeinjahr am 28.02.; 70 ist rund, 47 und 27 nicht; die Organisation hat keinen Geburtstag
    assert [(r[0], r[2], r[4], r[5]) for r in data] == [
        ("10.02.2027", "Beispiel, Erika", "70", "ja"),
        ("28.02.2027", "Mustermann, Max", "47", ""),
        ("05.03.2027", "Ohneanschrift, Otto", "27", ""),
    ]
    hidden = _csv_rows(exporter.client.get(f"{LISTS}/birthdays", params={**p, "hide_year": True}).content)
    assert ["Geburtstag", "Tag", "Name", "Nr."] in hidden
    # Zeitraum über den Jahreswechsel
    p2 = {"format": "csv", "date_from": "2027-12-01", "date_to": "2028-03-01"}
    rows2 = _csv_rows(exporter.client.get(f"{LISTS}/birthdays", params=p2).content)
    assert [r[0] for r in rows2[rows2.index(["Geburtstag", "Tag", "Name", "Nr.", "Alter", "Runder Geburtstag"]) + 1 :]
            if r] == ["10.02.2028", "29.02.2028"]  # fmt: skip
    too_long = exporter.client.get(f"{LISTS}/birthdays", params={"date_from": "2027-01-01", "date_to": "2028-01-02"})
    assert too_long.status_code == 400
    backwards = exporter.client.get(f"{LISTS}/birthdays", params={"date_from": "2027-03-01", "date_to": "2027-02-01"})
    assert backwards.status_code == 400
    pdf = exporter.client.get(f"{LISTS}/birthdays", params={**p, "format": "pdf"})
    assert pdf.status_code == 200 and "Runder Geburtstag: jedes Vielfache von 10" in _pdf_text(pdf.content)


def test_round_birthdays() -> None:
    assert [a for a in range(1, 101) if member_lists.is_round(a)] == [10, 20, 30, 40, 50, 60, 70, 75, 80, 85, 90, 95,
                                                                        100]  # fmt: skip
    assert member_lists.birthday_in(date(1980, 2, 29), 2027) == date(2027, 2, 28)
    assert member_lists.birthday_in(date(1980, 2, 29), 2028) == date(2028, 2, 29)


def test_signature_list(db, people, exporter):  # noqa: ANN001
    p = {"title": "Anwesenheitsliste Mitgliederversammlung", "subtitle": "Mitgliederversammlung am 15.03.2027"}
    pdf = exporter.client.get(f"{LISTS}/signatures", params=p)
    assert pdf.status_code == 200
    text = _pdf_text(pdf.content)
    assert "Anwesenheitsliste Mitgliederversammlung" in text and "am 15.03.2027" in text and "Unterschrift" in text
    rows = _csv_rows(exporter.client.get(f"{LISTS}/signatures", params={**p, "format": "csv"}).content)
    header = rows.index(["Lfd. Nr.", "Name", "Mitgliedsnummer", "Unterschrift"])
    assert [r[:2] for r in rows[header + 1 :] if r][:2] == [["1", "Beispiel, Erika"], ["2", "Beispielverein Sport"]]


def test_labels_skip_incomplete_addresses_and_offset(db, people, exporter):  # noqa: ANN001
    r = exporter.client.get(f"{LISTS}/labels", params={"label_format": "70x36", "skip": 2})
    assert r.status_code == 200, r.text
    text = _pdf_text(r.content)
    assert "Frau Erika Beispiel" in text and "01234 Teststadt Probedorf" in text
    assert "Beispielverein Sport" in text and "Herr Max Mustermann" in text
    assert "Ohneanschrift" not in text  # ohne vollständige Anschrift kein Etikett
    assert len(PdfReader(io.BytesIO(r.content)).pages) == 1
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "members.list_exported")).one()
    assert entry.details == {"list": "labels", "format": "pdf", "count": 3}
    assert exporter.client.get(f"{LISTS}/labels", params={"skip": 24}).status_code == 400
    assert exporter.client.get(f"{LISTS}/labels", params={"label_format": "99x99"}).status_code == 400


def test_labels_two_sheets() -> None:
    addresses = [[f"Person {i}", "Weg 1", "01234 Teststadt"] for i in range(30)]
    pdf = member_lists.labels_pdf(addresses, member_lists.LABEL_FORMATS["70x37"], 0)
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 2


# ------------------------------------------------------------------------- Mitgliederliste als PDF (0.9.2, NB-3)

MEMBERS = "/api/internal/v1/members"


def test_member_list_pdf_columns_order_sort_landscape_audit(db, people, exporter, client_factory):  # noqa: ANN001
    make_role(db, "nur_lesen", ["members.read"])
    make_user(db, "liste.lesen", roles=["nur_lesen"])
    assert login(client_factory(), "liste.lesen").client.get(f"{MEMBERS}/export.pdf").status_code == 403

    r = exporter.client.get(
        f"{MEMBERS}/export.pdf",
        params={"columns": ["city", "last_name", "number"], "sort": "number", "desc": True},
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.headers["cache-control"] == "no-store"
    reader = PdfReader(io.BytesIO(r.content))
    box = reader.pages[0].mediabox
    assert float(box.width) > float(box.height)  # A4 quer
    text = _pdf_text(r.content)
    assert "Mitgliederliste" in text and "Sortiert nach Mitgliedsnummer (absteigend)" in text
    assert "Ort Nachname/Firma Nummer" in text  # Spalten in der gewählten Reihenfolge
    assert text.index("10.004") < text.index("10.002") < text.index("10.001")  # absteigend
    assert "Spender" not in text  # Filter „Mitglieder“ wie auf dem Bildschirm
    assert "Probedorf" not in text  # nicht gewählte Spalte (Ortsteil)

    ids = [str(people["max"].id)]
    r = exporter.client.get(f"{MEMBERS}/export.pdf", params={"scope": "all", "include_archived": True, "ids": ids})
    text = _pdf_text(r.content)
    assert "Mustermann" in text and "Beispiel " not in text and "1 Einträge" in text

    assert exporter.client.get(f"{MEMBERS}/export.pdf", params={"columns": ["iban"]}).status_code == 400
    assert exporter.client.get(f"{MEMBERS}/export.pdf", params={"sort": "x"}).status_code == 400
    details = [
        a.details
        for a in db.scalars(select(AuditEntry).where(AuditEntry.action == "members.exported"))
        if a.details.get("format") == "pdf"
    ]
    assert details[0]["columns"] == ["city", "last_name", "number"] and len(details) == 2


def test_member_list_pdf_limit(db, people, exporter, monkeypatch):  # noqa: ANN001
    monkeypatch.setattr(member_lists, "MAX_ENTRIES", 2)
    r = exporter.client.get(f"{MEMBERS}/export.pdf")
    assert r.status_code == 400 and r.json()["code"] == "too_many"
