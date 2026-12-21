"""Exporte der Mitglieder: Listen-CSV und WISO-kompatibler Rückexport (V-M-01, V-I-01, V-I-06).

Der WISO-Rückexport schreibt für jeden Kontakt die 55 WISO-Spalten. Für Kontakte aus einem WISO-Import
liegen die zuletzt übernommenen Originalwerte vor (``external_identities.source_values``). Ist ein Feld seit
dem Import unverändert, wird der Originalwert geschrieben – so bleibt etwa die Schreibweise eines Datums
erhalten und der Rundlauf ist verlustfrei. Geänderte Felder werden aus dem aktuellen Stand geschrieben.
Nicht übernommene Spalten (``NOT_IMPORTED``) werden aus der Quelle geschrieben, solange die Anwendung dort
keinen eigenen Wert führt.
"""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import wiso_csv
from app.models import Contact, ExternalIdentity
from app.models.members import CUSTOM_FIELD_SLOTS
from app.services import members as svc

WISO_SOURCE = "wiso"
#: Reservierter Schlüssel in source_values: Datumsprofil der Quelldatei
DATE_PROFILE_KEY = "_date_profile"
#: Reservierter Schlüssel: Schreibweise der Anführungszeichen der Quelldatei (``wiso_csv.Quoting``)
QUOTING_KEY = "_quoting"
#: Reservierter Schlüssel: Zeilennummer in der Quelldatei (Reihenfolge beim Rückexport)
LINE_KEY = "_line"
#: Spalten, die der Import nicht übernimmt (Vorgabe des Vereins, OE-05): die WISO-Zusatzfelder
#: INDIVIDUELL1–20. Ihre Originalwerte stehen weiter in ``source_values`` und gehen in den Rückexport ein,
#: solange in der Anwendung kein eigener Wert gepflegt ist.
NOT_IMPORTED: frozenset[str] = frozenset(f"INDIVIDUELL{i}" for i in range(1, CUSTOM_FIELD_SLOTS + 1))


def format_date(value: date | None, profile: wiso_csv.DateProfile) -> str:
    if value is None:
        return ""
    return value.isoformat() if profile == wiso_csv.DateProfile.ISO else value.strftime("%d.%m.%Y")


def contact_to_wiso(c: Contact, profile: wiso_csv.DateProfile, external_id: str = "") -> dict[str, str]:
    """Aktueller Stand eines Kontakts in WISO-Spalten (alle Werte als Zeichenkette)."""
    row: dict[str, str] = {"DBINDEX": external_id}
    for col, attr in svc.CONTACT_TEXT_FIELDS:
        row[col] = getattr(c, attr) or ""
    for col, attr in svc.CONTACT_DATE_FIELDS:
        row[col] = format_date(getattr(c, attr), profile)
    custom = c.custom_values or {}
    for i in range(1, CUSTOM_FIELD_SLOTS + 1):
        row[f"INDIVIDUELL{i}"] = custom.get(str(i), "")
    persons = list(c.contact_persons)
    person = next((p for p in persons if p.is_primary), persons[0] if persons else None)
    for col, attr in svc.PERSON_FIELDS:
        row[col] = (getattr(person, attr) or "") if person else ""
    return row


def canonical(col: str, value: str, source_profile: wiso_csv.DateProfile, profile: wiso_csv.DateProfile) -> str:
    """Wie ein Originalwert nach Übernahme und erneuter Ausgabe aussähe (nur Datumsfelder werden umgeformt)."""
    if col in wiso_csv.DATE_COLUMNS:
        try:
            return format_date(wiso_csv.parse_date(value, source_profile), profile)
        except ValueError:
            return value
    return value


def with_originals(
    current: dict[str, str], source_values: dict[str, str], profile: wiso_csv.DateProfile
) -> dict[str, str]:
    """Unveränderte Felder durch den Originalwert der Quelle ersetzen (verlustfreier Rundlauf)."""
    source_profile = wiso_csv.DateProfile(source_values.get(DATE_PROFILE_KEY, wiso_csv.DateProfile.DE.value))
    out = dict(current)
    for col, original in source_values.items():
        if col.startswith("_") or col not in out:
            continue
        if col in NOT_IMPORTED and current[col] == "":
            out[col] = original  # nicht übernommen, in der Anwendung leer: Wert aus der Quelle bleibt erhalten
        elif canonical(col, original, source_profile, profile) == current[col]:
            out[col] = original
    return out


def wiso_export(
    db: Session,
    contacts: Sequence[Contact],
    *,
    mode: wiso_csv.ExportMode,
    encoding: wiso_csv.Encoding,
    date_profile: wiso_csv.DateProfile,
) -> wiso_csv.ExportResult:
    ids = [c.id for c in contacts]
    identities: dict = {}
    for chunk_start in range(0, len(ids), 5000):
        chunk = ids[chunk_start : chunk_start + 5000]
        for e in db.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.source == WISO_SOURCE, ExternalIdentity.contact_id.in_(chunk)
            )
        ).scalars():
            identities[e.contact_id] = e

    def order(c: Contact) -> tuple:
        """Kontakte aus WISO in der Reihenfolge der Quelldatei (sonst nach DBINDEX), danach die übrigen."""
        ident = identities.get(c.id)
        if ident is not None:
            line = str(ident.source_values.get(LINE_KEY, ""))
            if line.isdigit():
                return (0, 0, int(line), "", "")
            ext = ident.external_id
            return (0, 1, int(ext) if ext.isdigit() else 0, ext, "")
        return (1, 0, 0, c.number or "", c.last_name)

    # Verlustfreier Export in der Schreibweise der Quelle. Ohne WISO-Herkunft gilt die WISO-Schreibweise,
    # weil WISO selbst so schreibt; für Tabellenprogramme (safe) immer RFC 4180.
    quoting = wiso_csv.Quoting.RFC
    if mode == wiso_csv.ExportMode.RAW:
        styles = {str(e.source_values.get(QUOTING_KEY, wiso_csv.Quoting.RFC.value)) for e in identities.values()}
        quoting = wiso_csv.Quoting.WISO if not styles or wiso_csv.Quoting.WISO.value in styles else wiso_csv.Quoting.RFC

    def rows() -> Iterable[dict[str, str]]:
        for c in sorted(contacts, key=order):
            ident = identities.get(c.id)
            current = contact_to_wiso(c, date_profile, ident.external_id if ident else "")
            yield with_originals(current, ident.source_values, date_profile) if ident else current

    return wiso_csv.export(
        rows(), mode=mode, encoding=encoding, bom=encoding == wiso_csv.Encoding.UTF8, quoting=quoting
    )


# ------------------------------------------------------------------------------------------- Liste

LIST_COLUMNS: dict[str, str] = {
    "number": "Nummer",
    "status": "Status",
    "kind": "Art",
    "salutation": "Anrede",
    "title": "Titel",
    "last_name": "Nachname/Firma",
    "first_name": "Vorname",
    "name_addition": "Zusatz",
    "street": "Straße",
    "postal_code": "PLZ",
    "city": "Ort",
    "country": "Land",
    "email": "E-Mail",
    "phone1": "Telefon 1",
    "phone2": "Telefon 2",
    "mobile": "Mobiltelefon",
    "birth_date": "Geburtsdatum",
    "entry_date": "Eintritt",
    "exit_date": "Austritt",
    "active_from": "Aktiv von (AKTIVVON)",
    "active_to": "Aktiv bis (AKTIVBIS)",
    "marital_status": "Familienstatus",
    "debtor_number": "Debitorennummer",
}
DEFAULT_LIST_COLUMNS = (
    "number",
    "status",
    "last_name",
    "first_name",
    "street",
    "postal_code",
    "city",
    "email",
    "entry_date",
)
KIND_LABELS = {"person": "Person", "organization": "Organisation"}


def _cell(c: Contact, col: str) -> str:
    if col == "status":
        return svc.STATUS_LABELS[svc.status_of(c)]
    if col == "kind":
        return KIND_LABELS.get(c.kind, c.kind)
    if col == "marital_status":
        return svc.MARITAL_STATUS_LABELS.get(c.marital_status or "", c.marital_status or "")
    value = getattr(c, col)
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    return value or ""


def list_csv(contacts: Iterable[Contact], columns: Sequence[str]) -> bytes:
    """Liste für Tabellenkalkulationen: UTF-8 mit BOM, Semikolon, Schutz vor Formel-Injektion (V-I-06)."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow([LIST_COLUMNS[c] for c in columns])
    for contact in contacts:
        writer.writerow([wiso_csv.guard_formula(_cell(contact, c)) for c in columns])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
