"""Mitglieder und Kontakte (V-M-01 bis V-M-03). Jede Aktion ist über ein members.*-Recht autorisiert."""

import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, forbidden
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import wiso_csv
from app.models import Contact, ExternalIdentity, MemberStatusHistory, User
from app.models.members import CUSTOM_FIELD_SLOTS
from app.services import audit, honors, member_export, member_lists, report_pdf
from app.services import members as svc
from app.services.reports import XLSX_MEDIA

router = APIRouter(prefix="/members", tags=["Mitglieder"])
_read = require_object_permission("members.read")
_write = require_object_permission("members.write")
_archive = require_object_permission("members.archive")
_export = require_object_permission("members.export")


# ------------------------------------------------------------------------------------------ Schemas


class ContactPersonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    is_primary: bool
    salutation: str | None
    title: str | None
    last_name: str | None
    first_name: str | None
    function: str | None
    phone1: str | None
    phone2: str | None
    fax: str | None
    mobile: str | None
    email: str | None


class ExternalIdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    source: str
    external_id: str


class MemberListItem(BaseModel):
    id: uuid.UUID
    kind: str
    is_member: bool
    number: str | None
    salutation: str | None
    title: str | None
    last_name: str
    first_name: str | None
    street: str | None
    postal_code: str | None
    city: str | None
    district: str | None
    email: str | None
    phone1: str | None
    mobile: str | None
    birth_date: date | None
    entry_date: date | None
    exit_date: date | None
    status: str


class MemberList(BaseModel):
    total: int
    items: list[MemberListItem]


class MemberDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version: int
    kind: str
    is_member: bool
    status: str
    number: str | None
    debtor_number: str | None
    art_raw: str | None
    salutation: str | None
    title: str | None
    last_name: str
    first_name: str | None
    name_addition: str | None
    street: str | None
    country: str | None
    postal_code: str | None
    city: str | None
    district: str | None
    einvoice_format: str | None = None
    einvoice_buyer_reference: str | None = None
    einvoice_email: str | None = None
    phone1: str | None
    phone2: str | None
    fax: str | None
    mobile: str | None
    email: str | None
    website: str | None
    birth_date: date | None
    marital_status: str | None
    entry_date: date | None
    exit_date: date | None
    active_from: date | None
    active_to: date | None
    notes: str | None
    custom_values: dict[str, str]
    contact_persons: list[ContactPersonOut]
    external_ids: list[ExternalIdOut]
    archived_at: datetime | None
    archive_reason: str | None
    circular_preference: str = "auto"
    newsletter_consent_on: date | None = None
    newsletter_consent_source: str | None = None
    newsletter_withdrawn_on: date | None = None
    #: anonymisiert nach dem Löschkonzept (0.5.5); ein anonymisierter Kontakt lässt sich nicht wiederherstellen
    anonymized_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MemberUpdate(svc.ContactIn):
    version: int


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    reason: str = Field(min_length=3, max_length=500)


class HistoryEntry(BaseModel):
    changed_at: datetime
    changed_by: str | None
    field: str
    old_value: str | None
    new_value: str | None
    reason: str | None
    from_import: bool


class CustomFieldMeta(BaseModel):
    slot: int
    label: str
    field_type: str
    required: bool
    choices: list[str]
    active: bool


class MemberMeta(BaseModel):
    statuses: dict[str, str]
    marital_statuses: dict[str, str]
    custom_fields: list[CustomFieldMeta]
    number_auto: bool
    can_write: bool
    can_archive: bool
    can_export: bool
    can_import: bool
    can_manage_functions: bool
    can_read_bank: bool
    can_write_bank: bool


# ------------------------------------------------------------------------------------------ Helfer


def _item(c: Contact, today: date) -> MemberListItem:
    return MemberListItem(
        id=c.id,
        kind=c.kind,
        is_member=c.is_member,
        number=c.number,
        salutation=c.salutation,
        title=c.title,
        last_name=c.last_name,
        first_name=c.first_name,
        street=c.street,
        postal_code=c.postal_code,
        city=c.city,
        district=c.district,
        email=c.email,
        phone1=c.phone1,
        mobile=c.mobile,
        birth_date=c.birth_date,
        entry_date=c.entry_date,
        exit_date=c.exit_date,
        status=svc.status_of(c, today),
    )


def _detail(db: Session, c: Contact) -> MemberDetail:
    ext = db.execute(
        select(ExternalIdentity).where(ExternalIdentity.contact_id == c.id).order_by(ExternalIdentity.source)
    ).scalars()
    data = {k: getattr(c, k) for k in MemberDetail.model_fields if hasattr(c, k)}
    data["contact_persons"] = [ContactPersonOut.model_validate(p) for p in c.contact_persons]
    data["external_ids"] = [ExternalIdOut.model_validate(e) for e in ext]
    data["status"] = svc.status_of(c)
    data["custom_values"] = dict(c.custom_values or {})
    return MemberDetail(**data)


def _load(db: Session, principal: Principal, contact_id: uuid.UUID, permission: str, *, lock: bool = False) -> Contact:
    contact = svc.get_contact(db, contact_id, for_update=lock)
    visible_or_404(principal, permission, contact)
    return contact


def _filter(
    q: str | None,
    scope: str,
    status: list[str],
    missing: list[str],
    birthday_month: int | None,
    entry_from: date | None,
    entry_to: date | None,
    include_archived: bool,
    ids: list[uuid.UUID] | None = None,
    active_on: date | None = None,
    active_dates: str | None = None,
    function_id: uuid.UUID | None = None,
    exit_from: date | None = None,
    exit_to: date | None = None,
    group_id: uuid.UUID | None = None,
    household: str | None = None,
    minor_without_guardian: bool = False,
    honor_type_id: uuid.UUID | None = None,
) -> svc.ListFilter:
    if household not in (None, "", "any", "none"):
        raise bad_request("Unbekannter Filter", {"household": "Unzulässiger Wert"})
    if scope not in svc.SCOPES:
        raise bad_request("Unbekannte Auswahl", {"scope": "Unzulässiger Wert"})
    if bad := [s for s in status if s not in svc.STATUSES]:
        raise bad_request("Unbekannter Status: " + ", ".join(bad), {"status": "Unzulässiger Wert"})
    if bad := [m for m in missing if m not in svc.MISSING]:
        raise bad_request("Unbekannter Filter: " + ", ".join(bad), {"missing": "Unzulässiger Wert"})
    if active_dates not in (None, "", "any", "none"):
        raise bad_request("Unbekannter Filter", {"active_dates": "Unzulässiger Wert"})
    return svc.ListFilter(
        q=q,
        scope=scope,
        statuses=status,
        missing=missing,
        birthday_month=birthday_month,
        entry_from=entry_from,
        entry_to=entry_to,
        exit_from=exit_from,
        exit_to=exit_to,
        include_archived=include_archived,
        ids=ids or [],
        active_on=active_on,
        active_dates=active_dates or None,
        function_id=function_id,
        group_id=group_id,
        household=household or None,
        minor_without_guardian=minor_without_guardian,
        honor_type_id=honor_type_id,
    )


def list_params(
    q: str | None = Query(default=None, max_length=100),
    scope: str = Query(default="members"),
    status: list[str] = Query(default=[]),
    missing: list[str] = Query(default=[]),
    birthday_month: int | None = Query(default=None, ge=1, le=12),
    entry_from: date | None = None,
    entry_to: date | None = None,
    include_archived: bool = False,
    active_on: date | None = None,
    active_dates: str | None = Query(default=None, max_length=4),
    function_id: uuid.UUID | None = None,
    exit_from: date | None = None,
    exit_to: date | None = None,
    group_id: uuid.UUID | None = None,
    household: str | None = Query(default=None, max_length=4),
    minor_without_guardian: bool = False,
    honor_type_id: uuid.UUID | None = None,
) -> svc.ListFilter:
    return _filter(
        q,
        scope,
        status,
        missing,
        birthday_month,
        entry_from,
        entry_to,
        include_archived,
        active_on=active_on,
        active_dates=active_dates,
        function_id=function_id,
        exit_from=exit_from,
        exit_to=exit_to,
        group_id=group_id,
        household=household,
        minor_without_guardian=minor_without_guardian,
        honor_type_id=honor_type_id,
    )


# ----------------------------------------------------------------------------------------- Endpunkte


@router.get("/meta", response_model=MemberMeta)
def meta(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> MemberMeta:
    defs = svc.custom_defs(db)
    rng, _ = svc.get_number_range(db)
    return MemberMeta(
        statuses=svc.STATUS_LABELS,
        marital_statuses=svc.MARITAL_STATUS_LABELS,
        custom_fields=[
            CustomFieldMeta(
                slot=slot,
                label=d.label if d else f"Individuell {slot}",
                field_type=d.field_type if d else "text",
                required=d.required if d else False,
                choices=list(d.choices) if d else [],
                active=d.active if d else False,
            )
            for slot in range(1, CUSTOM_FIELD_SLOTS + 1)
            for d in [defs.get(slot)]
        ],
        number_auto=rng.auto,
        can_write=principal.holds("members.write"),
        can_archive=principal.holds("members.archive"),
        can_export=principal.holds("members.export"),
        can_import=principal.holds("members.import"),
        can_manage_functions=principal.holds("members.functions"),
        can_read_bank=principal.holds("members.bank.read"),
        can_write_bank=principal.holds("members.bank.write"),
    )


@router.get("", response_model=MemberList)
def list_members(
    f: svc.ListFilter = Depends(list_params),
    sort: str = Query(default="name"),
    desc: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> MemberList:
    if sort not in svc.SORTS:
        raise bad_request("Unbekannte Sortierung", {"sort": "Unzulässiger Wert"})
    items, total = svc.list_contacts(db, f, sort=sort, desc=desc, offset=(page - 1) * page_size, limit=page_size)
    today = berlin_today()
    return MemberList(total=total, items=[_item(c, today) for c in items])


@router.get("/export.csv")
def export_list(
    f: svc.ListFilter = Depends(list_params),
    ids: list[uuid.UUID] = Query(default=[]),
    columns: list[str] = Query(default=[]),
    sort: str = Query(default="name"),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """Liste als CSV (UTF-8 mit BOM, Semikolon, Formelschutz). Auswahl über Filter oder einzelne Kennungen."""
    if sort not in svc.SORTS:
        raise bad_request("Unbekannte Sortierung", {"sort": "Unzulässiger Wert"})
    if bad := [c for c in columns if c not in member_export.LIST_COLUMNS]:
        raise bad_request("Unbekannte Spalten: " + ", ".join(bad), {"columns": "Unzulässiger Wert"})
    f.ids = ids
    contacts, total = svc.list_contacts(db, f, sort=sort, limit=None)
    data = member_export.list_csv(contacts, columns or list(member_export.DEFAULT_LIST_COLUMNS))
    audit.record(
        db, "members.exported", principal.actor, object_type="contact", details={"format": "csv", "count": total}
    )
    db.commit()
    return _download(data, f"mitglieder-{berlin_today().isoformat()}.csv")


#: Sortierungen der Mitgliederliste in Worten (Kopf der PDF-Liste)
_SORT_LABELS = {
    "name": "Name",
    "number": "Mitgliedsnummer",
    "entry_date": "Eintrittsdatum",
    "birth_date": "Geburtsdatum",
    "city": "Ort",
    "postal_code": "Postleitzahl",
}


@router.get("/export.pdf")
def export_list_pdf(
    f: svc.ListFilter = Depends(list_params),
    ids: list[uuid.UUID] = Query(default=[]),
    columns: list[str] = Query(default=[]),
    sort: str = Query(default="name"),
    desc: bool = False,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """Mitgliederliste als PDF (V-M-01, NB-3): eingestellte Spalten in derselben Reihenfolge, A4 quer, Filter und
    Sortierung wie auf dem Bildschirm; höchstens 5.000 Einträge. Jeder Abruf steht im Audit-Protokoll."""
    if sort not in svc.SORTS:
        raise bad_request("Unbekannte Sortierung", {"sort": "Unzulässiger Wert"})
    if bad := [c for c in columns if c not in member_export.LIST_COLUMNS]:
        raise bad_request("Unbekannte Spalten: " + ", ".join(bad), {"columns": "Unzulässiger Wert"})
    cols = list(dict.fromkeys(columns)) or list(member_export.DEFAULT_LIST_COLUMNS)
    f.ids = ids
    contacts, total = svc.list_contacts(db, f, sort=sort, desc=desc, limit=member_lists.MAX_ENTRIES + 1)
    if total > member_lists.MAX_ENTRIES:
        raise bad_request(
            f"Die Auswahl enthält {total} Einträge; eine Liste umfasst höchstens {member_lists.MAX_ENTRIES}. "
            "Bitte den Filter eingrenzen.",
            code="too_many",
        )
    lines = member_lists.filter_lines(db, f)
    lines.append(f"Sortiert nach {_SORT_LABELS.get(sort, sort)}" + (" (absteigend)" if desc else ""))
    headers = [member_export.LIST_COLUMNS[c] for c in cols]
    rows = [[member_export.cell(c, col) for col in cols] for c in contacts]
    data = member_lists.table_pdf(report_pdf.org_header(db), "Mitgliederliste", lines, headers, rows, landscape=True)
    audit.record(
        db,
        "members.exported",
        principal.actor,
        object_type="contact",
        details={"format": "pdf", "count": total, "columns": cols},
    )
    db.commit()
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="mitglieder-{berlin_today().isoformat()}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/lists/{kind}")
def download_list(
    kind: str,
    f: svc.ListFilter = Depends(list_params),
    ids: list[uuid.UUID] = Query(default=[]),
    format: str = Query(default="pdf"),  # noqa: A002
    sort: str = Query(default="name"),
    with_phone: bool = False,
    with_email: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    hide_year: bool = False,
    label_format: str = Query(default="70x37"),
    skip: int = Query(default=0, ge=0, le=99),
    title: str | None = Query(default=None, max_length=200),
    subtitle: str | None = Query(default=None, max_length=300),
    honor_filter: uuid.UUID | None = Query(default=None, alias="list_honor_type_id"),
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """Adress-, Geburtstags- und Unterschriftenliste (PDF, CSV, XLSX) sowie Adressetiketten (PDF) aus dem Filter
    der Mitgliederliste (0.7.4, G-7); ab 0.7.5 auch Haushalte, Ehrungen und Jubiläen (I-2, I-5, I-6).
    Jeder Abruf steht im Audit-Protokoll."""
    if kind not in member_lists.KINDS:
        raise bad_request("Unbekannte Liste")
    if format not in member_lists.FORMATS or (kind == "labels" and format != "pdf"):
        raise bad_request("Unbekanntes Dateiformat", {"format": "Unzulässiger Wert"})
    if kind == "address" and sort not in member_lists.ADDRESS_SORTS:
        raise bad_request("Unbekannte Sortierung", {"sort": "Unzulässiger Wert"})
    f.ids = ids
    lst = member_lists
    org = report_pdf.org_header(db)
    name = lst.KIND_TITLES[kind]
    lines = lst.filter_lines(db, f)
    contacts = lst.contacts_for(db, f, sort if kind == "address" else "name")
    count = len(contacts)
    if kind == "address":
        headers, rows = lst.address_table(contacts, with_phone, with_email)
        lines.append("Sortiert nach " + lst.ADDRESS_SORTS[sort])
        data = (
            lst.table_pdf(org, name, lines, headers, rows)
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )
    elif kind == "birthdays":
        start, end = lst.default_birthday_range(berlin_today())
        start, end = date_from or start, date_to or end
        brows = lst.birthday_rows(contacts, start, end)
        count = len(brows)
        headers, rows = lst.birthday_table(brows, hide_year)
        lines.insert(0, f"Geburtstage vom {start:%d.%m.%Y} bis {end:%d.%m.%Y}")
        note = [] if hide_year else ["Runder Geburtstag: jedes Vielfache von 10, ab 75 auch jedes Vielfache von 5."]
        data = (
            lst.table_pdf(org, name, lines, headers, rows,
                          strong={i for i, r in enumerate(brows) if r.round and not hide_year}, notes=note)
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )  # fmt: skip
    elif kind == "signatures":
        name = (title or "").strip() or "Anwesenheitsliste"
        if (subtitle or "").strip():
            lines.insert(0, subtitle.strip())  # type: ignore[union-attr]
        headers, rows = lst.signature_table(contacts)
        data = (
            lst.table_pdf(org, name, lines, headers, rows, widths=("10%", "38%", "17%", "35%"), tall_rows=True)
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )
    elif kind == "households":
        headers, rows, count = lst.household_table(db, contacts)
        lines.append("Haushalte, denen mindestens ein Kontakt aus der Auswahl angehört, mit allen Personen")
        data = (
            lst.table_pdf(org, name, lines, headers, rows, widths=("20%", "22%", "10%", "12%", "36%"))
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )
    elif kind == "honors":
        hrows = honors.honor_rows(db, contacts, honor_filter, date_from, date_to)
        count = len(hrows)
        headers, rows = honors.honor_table(hrows)
        if date_from or date_to:
            lines.insert(0, "Verliehen " + " ".join(
                x for x in (f"ab {date_from:%d.%m.%Y}" if date_from else "",
                            f"bis {date_to:%d.%m.%Y}" if date_to else "") if x
            ))  # fmt: skip
        if honor_filter is not None:
            lines.insert(0, f"Ehrung: {honors.get_type(db, honor_filter).name}")
        data = (
            lst.table_pdf(org, name, lines, headers, rows)
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )
    elif kind == "jubilees":
        start, end = honors.default_range(berlin_today())
        start, end = date_from or start, date_to or end
        years = honors.get_settings(db).years
        jrows = honors.jubilee_rows(db, contacts, start, end, years)
        count = len(jrows)
        headers, rows = honors.jubilee_table(jrows)
        lines.insert(0, f"Jubiläen vom {start:%d.%m.%Y} bis {end:%d.%m.%Y}")
        note = [
            "Jubiläumsjahre: " + ", ".join(str(y) for y in years) + ". Grundlage ist das anrechenbare "
            "Eintrittsdatum, sonst das Eintrittsdatum; es zählen nur Mitglieder am Jubiläumstag."
        ]
        data = (
            lst.table_pdf(org, name, lines, headers, rows, notes=note)
            if format == "pdf"
            else lst.table_file(format, name, lines, headers, rows)
        )
    else:
        fmt = lst.LABEL_FORMATS.get(label_format)
        if fmt is None:
            raise bad_request("Unbekanntes Etikettenformat", {"label_format": "Unzulässiger Wert"})
        addresses = [a for c in contacts if (a := lst.label_address(c)) is not None]
        count = len(addresses)
        data = lst.labels_pdf(addresses, fmt, skip)
    audit.record(
        db,
        "members.list_exported",
        principal.actor,
        object_type="contact",
        details={"list": kind, "format": format, "count": count},
    )
    db.commit()
    stem = {"address": "adressliste", "birthdays": "geburtstage", "signatures": "unterschriften",
            "labels": "etiketten", "households": "haushalte", "honors": "ehrungen",
            "jubilees": "jubilaeen"}[kind]  # fmt: skip
    media = {"pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "xlsx": XLSX_MEDIA}[format]
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{stem}-{berlin_today().isoformat()}.{format}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export/wiso")
def export_wiso(
    f: svc.ListFilter = Depends(list_params),
    ids: list[uuid.UUID] = Query(default=[]),
    mode: wiso_csv.ExportMode = wiso_csv.ExportMode.SAFE,
    encoding: wiso_csv.Encoding = wiso_csv.Encoding.UTF8,
    date_profile: wiso_csv.DateProfile = wiso_csv.DateProfile.DE,
    principal: Principal = Depends(_export),
    db: Session = Depends(get_db),
) -> Response:
    """WISO-kompatibler Export. „raw“ (verlustfreier Rundlauf ohne Formelschutz) verlangt zusätzlich
    das Importrecht (V-I-06: gesondert berechtigter Rohdatenaustausch)."""
    if mode == wiso_csv.ExportMode.RAW and not principal.holds("members.import"):
        raise forbidden("Der Rohdatenexport ist nur mit dem Recht für den Mitgliederimport möglich.")
    f.ids = ids
    contacts, total = svc.list_contacts(db, f, sort="number", limit=None)
    try:
        result = member_export.wiso_export(db, contacts, mode=mode, encoding=encoding, date_profile=date_profile)
    except wiso_csv.WisoFormatError as exc:
        raise bad_request(str(exc)) from None
    audit.record(
        db,
        "members.exported",
        principal.actor,
        object_type="contact",
        details={"format": f"wiso-{mode.value}", "count": total, "guarded_cells": result.guarded_cells},
    )
    db.commit()
    suffix = "rohdaten" if mode == wiso_csv.ExportMode.RAW else "export"
    return _download(result.data, f"wiso-mitglieder-{suffix}-{berlin_today().isoformat()}.csv")


def _download(data: bytes, filename: str) -> Response:
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.post("", response_model=MemberDetail, status_code=201)
def create(body: svc.ContactIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)) -> MemberDetail:
    try:
        contact = svc.create_contact(db, body, principal.actor)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise svc.integrity_conflict() from None
    return _detail(db, contact)


@router.get("/{contact_id}", response_model=MemberDetail)
def read(contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> MemberDetail:
    return _detail(db, _load(db, principal, contact_id, "members.read"))


@router.put("/{contact_id}", response_model=MemberDetail)
def update(
    contact_id: uuid.UUID, body: MemberUpdate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> MemberDetail:
    contact = _load(db, principal, contact_id, "members.write", lock=True)
    data = body.model_dump(exclude={"version"})
    try:
        svc.update_contact(db, contact, body.version, svc.ContactIn.model_validate(data), principal.actor)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise svc.integrity_conflict() from None
    db.refresh(contact)
    return _detail(db, contact)


@router.post("/{contact_id}/archive", response_model=MemberDetail)
def archive(
    contact_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_archive), db: Session = Depends(get_db)
) -> MemberDetail:
    contact = _load(db, principal, contact_id, "members.archive", lock=True)
    svc.archive_contact(db, contact, body.version, body.reason.strip(), principal.actor)
    db.commit()
    return _detail(db, contact)


@router.post("/{contact_id}/restore", response_model=MemberDetail)
def restore(
    contact_id: uuid.UUID, body: ReasonIn, principal: Principal = Depends(_archive), db: Session = Depends(get_db)
) -> MemberDetail:
    contact = _load(db, principal, contact_id, "members.archive", lock=True)
    svc.restore_contact(db, contact, body.version, body.reason.strip(), principal.actor)
    db.commit()
    return _detail(db, contact)


@router.get("/{contact_id}/history", response_model=list[HistoryEntry])
def history(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[HistoryEntry]:
    contact = _load(db, principal, contact_id, "members.read")
    rows = db.execute(
        select(MemberStatusHistory, User)
        .outerjoin(User, User.id == MemberStatusHistory.changed_by)
        .where(MemberStatusHistory.contact_id == contact.id)
        .order_by(MemberStatusHistory.changed_at.desc(), MemberStatusHistory.id.desc())
    ).all()
    return [
        HistoryEntry(
            changed_at=h.changed_at,
            changed_by=f"{u.first_name} {u.last_name}".strip() if u else None,
            field=h.field,
            old_value=h.old_value,
            new_value=h.new_value,
            reason=h.reason,
            from_import=h.import_batch_id is not None,
        )
        for h, u in rows
    ]
