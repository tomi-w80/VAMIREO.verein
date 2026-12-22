"""Import „Mitgliederliste“ (CSV, Vorgabe des Vereins vom 22.12.2026): Probelauf und atomare Übernahme.

Gleicher Ablauf und gleiche Sicherungen wie beim WISO-Import (``member_import``): Hochladen erzeugt einen rein
lesenden Probelauf; die Übernahme läuft in einer Transaktion und wird abgelehnt, wenn sich das Ergebnis seit dem
gezeigten Probelauf geändert hätte (Fingerabdruck).

Zuordnung: Ziel ist der Kontakt, der bei einem früheren Import dieser Liste mit derselben Mitgliedsnummer
angelegt wurde. Gehört die Nummer einem anderen Kontakt (z. B. aus dem WISO-Import oder von Hand angelegt), gilt
der Treffer nur nach ausdrücklicher Bestätigung. Ohne Mitgliedsnummer wird immer neu angelegt.

Spalten:
* Stammdaten → Kontakt (nur vorhandene Spalten; leere Werte bedeuten „nicht angegeben“).
* Kategorie → Funktionen im Verein; Zuordnung der Werte im Probelauf (vorhandene Funktion, neu anlegen,
  ignorieren). Bereits zugeordnete Funktionen werden nicht verdoppelt; andere Funktionen bleiben unberührt.
* IBAN → Bankverbindung (geprüft, verschlüsselt). Eine bereits hinterlegte gleiche IBAN wird nicht verdoppelt;
  ungültige IBAN werden mit Hinweis nicht übernommen.
* Spende → zzgl. Betrag einer neuen Beitragszuordnung mit dem im Probelauf gewählten Pooleintrag und Datum der
  ersten Rechnung. Ohne Auswahl entsteht keine Zuordnung. Bestehende Zuordnungen werden nie geändert.

Die IBAN steht nur verschlüsselt in der Datenbank: Die hochgeladene Datei wird verschlüsselt abgelegt (Löschung
nach 90 Tagen, OE-17), Vorschau, Bericht und Quellkennung enthalten sie nur maskiert.
"""

import base64
import csv
import hashlib
import io
import json
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.errors import bad_request, conflict
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import iban as ibandom
from app.domain import member_list_csv as mlc
from app.domain import wiso_csv
from app.models import (
    Contact,
    ContactFunction,
    ContributionType,
    ExternalIdentity,
    ImportBatch,
    ImportRow,
    MemberBankAccount,
    MemberContribution,
    MemberFunction,
)
from app.services import audit, contributions
from app.services import member_bank as banksvc
from app.services import member_functions as fnsvc
from app.services import members as svc
from app.services.audit import Actor
from app.services.member_import import _LOCK_KEY, ACTION_LABELS, MAX_FILE_BYTES, MODE_LABELS, Plan, RowPlan, _store_plan

LINE_KEY = "_line"
#: Pseudospalten im Vergleich
FUNCTION_FIELD = "Kategorie"
BANK_FIELD = "IBAN"
CONTRIBUTION_FIELD = "Beitrag"


class CategoryTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str  # function | create | ignore
    function_id: uuid.UUID | None = None


class ListOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_mapping: dict[str, CategoryTarget] = {}
    contribution_type_id: uuid.UUID | None = None
    next_invoice_date: date | None = None


def _options(batch: ImportBatch) -> ListOptions:
    raw = {k: v for k, v in (batch.options or {}).items() if k != "encrypted"}
    return ListOptions.model_validate(raw)


def _store_options(batch: ImportBatch, opts: ListOptions) -> None:
    batch.options = {"encrypted": True} | opts.model_dump(mode="json")


# ------------------------------------------------------------------------------------------ Planung


@dataclass
class ListRowPlan(RowPlan):
    #: Werte im Klartext (nur im Speicher, nie gespeichert); ``values`` enthält die IBAN maskiert
    raw: dict[str, str] = field(default_factory=dict)
    functions: list[str] = field(default_factory=list)  # Kategorie-Werte, die neu zugeordnet werden
    iban: str | None = None  # normalisierte, gültige IBAN, die neu hinterlegt wird
    contribution: bool = False  # neue Beitragszuordnung

    @property
    def external_id(self) -> str | None:
        return self.raw.get("Mitgliedsnummer", "").strip() or self.values.get("Mitgliedsnummer", "").strip() or None


@dataclass
class ListPlan(Plan):
    options: dict[str, Any] = field(default_factory=dict)

    def fingerprint(self, batch: ImportBatch) -> str:
        payload = {
            "profile": mlc.PROFILE,
            "mode": batch.mode,
            "confirm": batch.confirm_number_matches,
            "options": self.options,
            "rows": [
                [r.line, r.action, str(r.contact_id or ""), r.changes]
                + ([r.functions, bool(r.iban), r.contribution] if isinstance(r, ListRowPlan) else [])
                for r in self.rows
            ],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _context(batch: ImportBatch) -> str:
    return f"import_batches:{batch.id}"


def _source_bytes(batch: ImportBatch) -> bytes:
    if batch.source_data is None:
        raise bad_request("Die Originaldatei dieses Imports ist nicht mehr vorhanden.")
    return base64.b64decode(crypto.decrypt_secret(batch.source_data, _context(batch)))


def _parse(batch: ImportBatch) -> mlc.ParseResult:
    try:
        return mlc.parse(_source_bytes(batch), encoding=wiso_csv.Encoding(batch.encoding))
    except wiso_csv.WisoFormatError as exc:
        raise bad_request(str(exc)) from None


def _text(v: str) -> str | None:
    return v if v.strip() != "" else None


def _contact_values(values: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col, attr in mlc.TEXT_FIELDS:
        if col in values:
            out[attr] = _text(values[col])
    for col, attr in mlc.DATE_FIELDS:
        if col in values:
            out[attr] = mlc.parse_date(values[col])
    return out


def _kind(values: dict[str, str]) -> str:
    return "organization" if values.get("Anrede", "").strip().casefold() in mlc.ORGANIZATION_SALUTATIONS else "person"


def default_category_mapping(db: Session, values: dict[str, int], saved: dict[str, Any]) -> dict[str, Any]:
    """Vorbelegung: bisherige Auswahl, sonst vorhandene Funktion gleichen Namens, sonst „neu anlegen“."""
    out: dict[str, Any] = {}
    for name in values:
        if name in saved:
            out[name] = saved[name]
        elif (fn := fnsvc.find_by_name(db, name)) is not None:
            out[name] = {"action": "function", "function_id": str(fn.id)}
        else:
            out[name] = {"action": "create"}
    return out


def build_plan(db: Session, batch: ImportBatch, parsed: mlc.ParseResult) -> ListPlan:
    opts = _options(batch)
    today = berlin_today()
    by_line: dict[int, list[wiso_csv.Issue]] = defaultdict(list)
    file_issues: list[dict[str, Any]] = []
    for issue in parsed.issues:
        if issue.line is None or issue.line == 1:
            file_issues.append({"severity": issue.severity, "column": issue.column, "message": issue.message})
        else:
            by_line[issue.line].append(issue)

    # Einstellungen prüfen
    ctype: ContributionType | None = None
    if opts.contribution_type_id is not None:
        ctype = db.get(ContributionType, opts.contribution_type_id)
        if ctype is None or not ctype.active:
            file_issues.append(
                {"severity": "error", "column": None, "message": "Der gewählte Eintrag aus dem Pool ist nicht aktiv."}
            )
            ctype = None
    functions: dict[str, MemberFunction | None] = {}
    category_counts: Counter[str] = Counter()
    for r in parsed.rows:
        for name in mlc.categories(r.values.get("Kategorie", "")):
            category_counts[name] += 1
    for name in category_counts:
        mapped = opts.category_mapping.get(name)
        if mapped is None or mapped.action == "ignore":
            continue
        if mapped.action == "function":
            fn = db.get(MemberFunction, mapped.function_id) if mapped.function_id else None
            if fn is None or not fn.active:
                file_issues.append(
                    {
                        "severity": "error",
                        "column": "Kategorie",
                        "message": f"Für „{name}“ ist keine aktive Funktion gewählt.",
                    }
                )
                continue
            functions[name] = fn
        elif mapped.action == "create":
            functions[name] = fnsvc.find_by_name(db, name)  # None: wird bei der Übernahme angelegt
    settings_ok = not any(i["severity"] == "error" for i in file_issues)
    spende_rows = sum(1 for r in parsed.rows if (r.values.get("Spende", "").strip() not in ("", "0", "0,00")))
    if ctype is None and spende_rows:
        file_issues.append(
            {
                "severity": "warning",
                "column": "Spende",
                "message": f"Kein Tarif gewählt: Für {spende_rows} Zeilen mit Spende entsteht keine "
                "Beitragszuordnung. Wählen Sie im Probelauf einen Eintrag aus dem Pool.",
            }
        )

    identities = dict(
        db.execute(
            select(ExternalIdentity.external_id, ExternalIdentity.contact_id).where(
                ExternalIdentity.source == mlc.SOURCE
            )
        ).all()
    )
    numbers: dict[str, uuid.UUID] = dict(db.execute(text("SELECT number, contact_id FROM number_history")).all())
    emails: dict[str, str] = {}
    for email, number in db.execute(select(Contact.email, Contact.number)).all():
        if email:
            emails.setdefault(email.strip().lower(), f"Nummer {number}" if number else "ohne Nummer")
    rng, _ = svc.get_number_range(db)
    number_lines: dict[str, list[int]] = defaultdict(list)
    for r in parsed.rows:
        if r.number:
            number_lines[r.number].append(r.line)

    plans: list[RowPlan] = []
    targets: dict[uuid.UUID, ListRowPlan] = {}
    matched: list[ListRowPlan] = []
    row_lines = set()
    for r in parsed.rows:
        row_lines.add(r.line)
        p = ListRowPlan(line=r.line, values=mlc.mask_values(r.values), action="create", raw=r.values)
        plans.append(p)
        for issue in by_line.get(r.line, []):
            p.msg(issue.message, issue.column, issue.severity)
        if len(lines := number_lines.get(r.number, [])) > 1:
            p.msg(f"Mitgliedsnummer kommt mehrfach vor (Zeilen {', '.join(map(str, lines))})", "Mitgliedsnummer")
        for col, attr in mlc.TEXT_FIELDS:
            if (limit := svc.max_length(Contact, attr)) is not None and len(r.values.get(col, "")) > limit:
                p.msg(f"Wert länger als {limit} Zeichen", col)
        try:
            entry = mlc.parse_date(r.values.get("Beginn der Mitgliedschaft", ""))
            exit_ = mlc.parse_date(r.values.get("Ende der Mitgliedschaft", ""))
            if entry and exit_ and exit_ < entry:
                p.msg("Ende liegt vor dem Beginn der Mitgliedschaft", "Ende der Mitgliedschaft")
        except ValueError:
            entry = exit_ = None
        if any(m["severity"] == "error" for m in p.messages) or not settings_ok:
            p.action = "error"
            continue
        # Ziel bestimmen
        target = identities.get(r.number) if r.number else None
        owner = numbers.get(r.number) if r.number else None
        if target is not None and owner is not None and owner != target:
            p.action = "error"
            p.msg(f"Mitgliedsnummer {r.number} gehört inzwischen zu einem anderen Kontakt", "Mitgliedsnummer")
            continue
        if target is None and owner is not None:
            if not batch.confirm_number_matches:
                p.action = "review"
                p.msg(
                    f"Mitgliedsnummer {r.number} ist bereits vergeben. Zuordnung über die Nummer bestätigen oder "
                    "Zeile prüfen.",
                    "Mitgliedsnummer",
                    "review",
                )
                continue
            target = owner
            p.msg(f"Zuordnung über die Mitgliedsnummer {r.number} (bestätigt)", "Mitgliedsnummer", "info")
        if target is not None:
            if (other := targets.get(target)) is not None:
                p.action = "error"
                p.msg(f"Derselbe Kontakt ist bereits Ziel von Zeile {other.line}", "Mitgliedsnummer")
                continue
            targets[target] = p
            matched.append(p)
            p.contact_id = target
        else:
            if not r.number:
                p.msg(
                    "Ohne Mitgliedsnummer: Ein erneuter Import dieser Liste legt den Eintrag noch einmal an",
                    "Mitgliedsnummer",
                    "warning",
                )
                if rng.auto:
                    p.msg("Mitgliedsnummer wird aus dem Nummernkreis vergeben", "Mitgliedsnummer", "info")
            email = r.values.get("E-Mail", "").strip().lower()
            if email and email in emails:
                p.msg(
                    f"Gleiche E-Mail-Adresse wie bestehender Kontakt ({emails[email]}) – wird nicht zusammengeführt",
                    "E-Mail",
                    "warning",
                )
        _plan_extras(db, p, r.values, functions, opts, ctype, exit_, today)

    for line, issues in sorted(by_line.items()):
        if line in row_lines or all(i.severity != "error" for i in issues):
            continue
        p = ListRowPlan(line=line, values={}, action="error")
        for issue in issues:
            p.msg(issue.message, issue.column, issue.severity)
        plans.append(p)

    _compare(db, batch, matched)
    plans.sort(key=lambda x: x.line)
    return ListPlan(
        rows=plans,
        file_issues=file_issues,
        art_values=dict(category_counts),
        options=opts.model_dump(mode="json"),
    )


def _plan_extras(
    db: Session,
    p: ListRowPlan,
    values: dict[str, str],
    functions: dict[str, MemberFunction | None],
    opts: ListOptions,
    ctype: ContributionType | None,
    exit_date: date | None,
    today: date,
) -> None:
    """Funktionen, Bankverbindung und Beitragszuordnung, die die Übernahme ergänzen würde."""
    cid = p.contact_id
    for name in mlc.categories(values.get("Kategorie", "")):
        if name not in opts.category_mapping:
            p.msg(f"Kategorie „{name}“ ist noch nicht zugeordnet", "Kategorie", "review")
            p.action = "review"
            continue
        if name not in functions:
            continue  # ignorieren
        fn = functions[name]
        if cid is not None and fn is not None and _has_function(db, cid, fn.id, today):
            continue
        p.functions.append(name)
    if p.action == "review":
        return
    raw_iban = values.get("IBAN", "").strip()
    if raw_iban:
        iban = ibandom.normalize(raw_iban)
        if ibandom.check(iban) is None:
            exists = (
                cid is not None
                and db.execute(
                    select(MemberBankAccount.id).where(
                        MemberBankAccount.contact_id == cid, MemberBankAccount.iban_hmac == banksvc.iban_hmac(iban)
                    )
                ).first()
            )
            if not exists:
                p.iban = iban
                if (
                    cid is not None
                    and db.execute(select(MemberBankAccount.id).where(MemberBankAccount.contact_id == cid)).first()
                ):
                    p.msg("Weitere Bankverbindung wird ergänzt; die bisherige bleibt bestehen", "IBAN", "info")
    try:
        spende = mlc.parse_amount(values.get("Spende", "")) or Decimal("0.00")
    except ValueError:
        spende = Decimal("0.00")
    if ctype is None:
        return
    if exit_date is not None and exit_date < today:
        p.msg("Mitgliedschaft beendet: keine Beitragszuordnung", "Ende der Mitgliedschaft", "info")
        return
    if cid is not None:
        current = (
            db.execute(
                select(MemberContribution).where(
                    MemberContribution.contact_id == cid,
                    or_(MemberContribution.valid_to.is_(None), MemberContribution.valid_to >= today),
                )
            )
            .scalars()
            .first()
        )
        if current is not None:
            if current.additional_amount != spende:
                p.msg(
                    f"Beitragszuordnung besteht bereits (zzgl. {current.additional_amount} €) – Spende {spende} € "
                    "wird nicht übernommen; bitte in der Mitgliedsmaske über „Ändern ab …“ anpassen",
                    "Spende",
                    "warning",
                )
            return
    p.contribution = True


def _has_function(db: Session, contact_id: uuid.UUID, function_id: uuid.UUID, today: date) -> bool:
    return (
        db.execute(
            select(ContactFunction.id).where(
                ContactFunction.contact_id == contact_id,
                ContactFunction.function_id == function_id,
                or_(ContactFunction.valid_to.is_(None), ContactFunction.valid_to >= today),
            )
        ).first()
        is not None
    )


def _compare(db: Session, batch: ImportBatch, matched: list[ListRowPlan]) -> None:
    contacts = {
        c.id: c for c in db.execute(select(Contact).where(Contact.id.in_([p.contact_id for p in matched]))).scalars()
    }
    for p in matched:
        if p.action != "create":
            continue  # bereits zur Prüfung vorgemerkt
        assert p.contact_id is not None
        c = contacts[p.contact_id]
        if c.archived_at is not None:
            p.action = "review"
            p.msg("Der vorhandene Kontakt ist archiviert und wird nicht geändert", None, "review")
            continue
        desired = _contact_values(p.raw)
        p.changes = [col for col, attr in (*mlc.TEXT_FIELDS, *mlc.DATE_FIELDS) if col in p.raw
                     and getattr(c, attr) != desired[attr]]  # fmt: skip
        if p.raw.get("Mitgliedsnummer", "").strip() and c.number != p.raw["Mitgliedsnummer"].strip():
            p.changes.append("Mitgliedsnummer")
        if p.functions:
            p.changes.append(FUNCTION_FIELD)
        if p.iban:
            p.changes.append(BANK_FIELD)
        if p.contribution:
            p.changes.append(CONTRIBUTION_FIELD)
        if not p.changes:
            p.action = "unchanged"
        else:
            p.action = {"skip": "skip", "update": "update", "review": "review"}[batch.mode]
            if batch.mode == "review":
                p.msg("Vorhandener Datensatz weicht ab – zur Prüfung vorgemerkt", None, "review")


# ------------------------------------------------------------------------------------ Importvorgang


def create_batch(db: Session, data: bytes, file_name: str, encoding: wiso_csv.Encoding, actor: Actor) -> ImportBatch:
    if len(data) > MAX_FILE_BYTES:
        raise bad_request(f"Die Datei ist größer als {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    if not data:
        raise bad_request("Die Datei ist leer.")
    if data.startswith(b"\xef\xbb\xbf"):
        encoding = wiso_csv.Encoding.UTF8
    try:
        parsed = mlc.parse(data, encoding=encoding)
    except wiso_csv.WisoFormatError as exc:
        raise bad_request(str(exc)) from None
    batch = ImportBatch(
        id=uuid7(),
        profile=mlc.PROFILE,
        file_name=file_name[:255] or "mitgliederliste.csv",
        file_sha256=hashlib.sha256(data).hexdigest(),
        file_size=len(data),
        encoding=encoding.value,
        date_profile=wiso_csv.DateProfile.DE.value,
        had_bom=parsed.had_bom,
        line_ending=parsed.line_ending,
        status="analyzed",
        mode="review",
        confirm_number_matches=False,
        art_mapping={},
        created_by=actor.user_id,
    )
    batch.source_data = crypto.encrypt_secret(base64.b64encode(data).decode(), _context(batch))
    values: Counter[str] = Counter()
    for r in parsed.rows:
        values.update(mlc.categories(r.values.get("Kategorie", "")))
    mapping = default_category_mapping(db, dict(values), {})
    _store_options(batch, ListOptions.model_validate({"category_mapping": mapping}))
    db.add(batch)
    db.flush()
    _store_plan(db, batch, build_plan(db, batch, parsed))
    audit.record(
        db,
        "members.import.uploaded",
        actor,
        object_type="import_batch",
        object_id=batch.id,
        details={"rows": len(parsed.rows), "sha256": batch.file_sha256, "profile": mlc.PROFILE},
    )
    return batch


def reanalyze(
    db: Session,
    batch: ImportBatch,
    version: int,
    *,
    mode: str,
    confirm_number_matches: bool,
    options: dict[str, Any],
) -> None:
    if batch.version != version:
        raise conflict()
    if batch.status != "analyzed":
        raise bad_request("Dieser Import ist abgeschlossen.")
    if mode not in MODE_LABELS:
        raise bad_request("Unbekannter Modus", {"mode": "Unzulässiger Wert"})
    opts = ListOptions.model_validate(options)
    for name, target in opts.category_mapping.items():
        if target.action not in ("function", "create", "ignore") or (
            target.action == "function" and target.function_id is None
        ):
            raise bad_request(f"Unzulässige Zuordnung für „{name}“", {"options": "Unzulässiger Wert"})
    batch.mode = mode
    batch.confirm_number_matches = confirm_number_matches
    _store_options(batch, opts)
    _store_plan(db, batch, build_plan(db, batch, _parse(batch)))


# ------------------------------------------------------------------------------------------ Rechte

#: Was die Übernahme zusätzlich zu ``members.import`` anlegt, verlangt das jeweilige Fachrecht
PERMISSION_LABELS = {
    "members.functions": "„Funktionen pflegen“ (neue Funktionen anlegen)",
    "members.bank.write": "„Bankverbindungen pflegen“ (IBAN übernehmen)",
    "contributions.write": "„Beiträge zuordnen“ (Beitragszuordnung mit Spende)",
}


def required_permissions(db: Session, batch: ImportBatch) -> set[str]:
    """Fachrechte, die die Übernahme des gespeicherten Probelaufs braucht."""
    opts = _options(batch)
    rows = db.execute(
        select(ImportRow.values, ImportRow.changes, ImportRow.action).where(
            ImportRow.batch_id == batch.id, ImportRow.action.in_(("create", "update"))
        )
    ).all()
    needed: set[str] = set()
    if opts.contribution_type_id is not None and rows:
        needed.add("contributions.write")
    creates = {
        n for n, t in opts.category_mapping.items() if t.action == "create" and fnsvc.find_by_name(db, n) is None
    }
    for values, changes, action in rows:
        if values.get("IBAN", "").strip() and (action == "create" or BANK_FIELD in changes):
            needed.add("members.bank.write")
        if creates & set(mlc.categories(values.get("Kategorie", ""))):
            needed.add("members.functions")
    return needed


def missing_permissions_message(missing: set[str]) -> str:
    labels = ", ".join(PERMISSION_LABELS[p] for p in sorted(missing))
    return (
        f"Für diese Übernahme fehlt Ihnen das Recht {labels}. Bitten Sie eine berechtigte Person um die Übernahme "
        "oder passen Sie die Einstellungen an (z. B. Kategorie einer vorhandenen Funktion zuordnen oder ignorieren)."
    )


# ------------------------------------------------------------------------------------------ Übernahme


def _identity(db: Session, batch: ImportBatch, p: ListRowPlan, contact_id: uuid.UUID) -> None:
    if not p.external_id:
        return
    source_values = dict(p.values) | {LINE_KEY: str(p.line)}
    ident = db.execute(
        select(ExternalIdentity).where(
            ExternalIdentity.source == mlc.SOURCE, ExternalIdentity.external_id == p.external_id
        )
    ).scalar_one_or_none()
    if ident is None:
        db.add(
            ExternalIdentity(
                source=mlc.SOURCE,
                external_id=p.external_id,
                contact_id=contact_id,
                source_values=source_values,
                last_batch_id=batch.id,
            )
        )
    else:
        ident.source_values = source_values
        ident.last_batch_id = batch.id


def _apply_row(
    db: Session,
    batch: ImportBatch,
    p: ListRowPlan,
    opts: ListOptions,
    created_functions: dict[str, MemberFunction],
    actor: Actor,
) -> Contact:
    if p.contact_id is None:
        contact = Contact(
            id=uuid7(), created_by=actor.user_id, custom_values={}, last_name="", is_member=True, kind=_kind(p.raw)
        )
        before = {a: None for a in svc.TRACKED} | {"archived": False, "is_member": False}
    else:
        contact = db.execute(select(Contact).where(Contact.id == p.contact_id).with_for_update()).scalar_one()
        before = svc._snapshot(contact)
    for attr, value in _contact_values(p.raw).items():
        setattr(contact, attr, value)
    contact.updated_by = actor.user_id
    if contact not in db:
        db.add(contact)
    number = p.raw.get("Mitgliedsnummer", "").strip()
    if number:
        svc.set_number(db, contact, number, "import")
    elif p.contact_id is None and svc.get_number_range(db)[0].auto:
        svc.set_number(db, contact, svc.next_free_number(db), "auto")
    db.flush()
    svc.record_history(db, contact, before, actor.user_id, import_batch_id=batch.id)
    _identity(db, batch, p, contact.id)

    for name in p.functions:
        target = opts.category_mapping[name]
        fn = db.get(MemberFunction, target.function_id) if target.action == "function" else None
        if fn is None:
            fn = created_functions.get(name.casefold()) or fnsvc.find_by_name(db, name)
        if fn is None:
            fn = fnsvc.save_function(db, None, None, fnsvc.FunctionIn(name=name), actor)
        created_functions[name.casefold()] = fn
        if not _has_function(db, contact.id, fn.id, berlin_today()):
            fnsvc.add_contact_function(
                db, contact, fnsvc.ContactFunctionIn(function_id=fn.id), actor, import_batch_id=batch.id
            )
    if p.iban:
        banksvc.save_account(db, contact, None, None, banksvc.BankAccountIn(iban=p.iban), actor, source="import")
    if p.contribution and opts.contribution_type_id is not None:
        spende = mlc.parse_amount(p.raw.get("Spende", "")) or Decimal("0.00")
        today = berlin_today()
        valid_from = contact.entry_date or opts.next_invoice_date or today
        next_invoice = max(opts.next_invoice_date, valid_from) if opts.next_invoice_date else None
        valid_to = contact.exit_date if contact.exit_date and contact.exit_date >= valid_from else None
        contributions.create_assignment(
            db,
            contact,
            contributions.AssignmentIn(
                contribution_type_id=opts.contribution_type_id,
                additional_amount=spende,
                valid_from=valid_from,
                valid_to=valid_to,
                next_invoice_date=next_invoice,
                note=f"Import Mitgliederliste ({batch.file_name})"[:500],
            ),
            actor,
        )
    return contact


def apply_batch(db: Session, batch: ImportBatch, version: int, analysis_hash: str, actor: Actor) -> dict[str, int]:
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
    opts = _options(batch)
    created: dict[str, MemberFunction] = {}
    for p in plan.rows:
        assert isinstance(p, ListRowPlan)
        if p.action in ("create", "update"):
            contact = _apply_row(db, batch, p, opts, created, actor)
            p.contact_id = contact.id
        elif p.action == "unchanged" and p.contact_id is not None:
            _identity(db, batch, p, p.contact_id)
    _store_plan(db, batch, plan)
    batch.analysis_hash = current
    batch.status = "applied"
    batch.applied_at = utcnow()
    batch.applied_by = actor.user_id
    counts = plan.counts()
    audit.record(db, "members.import.applied", actor, object_type="import_batch", object_id=batch.id, details=counts)
    return counts


# --------------------------------------------------------------------------------------- Bericht


def report_csv(db: Session, batch: ImportBatch, *, only_problems: bool = False) -> bytes:
    stmt = select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.line)
    if only_problems:
        stmt = stmt.where(ImportRow.action.in_(("error", "review")))
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(["Zeile", "Mitgliedsnummer", "Name", "Vorname", "Ergebnis", "Meldungen", "Geänderte Felder"])
    g = wiso_csv.guard_formula
    for r in db.execute(stmt).scalars():
        messages = " | ".join((f"{m['column']}: " if m.get("column") else "") + str(m["message"]) for m in r.messages)
        w.writerow(
            [
                str(r.line),
                g(r.values.get("Mitgliedsnummer", "")),
                g(r.values.get("Name", "")),
                g(r.values.get("Vorname", "")),
                ACTION_LABELS[r.action],
                g(messages),
                ", ".join(r.changes),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
