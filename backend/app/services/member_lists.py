"""Listen aus der Mitgliederliste (Phase 0.7.4, V-M-05, Entscheidung G-7).

Adressliste, Geburtstagsliste, Unterschriftenliste (PDF, CSV, XLSX) und Adressetiketten (PDF) – jeweils aus dem
aktuellen Filter der Mitgliederliste. Anonymisierte Kontakte erscheinen nie. Gespeichert wird nichts; jeder Abruf
steht im Audit-Protokoll (Aufrufer).
"""

from __future__ import annotations

import calendar
import html
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from weasyprint import HTML
from weasyprint.urls import URLFetcher

from app.core.errors import bad_request
from app.models import Contact, HonorType, Household, HouseholdMember, MemberFunction, MemberGroup
from app.services import document_pdf, report_pdf
from app.services import members as svc
from app.services import reports as rp

KINDS = ("address", "birthdays", "signatures", "labels", "households", "honors", "jubilees")
KIND_TITLES = {
    "address": "Adressliste",
    "birthdays": "Geburtstagsliste",
    "signatures": "Unterschriftenliste",
    "labels": "Adressetiketten",
    "households": "Haushalte",
    "honors": "Ehrungen",
    "jubilees": "Jubiläumsliste",
}
FORMATS = ("pdf", "csv", "xlsx")
#: Sortierungen der Adressliste; die übrigen Listen sind fest sortiert
ADDRESS_SORTS = {"name": "Name", "postal_code": "Postleitzahl", "district": "Ortsteil", "number": "Mitgliedsnummer"}
#: Höchstzahl der Einträge je Liste – schützt vor versehentlich riesigen PDF-Dateien
MAX_ENTRIES = 5000
#: Geburtstagsliste: höchstens ein Jahr
MAX_BIRTHDAY_DAYS = 366


@dataclass(frozen=True)
class LabelFormat:
    label: str
    columns: int
    rows: int
    width_mm: float
    height_mm: float
    top_mm: float
    left_mm: float


#: DIN-A4-Etikettenbögen 3 × 8 (Breite 70 mm); die Höhe unterscheidet sich je Hersteller
LABEL_FORMATS = {
    "70x37": LabelFormat("70 × 37 mm, 3 × 8 je Bogen", 3, 8, 70, 37, 0.5, 0),
    "70x36": LabelFormat("70 × 36 mm, 3 × 8 je Bogen", 3, 8, 70, 36, 4.5, 0),
}

MONTHS = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)  # fmt: skip
STATUS_FILTER_LABELS = {"members": "Mitglieder", "contacts": "Kontakte ohne Mitgliedschaft", "all": "alle Kontakte"}
MISSING_LABELS = {
    "email": "E-Mail-Adresse",
    "address": "Anschrift",
    "birth_date": "Geburtsdatum",
    "entry_date": "Eintrittsdatum",
    "number": "Mitgliedsnummer",
}


# ---------------------------------------------------------------------------------------------------- Auswahl


def contacts_for(db: Session, f: svc.ListFilter, sort: str = "name") -> list[Contact]:
    base_sort = sort if sort in svc.SORTS else "name"
    contacts, total = svc.list_contacts(db, f, sort=base_sort, limit=MAX_ENTRIES + 1)
    if total > MAX_ENTRIES:
        raise bad_request(
            f"Die Auswahl enthält {total} Einträge; eine Liste umfasst höchstens {MAX_ENTRIES}. "
            "Bitte den Filter eingrenzen.",
            code="too_many",
        )
    out = [c for c in contacts if c.anonymized_at is None]
    if sort == "district":
        out.sort(key=lambda c: ((c.district or "\uffff").lower(), c.last_name.lower(), (c.first_name or "").lower()))
    return out


def filter_lines(db: Session, f: svc.ListFilter) -> list[str]:
    """Filter der Mitgliederliste in Worten für den Kopf von PDF und CSV."""
    lines = [f"Auswahl: {STATUS_FILTER_LABELS.get(f.scope, f.scope)}"]
    if f.ids:
        lines.append(f"Einzeln ausgewählt: {len(f.ids)} Einträge")
    if f.statuses:
        lines.append("Status: " + ", ".join(svc.STATUS_LABELS.get(s, s) for s in f.statuses))
    elif f.include_archived:
        lines.append("einschließlich archivierter Kontakte")
    if f.q:
        lines.append(f"Suche: {f.q}")
    if f.missing:
        lines.append("Fehlende Angabe: " + ", ".join(MISSING_LABELS.get(m, m) for m in f.missing))
    if f.birthday_month:
        lines.append(f"Geburtsmonat: {MONTHS[f.birthday_month - 1]}")
    if f.entry_from or f.entry_to:
        lines.append(f"Eintritt: {rp.fmt_date(f.entry_from) or '…'} bis {rp.fmt_date(f.entry_to) or '…'}")
    if f.exit_from or f.exit_to:
        lines.append(f"Austritt: {rp.fmt_date(f.exit_from) or '…'} bis {rp.fmt_date(f.exit_to) or '…'}")
    if f.function_id:
        fn = db.get(MemberFunction, f.function_id)
        lines.append(f"Funktion (heute): {fn.name if fn else '–'}")
    if f.group_id:
        grp = db.get(MemberGroup, f.group_id)
        lines.append(f"Gruppe (heute, mit Untergruppen): {grp.name if grp else '–'}")
    if f.household:
        lines.append("Haushalt: " + ("gehört einem Haushalt an" if f.household == "any" else "ohne Haushalt"))
    if f.minor_without_guardian:
        lines.append("Minderjährig ohne gesetzliche Vertretung")
    if f.honor_type_id:
        ht = db.get(HonorType, f.honor_type_id)
        lines.append(f"Ehrung erhalten: {ht.name if ht else '–'}")
    if f.active_on:
        lines.append(f"Aktiv von/bis (WISO) am {rp.fmt_date(f.active_on)}")
    return lines


# ------------------------------------------------------------------------------------------------------ Zeilen


def list_name(c: Contact) -> str:
    if c.kind != "person":
        return c.last_name
    return f"{c.last_name}, {c.first_name}" if c.first_name else c.last_name


def address_text(c: Contact) -> str:
    place = " ".join(p for p in (c.postal_code, c.city) if p)
    if c.district:
        place = f"{place} OT {c.district}" if place else f"OT {c.district}"
    return ", ".join(p for p in (c.name_addition, c.street, place) if p)


def _phone(c: Contact) -> str:
    return " / ".join(p for p in (c.phone1, c.mobile, c.phone2) if p)


def address_table(contacts: Sequence[Contact], with_phone: bool, with_email: bool) -> tuple[list[str], list[list[str]]]:
    headers = ["Nr.", "Name", "Anschrift", *(["Telefon"] if with_phone else []), *(["E-Mail"] if with_email else [])]
    rows = [
        [
            c.number or "",
            list_name(c),
            address_text(c),
            *([_phone(c)] if with_phone else []),
            *([c.email or ""] if with_email else []),
        ]
        for c in contacts
    ]
    return headers, rows


def birthday_in(birth: date, year: int) -> date:
    """Geburtstag in einem Jahr; der 29. Februar fällt in Gemeinjahren auf den 28. Februar."""
    if birth.month == 2 and birth.day == 29 and not calendar.isleap(year):
        return date(year, 2, 28)
    return birth.replace(year=year)


def is_round(age: int) -> bool:
    """Runder Geburtstag: jedes Vielfache von 10, ab 75 auch jedes Vielfache von 5."""
    return age > 0 and (age % 10 == 0 or (age >= 75 and age % 5 == 0))


@dataclass
class BirthdayRow:
    day: date
    contact: Contact
    age: int

    @property
    def round(self) -> bool:
        return is_round(self.age)


def check_birthday_range(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise bad_request("Das Ende liegt vor dem Beginn.", {"date_to": "Muss nach dem Beginn liegen"})
    if (date_to - date_from).days + 1 > MAX_BIRTHDAY_DAYS:
        raise bad_request(
            "Die Geburtstagsliste umfasst höchstens ein Jahr.", {"date_to": "Höchstens 366 Tage nach dem Beginn"}
        )


def birthday_rows(contacts: Sequence[Contact], date_from: date, date_to: date) -> list[BirthdayRow]:
    check_birthday_range(date_from, date_to)
    out: list[BirthdayRow] = []
    for c in contacts:
        if c.kind != "person" or c.birth_date is None:
            continue
        for year in range(date_from.year, date_to.year + 1):
            day = birthday_in(c.birth_date, year)
            if date_from <= day <= date_to and day > c.birth_date:
                out.append(BirthdayRow(day, c, year - c.birth_date.year))
    out.sort(key=lambda r: (r.day, r.contact.last_name.lower(), (r.contact.first_name or "").lower()))
    return out


WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def birthday_table(rows: Sequence[BirthdayRow], hide_year: bool) -> tuple[list[str], list[list[str]]]:
    headers = ["Geburtstag", "Tag", "Name", "Nr.", *([] if hide_year else ["Alter", "Runder Geburtstag"])]
    out = [
        [
            r.day.strftime("%d.%m.%Y"),
            WEEKDAYS[r.day.weekday()],
            list_name(r.contact),
            r.contact.number or "",
            *([] if hide_year else [str(r.age), "ja" if r.round else ""]),
        ]
        for r in rows
    ]
    return headers, out


def household_table(db: Session, contacts: Sequence[Contact]) -> tuple[list[str], list[list[str]], int]:
    """Haushalte, denen mindestens ein Kontakt aus dem Filter angehört, mit allen ihren Personen (0.7.5, I-2).
    Liefert Kopf, Zeilen und die Zahl der Haushalte."""
    from app.services import households as hh

    ids = [c.id for c in contacts]
    if not ids:
        return ["Haushalt", "Person", "Nr.", "Rolle", "Anschrift"], [], 0
    found = list(
        db.execute(
            select(Household)
            .join(HouseholdMember, HouseholdMember.household_id == Household.id)
            .where(HouseholdMember.contact_id.in_(ids))
            .distinct()
        ).scalars()
    )
    found.sort(key=lambda h: (h.name.lower(), h.created_at))
    rows: list[list[str]] = []
    for h in found:
        for m in hh.sorted_members(h):
            c = db.get(Contact, m.contact_id)
            if c is None:
                continue
            rows.append([h.name, list_name(c), c.number or "", hh.ROLE_LABELS[m.role], address_text(c)])
    return ["Haushalt", "Person", "Nr.", "Rolle", "Anschrift"], rows, len(found)


def signature_table(contacts: Sequence[Contact]) -> tuple[list[str], list[list[str]]]:
    headers = ["Lfd. Nr.", "Name", "Mitgliedsnummer", "Unterschrift"]
    return headers, [[str(i), list_name(c), c.number or "", ""] for i, c in enumerate(contacts, start=1)]


# ------------------------------------------------------------------------------------------------------ Dateien


def table_pdf(
    org_name: str,
    title: str,
    lines: Sequence[str],
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    strong: set[int] | None = None,
    widths: Sequence[str] = (),
    notes: Sequence[str] = (),
    tall_rows: bool = False,
    landscape: bool = False,
) -> bytes:
    table = report_pdf.Table(headers, rows, strong=strong or set(), widths=widths)
    html_text = report_pdf.build_html(
        org_name=org_name,
        title=title,
        subtitle_lines=[*lines, f"{len(rows)} Einträge"],
        created=rp.created_label(),
        sections=[report_pdf.Section(table=table, notes=notes)],
        landscape=landscape,
    )
    if tall_rows:
        # Unterschriftenliste: Platz zum Unterschreiben
        html_text = html_text.replace("</style>", "td { height: 9mm; vertical-align: middle; }</style>", 1)
    fetcher = URLFetcher(allowed_protocols=["data"], fail_on_errors=True)
    return bytes(HTML(string=html_text, url_fetcher=fetcher).write_pdf())


def table_file(
    fmt: str, title: str, lines: Sequence[str], headers: Sequence[str], rows: Sequence[Sequence[Any]]
) -> bytes:
    pre: list[list[Any]] = [[title], *[[x] for x in lines], [f"Erstellt am {rp.created_label()}"], []]
    return rp.table_file(fmt, headers, rows, pre, sheet=title[:31])


def label_address(c: Contact) -> list[str] | None:
    """Anschrift nach DIN 5008; ``None`` ohne Straße, Postleitzahl oder Ort."""
    if not (c.street and c.postal_code and c.city):
        return None
    return document_pdf.address_lines(
        {
            "kind": c.kind,
            "salutation": c.salutation,
            "title": c.title,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "name_addition": c.name_addition,
            "street": c.street,
            "postal_code": c.postal_code,
            "city": c.city,
            "district": c.district,
            "country": c.country,
        }
    )


def labels_pdf(addresses: Sequence[Sequence[str]], fmt: LabelFormat, skip: int) -> bytes:
    """Etikettenbögen ohne Kopf und Fuß; ``skip`` bereits verbrauchte Etiketten auf dem ersten Bogen."""
    per_page = fmt.columns * fmt.rows
    if not 0 <= skip < per_page:
        raise bad_request(f"Freie Etiketten am Anfang: 0 bis {per_page - 1}.", {"skip": "Unzulässiger Wert"})
    cells: list[Sequence[str] | None] = [None] * skip + list(addresses)
    pages = [cells[i : i + per_page] for i in range(0, max(len(cells), 1), per_page)]
    out = []
    for page in pages:
        page = page + [None] * (per_page - len(page))
        trs = []
        for r in range(fmt.rows):
            tds = []
            for col in range(fmt.columns):
                lines = page[r * fmt.columns + col]
                inner = "<br>".join(html.escape(x) for x in lines) if lines else ""
                tds.append(f'<td><div class="a">{inner}</div></td>')
            trs.append("<tr>" + "".join(tds) + "</tr>")
        out.append('<table class="sheet">' + "".join(trs) + "</table>")
    body = '<div class="pb"></div>'.join(out)
    css = f"""
    @page {{ size: A4; margin: {fmt.top_mm}mm 0 0 {fmt.left_mm}mm; }}
    body {{ margin: 0; font-family: "DejaVu Sans", sans-serif; font-size: 9pt; }}
    table.sheet {{ border-collapse: collapse; table-layout: fixed; }}
    td {{ width: {fmt.width_mm}mm; height: {fmt.height_mm}mm; padding: 0; vertical-align: middle; overflow: hidden; }}
    div.a {{ padding: 0 6mm 0 8mm; line-height: 1.25; max-height: {fmt.height_mm - 4}mm; overflow: hidden; }}
    div.pb {{ page-break-after: always; }}
    """
    head = f'<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><style>{css}</style></head>'
    doc = f"{head}<body>{body}</body></html>"
    fetcher = URLFetcher(allowed_protocols=["data"], fail_on_errors=True)
    return bytes(HTML(string=doc, url_fetcher=fetcher).write_pdf())


def default_birthday_range(today: date) -> tuple[date, date]:
    """Voreinstellung: der nächste Kalendermonat."""
    first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    return first, last
