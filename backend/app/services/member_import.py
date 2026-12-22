"""WISO-Import der Mitgliederstammdaten: Probelauf, Dublettenprüfung und atomare Übernahme (V-I-01 bis V-I-04).

Ablauf:

1. **Hochladen** – die Datei wird gelesen und geprüft, unverändert im Importvorgang abgelegt und sofort ein
   rein lesender Probelauf erstellt. Am Datenbestand ändert sich nichts.
2. **Einstellungen und Probelauf** – Zuordnung der ART-Werte zu Mitglied/Kontakt und Person/Organisation,
   Modus für bereits vorhandene Ziele (überspringen, aktualisieren, prüfen) und ob Treffer allein über die
   Nummer gelten. Jeder Durchlauf berechnet das Ergebnis je Zeile neu.
3. **Übernahme** – in *einer* Transaktion. Sie wird abgelehnt, wenn sich das Ergebnis seit dem gezeigten
   Probelauf geändert hätte (Fingerabdruck), z. B. weil jemand zwischenzeitlich Mitglieder geändert hat.

Dubletten: Ziel ist primär der Kontakt mit derselben Quelle + DBINDEX. Ohne solchen Treffer gilt eine
gleiche Nummer nur nach ausdrücklicher Bestätigung. Gleiche E-Mail-Adresse oder gleicher Name mit
Geburtsdatum sind nur Hinweise; zusammengeführt wird nie automatisch. Ein wiederholter identischer Import
ergibt „unverändert“ und erzeugt keine Dubletten.
"""

import csv
import hashlib
import io
import json
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.errors import bad_request, conflict
from app.core.ids import uuid7
from app.core.time import utcnow
from app.domain import wiso_csv
from app.models import Contact, ContactPerson, ExternalIdentity, ImportBatch, ImportRow, Setting
from app.services import audit
from app.services import members as svc
from app.services.audit import Actor
from app.services.member_export import (
    DATE_PROFILE_KEY,
    FINAL_NEWLINE_KEY,
    LINE_ENDING_KEY,
    LINE_KEY,
    NOT_IMPORTED,
    QUOTING_KEY,
    WISO_SOURCE,
    canonical,
    contact_to_wiso,
)

PROFILE = "wiso_members"
MAX_FILE_BYTES = 20 * 1024 * 1024
ART_SETTING = "wiso_art_mapping"
_LOCK_KEY = 4_711_002  # eine Übernahme zur Zeit

ACTION_LABELS = {
    "create": "neu anlegen",
    "update": "aktualisieren",
    "unchanged": "unverändert",
    "skip": "übersprungen (vorhanden)",
    "review": "zu prüfen",
    "error": "fehlerhaft",
}
MODE_LABELS = {"skip": "überspringen", "update": "aktualisieren", "review": "zur Prüfung vormerken"}
KIND_FIELD = "Kontaktart"  # Pseudofeld im Vergleich: Mitglied/Kontakt und Person/Organisation
#: Vorgabe des Vereins (OE-05, 21.12.2026): ART 1 = natürliche Person, 0 = juristische Person; alle sind
#: Mitglieder. Gilt, solange für einen ART-Wert keine eigene Zuordnung gespeichert ist.
DEFAULT_ART_MAPPING: dict[str, dict[str, Any]] = {
    "1": {"is_member": True, "kind": "person"},
    "0": {"is_member": True, "kind": "organization"},
}


class ArtTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_member: bool
    kind: str  # person | organization

    def label(self) -> str:
        return ("Mitglied" if self.is_member else "Kontakt") + (
            ", Organisation" if self.kind == "organization" else ", Person"
        )


def parse_mapping(raw: dict[str, Any]) -> dict[str, ArtTarget]:
    result = {}
    for art, target in raw.items():
        t = ArtTarget.model_validate(target)
        if t.kind not in ("person", "organization"):
            raise bad_request("Unzulässige Kontaktart in der ART-Zuordnung")
        result[art] = t
    return result


# ------------------------------------------------------------------------------------------ Planung


@dataclass
class RowPlan:
    line: int
    values: dict[str, str]
    action: str
    messages: list[dict[str, str | None]] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)
    contact_id: uuid.UUID | None = None

    @property
    def external_id(self) -> str | None:
        return self.values.get("DBINDEX") or None

    def msg(self, message: str, column: str | None = None, severity: str = "error") -> None:
        self.messages.append({"severity": severity, "column": column, "message": message})


@dataclass
class Plan:
    rows: list[RowPlan]
    file_issues: list[dict[str, Any]]
    art_values: dict[str, int]
    quoting: str = wiso_csv.Quoting.RFC.value

    def counts(self) -> dict[str, int]:
        c = Counter(r.action for r in self.rows)
        return {a: c.get(a, 0) for a in ACTION_LABELS} | {"rows": len(self.rows)}

    def fingerprint(self, batch: ImportBatch) -> str:
        payload = {
            "mode": batch.mode,
            "confirm": batch.confirm_number_matches,
            "mapping": batch.art_mapping,
            "rows": [[r.line, r.action, str(r.contact_id or ""), r.changes] for r in self.rows],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _parse(batch: ImportBatch) -> wiso_csv.ParseResult:
    if batch.source_data is None:
        raise bad_request("Die Originaldatei dieses Imports ist nicht mehr vorhanden.")
    try:
        return wiso_csv.parse(
            batch.source_data,
            encoding=wiso_csv.Encoding(batch.encoding),
            date_profile=wiso_csv.DateProfile(batch.date_profile),
        )
    except wiso_csv.WisoFormatError as exc:
        raise bad_request(str(exc)) from None


def _slot(col: str) -> int:
    return int(col.removeprefix("INDIVIDUELL"))


def _desired(values: dict[str, str], profile: wiso_csv.DateProfile) -> dict[str, str]:
    """Werte der Datei, wie sie nach der Übernahme im WISO-Format ausgegeben würden (Vergleichsbasis).

    Nicht übernommene Spalten zählen nicht: sie können in der Anwendung nicht abweichen."""
    return {
        col: canonical(col, v, profile, profile)
        for col, v in values.items()
        if col in wiso_csv.WISO_COLUMNS and col not in NOT_IMPORTED
    }


_LENGTH_CHECKS: list[tuple[str, int]] = [
    (col, n) for col, attr in svc.CONTACT_TEXT_FIELDS if (n := svc.max_length(Contact, attr)) is not None
] + [(col, n) for col, attr in svc.PERSON_FIELDS if (n := svc.max_length(ContactPerson, attr)) is not None]


def build_plan(db: Session, batch: ImportBatch, parsed: wiso_csv.ParseResult) -> Plan:
    profile = wiso_csv.DateProfile(batch.date_profile)
    mapping = parse_mapping(batch.art_mapping)
    by_line: dict[int, list[wiso_csv.Issue]] = defaultdict(list)
    file_issues: list[dict[str, Any]] = []
    for issue in parsed.issues:
        if issue.line is None or issue.line == 1:
            file_issues.append({"severity": issue.severity, "column": issue.column, "message": issue.message})
        else:
            by_line[issue.line].append(issue)

    identities = dict(
        db.execute(
            select(ExternalIdentity.external_id, ExternalIdentity.contact_id).where(
                ExternalIdentity.source == WISO_SOURCE
            )
        ).all()
    )
    wiso_contacts = set(identities.values())
    numbers: dict[str, uuid.UUID] = dict(db.execute(text("SELECT number, contact_id FROM number_history")).all())
    emails: dict[str, str] = {}
    names: dict[tuple, str] = {}
    for email, last, first, birth, number in db.execute(
        select(Contact.email, Contact.last_name, Contact.first_name, Contact.birth_date, Contact.number)
    ).all():
        ref = f"Nummer {number}" if number else "ohne Nummer"
        if email:
            emails.setdefault(email.strip().lower(), ref)
        if birth:
            names.setdefault(((last or "").strip().lower(), (first or "").strip().lower(), birth), ref)
    rng, _ = svc.get_number_range(db)

    dbindex_lines: dict[str, list[int]] = defaultdict(list)
    number_lines: dict[str, list[int]] = defaultdict(list)
    for r in parsed.rows:
        if r.external_id.strip():
            dbindex_lines[r.external_id].append(r.line)
        if r.values.get("NUMMER", "").strip():
            number_lines[r.values["NUMMER"]].append(r.line)

    plans: list[RowPlan] = []
    targets: dict[uuid.UUID, RowPlan] = {}
    matched: list[tuple[RowPlan, uuid.UUID]] = []
    art_values: Counter[str] = Counter()
    row_lines = set()
    for r in parsed.rows:
        row_lines.add(r.line)
        p = RowPlan(line=r.line, values=r.values, action="create")
        plans.append(p)
        for issue in by_line.get(r.line, []):
            p.msg(issue.message, issue.column, issue.severity)
        art = r.values.get("ART", "")
        art_values[art] += 1
        if len(lines := dbindex_lines.get(r.external_id, [])) > 1:
            p.msg(f"DBINDEX kommt mehrfach in der Datei vor (Zeilen {', '.join(map(str, lines))})", "DBINDEX")
        number = r.values.get("NUMMER", "")
        if len(lines := number_lines.get(number, [])) > 1:
            p.msg(f"Nummer kommt mehrfach in der Datei vor (Zeilen {', '.join(map(str, lines))})", "NUMMER")
        for col, limit in _LENGTH_CHECKS:
            if len(r.values.get(col, "")) > limit:
                p.msg(f"Wert länger als {limit} Zeichen", col)
        try:
            entry = wiso_csv.parse_date(r.values.get("EINTRITTSDATUM", ""), profile)
            exit_ = wiso_csv.parse_date(r.values.get("AUSTRITTSDATUM", ""), profile)
            if entry and exit_ and exit_ < entry:
                p.msg("Austritt liegt vor dem Eintritt", "AUSTRITTSDATUM")
        except ValueError:
            pass  # bereits als Formatfehler gemeldet
        try:
            active_from = wiso_csv.parse_date(r.values.get("AKTIVVON", ""), profile)
            active_to = wiso_csv.parse_date(r.values.get("AKTIVBIS", ""), profile)
            if active_from and active_to and active_to < active_from:
                p.msg("AKTIVBIS liegt vor AKTIVVON – Werte werden unverändert übernommen", "AKTIVBIS", "warning")
        except ValueError:
            pass
        marital = r.values.get("FAMILIENSTATUS", "")
        if marital and marital not in svc.MARITAL_STATUS_LABELS:
            p.msg(
                f"Unbekannter Familienstatus „{marital}“ – Originalwert wird unverändert übernommen",
                "FAMILIENSTATUS",
                "warning",
            )
        if filled := [col for col in sorted(NOT_IMPORTED, key=_slot) if r.values.get(col, "") != ""]:
            p.msg(
                f"{', '.join(filled)} wird nicht übernommen; der Originalwert bleibt für den Rückexport erhalten",
                filled[0],
                "info",
            )
        if any(m["severity"] == "error" for m in p.messages):
            p.action = "error"
            continue
        target_type = mapping.get(art)
        if target_type is None:
            p.action = "review"
            p.msg(f"ART-Wert „{art}“ ist noch keiner Kontaktart zugeordnet", "ART", "review")
            continue

        # Ziel bestimmen: DBINDEX vor Nummer (V-I-04)
        target: uuid.UUID | None = identities.get(r.external_id) if r.external_id.strip() else None
        number_owner = numbers.get(number) if number.strip() else None
        if target is not None and number_owner is not None and number_owner != target:
            p.action = "error"
            p.msg(f"Nummer {number} gehört bereits zu einem anderen Kontakt", "NUMMER")
            continue
        if target is None and number_owner is not None:
            if number_owner in wiso_contacts and r.external_id.strip():
                p.action = "error"
                p.msg(
                    f"Nummer {number} gehört zu einem Kontakt mit anderem DBINDEX – keine automatische Zuordnung",
                    "NUMMER",
                )
                continue
            if not batch.confirm_number_matches:
                p.action = "review"
                p.msg(
                    f"Nummer {number} ist bereits vergeben. Zuordnung über die Nummer bestätigen oder Zeile prüfen.",
                    "NUMMER",
                    "review",
                )
                continue
            target = number_owner
            p.msg(f"Zuordnung über die Nummer {number} (bestätigt)", "NUMMER", "info")
        if target is not None:
            if (other := targets.get(target)) is not None:
                p.action = "error"
                p.msg(f"Derselbe Kontakt ist bereits Ziel von Zeile {other.line}", "DBINDEX")
                continue
            targets[target] = p
            matched.append((p, target))
            p.contact_id = target
            continue
        # Neuanlage: nur Hinweise auf mögliche Dubletten
        email = r.values.get("EMAIL", "").strip().lower()
        if email and email in emails:
            p.msg(
                f"Gleiche E-Mail-Adresse wie bestehender Kontakt ({emails[email]}) – wird nicht zusammengeführt",
                "EMAIL",
                "warning",
            )
        try:
            birth = wiso_csv.parse_date(r.values.get("GEBURTSTAG", ""), profile)
        except ValueError:
            birth = None
        key = (r.values.get("NACHNAMEFIRMA", "").strip().lower(), r.values.get("VORNAME", "").strip().lower(), birth)
        if birth and key in names:
            p.msg(
                f"Gleicher Name und Geburtstag wie bestehender Kontakt ({names[key]}) – wird nicht zusammengeführt",
                "NACHNAMEFIRMA",
                "warning",
            )
        if not number.strip() and target_type.is_member and rng.auto:
            p.msg("Mitgliedsnummer wird aus dem Nummernkreis vergeben", "NUMMER", "info")

    # Zeilen, die das Format-Modul nicht als Datensatz lesen konnte (z. B. falsche Feldanzahl)
    for line, issues in sorted(by_line.items()):
        if line in row_lines:
            continue
        p = RowPlan(line=line, values={}, action="error")
        for issue in issues:
            p.msg(issue.message, issue.column, issue.severity)
        if all(i.severity != "error" for i in issues):
            continue  # z. B. leere Zeile: nur Hinweis
        plans.append(p)

    _compare(db, batch, profile, mapping, matched)
    plans.sort(key=lambda p: p.line)
    return Plan(rows=plans, file_issues=file_issues, art_values=dict(art_values), quoting=parsed.quoting.value)


def _compare(
    db: Session,
    batch: ImportBatch,
    profile: wiso_csv.DateProfile,
    mapping: dict[str, ArtTarget],
    matched: list[tuple[RowPlan, uuid.UUID]],
) -> None:
    ids = [cid for _, cid in matched]
    contacts = {
        c.id: c
        for c in db.execute(
            select(Contact).where(Contact.id.in_(ids)).options(selectinload(Contact.contact_persons))
        ).scalars()
    }
    for p, cid in matched:
        c = contacts[cid]
        if c.archived_at is not None:
            p.action = "review"
            p.msg("Der vorhandene Kontakt ist archiviert und wird nicht geändert", None, "review")
            continue
        current = contact_to_wiso(c, profile)
        desired = _desired(p.values, profile)
        p.changes = [col for col, v in desired.items() if col != "DBINDEX" and current.get(col, "") != v]
        target = mapping[p.values.get("ART", "")]
        if (c.is_member, c.kind) != (target.is_member, target.kind):
            p.changes.append(KIND_FIELD)
        if not p.changes:
            p.action = "unchanged"
        else:
            p.action = {"skip": "skip", "update": "update", "review": "review"}[batch.mode]
            if batch.mode == "review":
                p.msg("Vorhandener Datensatz weicht ab – zur Prüfung vorgemerkt", None, "review")


# ------------------------------------------------------------------------------------ Importvorgang


def default_mapping(db: Session, art_values: dict[str, int]) -> dict[str, Any]:
    """Gespeicherte Zuordnung aus früheren Importen, sonst die Vorgabe des Vereins (``DEFAULT_ART_MAPPING``)."""
    row = db.get(Setting, ART_SETTING)
    saved = DEFAULT_ART_MAPPING | (row.value if row and isinstance(row.value, dict) else {})
    return {art: saved[art] for art in art_values if art in saved}


def _store_plan(db: Session, batch: ImportBatch, plan: Plan) -> None:
    db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
    db.add_all(
        ImportRow(
            batch_id=batch.id,
            line=p.line,
            external_id=p.external_id,
            values=p.values,
            action=p.action,
            messages=p.messages,
            changes=p.changes,
            contact_id=p.contact_id,
        )
        for p in plan.rows
    )
    batch.file_issues = plan.file_issues
    batch.counts = plan.counts() | {"art_values": plan.art_values}
    batch.analysis_hash = plan.fingerprint(batch)
    batch.analyzed_at = utcnow()


def create_batch(
    db: Session,
    data: bytes,
    file_name: str,
    encoding: wiso_csv.Encoding,
    date_profile: wiso_csv.DateProfile,
    actor: Actor,
) -> ImportBatch:
    if len(data) > MAX_FILE_BYTES:
        raise bad_request(f"Die Datei ist größer als {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    if not data:
        raise bad_request("Die Datei ist leer.")
    if data.startswith(b"\xef\xbb\xbf"):
        encoding = wiso_csv.Encoding.UTF8  # Die UTF-8-Kennung (BOM) ist eindeutig; kein Raten
    try:
        parsed = wiso_csv.parse(data, encoding=encoding, date_profile=date_profile)
    except wiso_csv.WisoFormatError as exc:
        raise bad_request(str(exc)) from None
    batch = ImportBatch(
        id=uuid7(),
        profile=PROFILE,
        file_name=file_name[:255] or "import.csv",
        file_sha256=hashlib.sha256(data).hexdigest(),
        file_size=len(data),
        source_data=data,
        encoding=encoding.value,
        date_profile=date_profile.value,
        had_bom=parsed.had_bom,
        line_ending=parsed.line_ending,
        status="analyzed",
        mode="review",
        confirm_number_matches=False,
        art_mapping={},
        created_by=actor.user_id,
    )
    art_values = Counter(r.values.get("ART", "") for r in parsed.rows)
    batch.art_mapping = default_mapping(db, art_values)
    db.add(batch)
    db.flush()
    _store_plan(db, batch, build_plan(db, batch, parsed))
    audit.record(
        db,
        "members.import.uploaded",
        actor,
        object_type="import_batch",
        object_id=batch.id,
        details={"rows": len(parsed.rows), "sha256": batch.file_sha256},
    )
    return batch


def reanalyze(
    db: Session,
    batch: ImportBatch,
    version: int,
    *,
    mode: str,
    confirm_number_matches: bool,
    art_mapping: dict[str, Any],
) -> None:
    if batch.version != version:
        raise conflict()
    if batch.status != "analyzed":
        raise bad_request("Dieser Import ist abgeschlossen.")
    if mode not in MODE_LABELS:
        raise bad_request("Unbekannter Modus", {"mode": "Unzulässiger Wert"})
    batch.mode = mode
    batch.confirm_number_matches = confirm_number_matches
    batch.art_mapping = {k: v.model_dump() for k, v in parse_mapping(art_mapping).items()}
    _store_plan(db, batch, build_plan(db, batch, _parse(batch)))


# ------------------------------------------------------------------------------------------ Übernahme


def _contact_values(values: dict[str, str], profile: wiso_csv.DateProfile) -> dict[str, Any]:
    """Nur die in der Datei vorhandenen Spalten; leere Werte werden zu „nicht angegeben“."""
    out: dict[str, Any] = {}
    for col, attr in svc.CONTACT_TEXT_FIELDS:
        if col in values and attr != "number":
            out[attr] = values[col] if values[col] != "" else None
    for col, attr in svc.CONTACT_DATE_FIELDS:
        if col in values:
            out[attr] = wiso_csv.parse_date(values[col], profile)
    return out


def _source_values(batch: ImportBatch, p: RowPlan, quoting: str) -> dict[str, str]:
    """Originalwerte der Zeile plus Merkmale der Quelldatei für den verlustfreien Rückexport."""
    values = {k: v for k, v in p.values.items() if k in wiso_csv.WISO_COLUMNS}
    values[DATE_PROFILE_KEY] = batch.date_profile
    values[QUOTING_KEY] = quoting
    values[LINE_KEY] = str(p.line)
    values[LINE_ENDING_KEY] = batch.line_ending if batch.line_ending in ("\r\n", "\n") else "\r\n"
    values[FINAL_NEWLINE_KEY] = "0" if batch.source_data and not batch.source_data.endswith(b"\n") else "1"
    return values


def _apply_row(
    db: Session, batch: ImportBatch, p: RowPlan, mapping: dict[str, ArtTarget], actor: Actor, quoting: str
) -> Contact:
    profile = wiso_csv.DateProfile(batch.date_profile)
    target = mapping[p.values.get("ART", "")]
    if p.contact_id is None:
        contact = Contact(id=uuid7(), created_by=actor.user_id, custom_values={}, last_name="")
        before = {a: None for a in svc.TRACKED} | {"archived": False, "is_member": False}
    else:
        contact = db.execute(select(Contact).where(Contact.id == p.contact_id).with_for_update()).scalar_one()
        before = svc._snapshot(contact)
    for attr, value in _contact_values(p.values, profile).items():
        setattr(contact, attr, value)
    contact.is_member = target.is_member
    contact.kind = target.kind
    # INDIVIDUELL1–20 werden nicht übernommen (NOT_IMPORTED); Zusatzfelder pflegt der Verein in der Anwendung.
    person_cols = [(col, attr) for col, attr in svc.PERSON_FIELDS if col in p.values]
    if person_cols:
        persons = list(contact.contact_persons)
        primary = next((x for x in persons if x.is_primary), persons[0] if persons else None)
        if primary is None:
            primary = ContactPerson(position=0, is_primary=True)
            contact.contact_persons.append(primary)
        for col, attr in person_cols:
            setattr(primary, attr, p.values[col] or None)
        if not any(getattr(primary, a) for a in svc.PERSON_ATTRS):
            contact.contact_persons.remove(primary)
    contact.updated_by = actor.user_id
    if contact not in db:
        db.add(contact)
    number = p.values.get("NUMMER", "") if "NUMMER" in p.values else contact.number or ""
    if number != "":
        svc.set_number(db, contact, number, "import")
    elif p.contact_id is None and target.is_member and svc.get_number_range(db)[0].auto:
        svc.set_number(db, contact, svc.next_free_number(db), "auto")
    elif "NUMMER" in p.values:
        contact.number = None
    db.flush()
    svc.record_history(db, contact, before, actor.user_id, import_batch_id=batch.id)
    if p.external_id:
        ident = db.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.source == WISO_SOURCE, ExternalIdentity.external_id == p.external_id
            )
        ).scalar_one_or_none()
        source_values = _source_values(batch, p, quoting)
        if ident is None:
            db.add(
                ExternalIdentity(
                    source=WISO_SOURCE,
                    external_id=p.external_id,
                    contact_id=contact.id,
                    source_values=source_values,
                    last_batch_id=batch.id,
                )
            )
        else:
            ident.source_values = source_values
            ident.last_batch_id = batch.id
    return contact


def _link_unchanged(db: Session, batch: ImportBatch, p: RowPlan, quoting: str) -> None:
    """Unveränderte Zeilen: Quellkennung und Originalwerte aktualisieren, Kontakt bleibt unberührt."""
    if not p.external_id or p.contact_id is None:
        return
    source_values = _source_values(batch, p, quoting)
    ident = db.execute(
        select(ExternalIdentity).where(
            ExternalIdentity.source == WISO_SOURCE, ExternalIdentity.external_id == p.external_id
        )
    ).scalar_one_or_none()
    if ident is None:
        db.add(
            ExternalIdentity(
                source=WISO_SOURCE,
                external_id=p.external_id,
                contact_id=p.contact_id,
                source_values=source_values,
                last_batch_id=batch.id,
            )
        )
    else:
        ident.source_values = source_values
        ident.last_batch_id = batch.id


def apply_batch(db: Session, batch: ImportBatch, version: int, analysis_hash: str, actor: Actor) -> dict[str, int]:
    """Übernahme in einer Transaktion (Commit durch den Aufrufer). Nur „neu“ und „aktualisieren“ ändern Daten."""
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    if batch.version != version:
        raise conflict()
    if batch.status != "analyzed":
        raise bad_request("Dieser Import ist bereits abgeschlossen.")
    plan = build_plan(db, batch, _parse(batch))
    current = plan.fingerprint(batch)
    if analysis_hash != batch.analysis_hash or current != batch.analysis_hash:
        _store_plan(db, batch, plan)
        db.commit()
        raise conflict(
            "Der Datenbestand oder die Einstellungen haben sich seit dem Probelauf geändert. Der Probelauf "
            "wurde aktualisiert – bitte das Ergebnis prüfen und erneut übernehmen."
        )
    mapping = parse_mapping(batch.art_mapping)
    for p in plan.rows:
        if p.action in ("create", "update"):
            contact = _apply_row(db, batch, p, mapping, actor, plan.quoting)
            p.contact_id = contact.id
        elif p.action == "unchanged":
            _link_unchanged(db, batch, p, plan.quoting)
    _store_plan(db, batch, plan)
    batch.analysis_hash = current
    batch.status = "applied"
    batch.applied_at = utcnow()
    batch.applied_by = actor.user_id
    saved = db.get(Setting, ART_SETTING)
    merged = (saved.value if saved and isinstance(saved.value, dict) else {}) | batch.art_mapping
    if saved is None:
        db.add(Setting(key=ART_SETTING, value=merged, updated_by=actor.user_id))
    else:
        saved.value = merged
        saved.updated_by = actor.user_id
    counts = plan.counts()
    audit.record(db, "members.import.applied", actor, object_type="import_batch", object_id=batch.id, details=counts)
    return counts


def discard_batch(db: Session, batch: ImportBatch, version: int, actor: Actor) -> None:
    if batch.version != version:
        raise conflict()
    if batch.status != "analyzed":
        raise bad_request("Nur nicht übernommene Importe können verworfen werden.")
    batch.status = "discarded"
    batch.source_data = None
    db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
    audit.record(db, "members.import.discarded", actor, object_type="import_batch", object_id=batch.id)


def purge_source(db: Session, batch: ImportBatch, version: int, actor: Actor) -> None:
    """Originaldatei eines übernommenen Imports löschen (Löschkonzept); der Ergebnisbericht bleibt."""
    if batch.version != version:
        raise conflict()
    if batch.status != "applied":
        raise bad_request("Die Originaldatei kann nur nach der Übernahme gelöscht werden.")
    if batch.source_data is None:
        raise bad_request("Die Originaldatei ist bereits gelöscht.")
    batch.source_data = None
    audit.record(db, "members.import.source_deleted", actor, object_type="import_batch", object_id=batch.id)


#: Entscheidung OE-17: Hochgeladene WISO-Originaldateien werden 90 Tage nach dem Hochladen gelöscht.
SOURCE_RETENTION = timedelta(days=90)


def source_expires_at(batch: ImportBatch) -> datetime | None:
    """Zeitpunkt der automatischen Löschung der Originaldatei (None, wenn sie schon gelöscht ist)."""
    return batch.created_at + SOURCE_RETENTION if batch.source_data is not None else None


def expire_sources(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Originaldateien nach Ablauf der Frist löschen (OE-17).

    Übernommene Importe behalten Ergebnisbericht und übernommene Daten; nur die Originaldatei entfällt.
    Nie übernommene Importe werden verworfen, weil ihre Vorschau ohne Originaldatei nicht mehr übernommen werden
    kann; dabei entfallen auch die Zeilenwerte der Vorschau.
    """
    cutoff = (now or utcnow()) - SOURCE_RETENTION
    stmt = (
        select(ImportBatch)
        .where(ImportBatch.source_data.is_not(None), ImportBatch.created_at < cutoff)
        .with_for_update(skip_locked=True)
    )
    result = {"source_deleted": 0, "discarded": 0}
    for batch in db.execute(stmt).scalars():
        details = {"reason": "Aufbewahrungsfrist abgelaufen (OE-17)", "days": SOURCE_RETENTION.days}
        if batch.status == "analyzed":
            batch.status = "discarded"
            batch.source_data = None
            db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
            audit.record(
                db,
                "members.import.expired",
                audit.SYSTEM,
                object_type="import_batch",
                object_id=batch.id,
                details=details,
            )
            result["discarded"] += 1
        else:
            batch.source_data = None
            audit.record(
                db,
                "members.import.source_deleted",
                audit.SYSTEM,
                object_type="import_batch",
                object_id=batch.id,
                details=details,
            )
            result["source_deleted"] += 1
    return result


# --------------------------------------------------------------------------------------- Bericht


def report_csv(db: Session, batch: ImportBatch, *, only_problems: bool = False) -> bytes:
    """Ergebnis- bzw. Fehlerbericht je Zeile (UTF-8 mit BOM, Semikolon, Formelschutz)."""
    stmt = select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.line)
    if only_problems:
        stmt = stmt.where(ImportRow.action.in_(("error", "review")))
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(["Zeile", "DBINDEX", "NUMMER", "NACHNAMEFIRMA", "VORNAME", "Ergebnis", "Meldungen", "Geänderte Felder"])
    g = wiso_csv.guard_formula
    for r in db.execute(stmt).scalars():
        messages = " | ".join((f"{m['column']}: " if m.get("column") else "") + str(m["message"]) for m in r.messages)
        w.writerow(
            [
                str(r.line),
                g(r.values.get("DBINDEX", "")),
                g(r.values.get("NUMMER", "")),
                g(r.values.get("NACHNAMEFIRMA", "")),
                g(r.values.get("VORNAME", "")),
                ACTION_LABELS[r.action],
                g(messages),
                ", ".join(r.changes),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def batch_row_counts(db: Session, batch_id: uuid.UUID) -> dict[str, int]:
    return dict(
        db.execute(
            select(ImportRow.action, func.count()).where(ImportRow.batch_id == batch_id).group_by(ImportRow.action)
        ).all()
    )
