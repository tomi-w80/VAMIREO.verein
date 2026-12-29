"""Aufnahmeanträge aus dem Mitgliederportal (V-P-02, 0.6.1, docs/KONZEPT_PHASE_0.6.md §4).

Ablauf: Der Antrag wird im Portal gestellt und gilt erst nach der Bestätigung per E-Mail als eingegangen (bei
Minderjährigen durch die gesetzliche Vertretung, W-6). Danach prüft eine Person mit ``portal.applications`` den Antrag,
stellt bei Bedarf eine Rückfrage, nimmt ihn an (legt Mitglied, Beitrag und Bankverbindung an) oder lehnt ihn ab. Es
gibt keine automatische Aufnahme. Die IBAN liegt verschlüsselt beim Antrag und erscheint nie in E-Mails (W-5); das
SEPA-Mandat folgt auf Papier. Der Nachweis für eine Ermäßigung (W-4) liegt verschlüsselt in der Dokumentablage.
"""

import hashlib
import os
import re
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CursorResult, delete, func, or_, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings as get_app_settings
from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import BERLIN, berlin_today, utcnow
from app.domain import contributions as cdom
from app.domain import iban as ibandom
from app.domain import receipt_files
from app.models import (
    ApplicationEvent,
    Contact,
    ContributionType,
    MembershipApplication,
    NumberHistory,
    PaymentTerm,
)
from app.models.portal import APPLICATION_STATUS_LABELS, LEGAL_KIND_LABELS, LEGAL_KINDS, OPEN_APPLICATION_STATUSES
from app.services import audit, clamav, contributions, guardians, member_bank, members, notifications, outbox, portal
from app.services.audit import Actor
from app.services.documents import format_date

PERMISSION = "portal.applications"
PROOF_KINDS = ("pdf", "jpeg", "png")
MAX_PROOF_BYTES = 10_000_000
CONFIRM_VALID = timedelta(hours=24)
QUESTION_VALID = timedelta(days=14)
UNCONFIRMED_RETENTION = timedelta(days=7)
MAX_ENTRY_MONTHS = 6
ADULT_AGE = 18
_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MANDATE_NOTE = (
    "Sie haben die Zahlung per Lastschrift gewählt. Wir senden Ihnen das SEPA-Lastschriftmandat zur Unterschrift zu; "
    "bis es bei uns vorliegt, ziehen wir keine Beiträge ein."
)


# ------------------------------------------------------------------------------------------- Angebot


@dataclass(frozen=True)
class Offer:
    id: uuid.UUID
    name: str
    description: str | None
    amount: Decimal
    interval: str
    interval_label: str
    proof: bool


def offers(db: Session, today: date | None = None) -> list[Offer]:
    """Im Portal wählbare Beiträge (W-3): aktiv, „im Portal anbieten“ und mit einem heute gültigen Betrag."""
    today = today or berlin_today()
    rows = db.execute(
        select(ContributionType)
        .where(
            ContributionType.active.is_(True),
            ContributionType.portal_offered.is_(True),
            ContributionType.kind == "contribution",
        )
        .order_by(func.lower(ContributionType.name))
    ).scalars()
    result: list[Offer] = []
    for t in rows:
        amount = cdom.rate_at(contributions.rates_of(t), today)
        if amount is None:
            continue
        result.append(
            Offer(
                t.id,
                t.name,
                t.description,
                amount,
                t.default_interval,
                cdom.INTERVAL_LABELS.get(t.default_interval, t.default_interval),
                t.portal_proof,
            )
        )
    return result


@dataclass(frozen=True)
class EntryWindow:
    earliest: date
    latest: date
    default: date


def entry_window(today: date | None = None) -> EntryWindow:
    """Gewünschter Eintritt (W-8): frühestens heute, höchstens 6 Monate voraus, vorbelegt mit dem 1. des Folgemonats."""
    today = today or berlin_today()
    first_next = cdom.add_months(today.replace(day=1), 1)
    return EntryWindow(today, cdom.add_months(today, MAX_ENTRY_MONTHS), first_next)


def age_on(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


# ------------------------------------------------------------------------------------------- Antrag


class ApplicationIn(BaseModel):
    """Angaben aus dem Portalformular (W-2). Leere Zeichenketten gelten als „nicht angegeben“."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["person", "organization"] = "person"
    salutation: str | None = Field(default=None, max_length=50)
    title: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=200)
    #: Nachname bzw. Name der Organisation
    last_name: str | None = Field(default=None, max_length=300)
    contact_person: str | None = Field(default=None, max_length=300)
    birth_date: date | None = None
    street: str | None = Field(default=None, max_length=300)
    postal_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)
    remark: str | None = Field(default=None, max_length=2000)
    guardian_name: str | None = Field(default=None, max_length=300)
    guardian_email: str | None = Field(default=None, max_length=320)
    contribution_type_id: uuid.UUID | None = None
    #: Freiwilliger zzgl. Betrag in ganzen Euro (W-3)
    additional_amount: int = Field(default=0, ge=0, le=1_000_000)
    payment_method: Literal["transfer", "direct_debit"] = "transfer"
    iban: str | None = Field(default=None, max_length=50)
    account_holder: str | None = Field(default=None, max_length=200)
    desired_entry: date | None = None
    #: IDs der Rechtstexte, deren Kenntnisnahme bestätigt wurde (W-7)
    accepted_documents: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    form_token: str | None = Field(default=None, max_length=500)
    #: Verstecktes Feld (Honeypot); Menschen lassen es leer
    website: str | None = Field(default=None, max_length=500)


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def is_minor(body: ApplicationIn, today: date) -> bool:
    return body.kind == "person" and body.birth_date is not None and age_on(body.birth_date, today) < ADULT_AGE


def validate(db: Session, body: ApplicationIn, today: date) -> dict[str, str]:
    """Prüft die Angaben (W-2 bis W-8); liefert Fehler je Feld (leer = in Ordnung)."""
    texts = {k: v for k, v in body.model_dump().items() if isinstance(v, str) and k not in ("form_token", "website")}
    errors: dict[str, str] = portal.control_char_errors(texts, {"remark"})
    required = ["last_name", "street", "postal_code", "city", "email"]
    if body.kind == "person":
        required += ["salutation", "first_name"]
        if body.birth_date is None:
            errors["birth_date"] = "Pflichtfeld"
        elif body.birth_date >= today or age_on(body.birth_date, today) > 120:
            errors["birth_date"] = "Bitte ein gültiges Geburtsdatum angeben"
    else:
        required.append("contact_person")
    for f in required:
        if _clean(getattr(body, f)) is None:
            errors[f] = "Pflichtfeld"
    email = _clean(body.email)
    if email and not _EMAIL.fullmatch(email):
        errors["email"] = "Keine gültige E-Mail-Adresse"
    if is_minor(body, today):
        if _clean(body.guardian_name) is None:
            errors["guardian_name"] = "Bei Minderjährigen Pflichtfeld"
        g = _clean(body.guardian_email)
        if g is None:
            errors["guardian_email"] = "Bei Minderjährigen Pflichtfeld"
        elif not _EMAIL.fullmatch(g):
            errors["guardian_email"] = "Keine gültige E-Mail-Adresse"
    offered = {o.id: o for o in offers(db, today)}
    if body.contribution_type_id is None or body.contribution_type_id not in offered:
        errors["contribution_type_id"] = "Bitte einen Beitrag auswählen"
    if body.payment_method == "direct_debit":
        raw = _clean(body.iban)
        if raw is None:
            errors["iban"] = "Bei Lastschrift Pflichtfeld"
        elif msg := ibandom.check(ibandom.normalize(raw)):
            errors["iban"] = msg
    window = entry_window(today)
    if body.desired_entry is None:
        errors["desired_entry"] = "Pflichtfeld"
    elif not window.earliest <= body.desired_entry <= window.latest:
        errors["desired_entry"] = (
            f"Bitte ein Datum zwischen {format_date(window.earliest)} und {format_date(window.latest)} wählen"
        )
    return errors


def current_documents(db: Session, today: date) -> dict[str, Any]:
    docs = {}
    for kind in LEGAL_KINDS:
        doc = portal.current_document(db, kind, today)
        if doc is not None:
            docs[kind] = doc
    return docs


def _reference(db: Session) -> str:
    for _ in range(20):
        ref = "A-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(8))
        if db.scalar(select(MembershipApplication.id).where(MembershipApplication.reference == ref)) is None:
            return ref
    raise RuntimeError("Keine freie Antragsreferenz gefunden")  # pragma: no cover


def _proof_context(app_id: uuid.UUID) -> str:
    return f"application-proof:{app_id}"


def _iban_context(app_id: uuid.UUID) -> str:
    return f"membership_applications:{app_id}"


def _proof_path(key: str) -> Path:
    return Path(get_app_settings().documents_dir) / key


def _store_proof(app_id: uuid.UUID, data: bytes) -> str:
    key = f"antraege/{app_id}.bin"
    target = _proof_path(key)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        fh.write(crypto.encrypt_bytes(data, _proof_context(app_id)))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, target)
    return key


def remove_proof(app: MembershipApplication) -> None:
    if app.proof_storage_key:
        _proof_path(app.proof_storage_key).unlink(missing_ok=True)


def read_proof(app: MembershipApplication) -> bytes:
    if not app.proof_storage_key:
        raise not_found("Zu diesem Antrag gibt es keinen Nachweis.")
    path = _proof_path(app.proof_storage_key)
    if not path.exists():
        raise bad_request("Die Datei des Nachweises ist nicht mehr vorhanden.", code="file_missing")
    data = crypto.decrypt_bytes(path.read_bytes(), _proof_context(app.id))
    if hashlib.sha256(data).hexdigest() != app.proof_sha256:
        raise bad_request("Die Datei des Nachweises ist beschädigt (Prüfsumme stimmt nicht).", code="file_corrupt")
    return data


def _proof_name(name: str, kind: str) -> str:
    base = PureWindowsPath(PurePosixPath(name or "").name).name
    base = re.sub(r"[^\w.\- ]", "_", base).strip(" .")[:150] or "Nachweis"
    ext = {"pdf": ".pdf", "jpeg": ".jpg", "png": ".png"}[kind]
    stem = base.rsplit(".", 1)[0] if "." in base else base
    return f"{stem}{ext}"


def check_proof(data: bytes, file_name: str) -> tuple[str, str]:
    """Prüft den Nachweis (W-4): Dateiart am Inhalt (PDF, JPEG, PNG), Größe, Virenprüfung. Liefert Art und Namen."""
    if len(data) > MAX_PROOF_BYTES:
        raise bad_request("Der Nachweis ist größer als 10 MB.", {"proof": "Höchstens 10 MB"}, code="proof_rejected")
    try:
        kind = receipt_files.detect(data)
    except receipt_files.DocumentFileError:
        kind = ""
    if kind not in PROOF_KINDS:
        raise bad_request(
            "Als Nachweis sind nur PDF, JPEG und PNG erlaubt.", {"proof": "PDF, JPEG oder PNG"}, code="proof_rejected"
        )
    try:
        scan = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        raise bad_request(
            "Der Nachweis kann derzeit nicht geprüft werden. Bitte versuchen Sie es später erneut oder senden Sie den "
            "Antrag ohne Nachweis.",
            {"proof": "Derzeit nicht prüfbar"},
            code="scanner_unavailable",
        ) from None
    if not scan.clean:
        raise bad_request("Die Datei wurde nicht angenommen.", {"proof": "Nicht angenommen"}, code="proof_rejected")
    return kind, _proof_name(file_name, kind)


def _event(
    db: Session, app: MembershipApplication, kind: str, text: str | None = None, user_id: uuid.UUID | None = None
) -> None:
    db.add(ApplicationEvent(id=uuid7(), application_id=app.id, kind=kind, text=text, created_by=user_id))


def display_name(app: MembershipApplication) -> str:
    if app.kind == "organization":
        return app.last_name
    return " ".join(p for p in (app.title, app.first_name, app.last_name) if p)


@dataclass
class SubmitResult:
    """``reason`` ist nur für Protokoll und Tests; der Absender erhält immer dieselbe Antwort."""

    accepted: bool
    reason: str | None = None
    application: MembershipApplication | None = None


def submit(
    db: Session,
    body: ApplicationIn,
    proof: tuple[bytes, str] | None,
    ip: str | None,
    today: date | None = None,
    now: float | None = None,
) -> SubmitResult:
    """Antrag aus dem Portal annehmen. Auffällige Anfragen werden still verworfen; Eingabefehler als 400. Der
    Zählerstand je IP wird in jedem Fall mitgespeichert (der Aufrufer committet auch bei ``accepted=False``).

    Der Antrag ist danach „unbestätigt“; die Bestätigungsmail geht an den Antragsteller bzw. bei Minderjährigen an die
    gesetzliche Vertretung. Der Commit bleibt beim Aufrufer.
    """
    today = today or berlin_today()
    check = portal.check_submission(db, body.form_token, body.website, ip, now)
    if not check.accepted:
        return SubmitResult(False, check.reason)
    errors = validate(db, body, today)
    docs = current_documents(db, today)
    if len(docs) < len(LEGAL_KINDS):
        raise bad_request("Das Portal ist derzeit nicht vollständig eingerichtet.", code="portal_disabled")
    if set(body.accepted_documents) != {d.id for d in docs.values()}:
        errors["accepted_documents"] = (
            "Bitte bestätigen Sie die Kenntnisnahme der aktuellen Fassungen von Satzung, Beitragsordnung und "
            "Datenschutzhinweisen."
        )
    offer = next((o for o in offers(db, today) if o.id == body.contribution_type_id), None)
    if proof is not None and offer is not None and not offer.proof:
        errors["proof"] = "Für diesen Beitrag ist kein Nachweis vorgesehen"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert offer is not None and body.desired_entry is not None
    proof_info = check_proof(*proof) if proof is not None else None

    app_id = uuid7()
    minor = is_minor(body, today)
    # Sicherungspunkt: Scheitert der Versand am Grenzwert je Adresse, bleibt der Zählerstand je IP erhalten.
    savepoint = db.begin_nested()
    iban = ibandom.normalize(body.iban or "") if body.payment_method == "direct_debit" else None
    app = MembershipApplication(
        id=app_id,
        reference=_reference(db),
        status="unconfirmed",
        kind=body.kind,
        salutation=_clean(body.salutation) if body.kind == "person" else None,
        title=_clean(body.title) if body.kind == "person" else None,
        first_name=_clean(body.first_name) if body.kind == "person" else None,
        last_name=_clean(body.last_name) or "",
        contact_person=_clean(body.contact_person) if body.kind == "organization" else None,
        birth_date=body.birth_date if body.kind == "person" else None,
        street=_clean(body.street) or "",
        postal_code=_clean(body.postal_code) or "",
        city=_clean(body.city) or "",
        district=_clean(body.district),
        email=_clean(body.email) or "",
        phone=_clean(body.phone),
        remark=_clean(body.remark),
        guardian_name=_clean(body.guardian_name) if minor else None,
        guardian_email=_clean(body.guardian_email) if minor else None,
        contribution_type_id=offer.id,
        additional_amount=Decimal(body.additional_amount).quantize(Decimal("0.01")),
        payment_method=body.payment_method,
        iban_encrypted=crypto.encrypt_secret(iban, _iban_context(app_id)) if iban else None,
        iban_masked=ibandom.mask(iban) if iban else None,
        account_holder=_clean(body.account_holder) if iban else None,
        desired_entry=body.desired_entry,
        acknowledgements=[
            {"kind": k, "label": LEGAL_KIND_LABELS[k], "id": str(d.id), "version": d.version_label, "sha256": d.sha256}
            for k, d in docs.items()
        ],
        acknowledged_at=utcnow(),
    )
    db.add(app)
    db.flush()
    stored: str | None = None
    try:
        if proof_info is not None and proof is not None:
            kind, name = proof_info
            stored = _store_proof(app_id, proof[0])
            app.proof_storage_key, app.proof_file_name, app.proof_kind = stored, name, kind
            app.proof_size, app.proof_sha256 = len(proof[0]), hashlib.sha256(proof[0]).hexdigest()
        _event(db, app, "submitted")
        recipient = app.guardian_email if minor and app.guardian_email else app.email
        try:
            token = portal.issue_verification(db, "application", recipient, app.id, CONFIRM_VALID)
        except portal.RateLimited:
            savepoint.rollback()
            if stored:
                _proof_path(stored).unlink(missing_ok=True)
            return SubmitResult(False, "rate_mail")
        context: dict[str, str | None] = {
            "name": app.guardian_name if minor else display_name(app),
            "antragsteller": display_name(app),
            "referenz": app.reference,
            "portallink": portal.link(db, "bestaetigen", token),
        }
        outbox.queue_mail(
            db,
            "portal_antrag_zustimmung" if minor else "portal_antrag_bestaetigen",
            recipient,
            context,
            ("membership_application", str(app.id)),
            idempotency_key=f"application-confirm:{app.id}",
        )
        audit.record(
            db,
            "portal.application.submitted",
            Actor(None, ip),
            object_type="membership_application",
            object_id=app.id,
            details={"minor": minor, "payment_method": app.payment_method, "proof": stored is not None},
        )
        db.flush()
    except BaseException:
        if stored:
            _proof_path(stored).unlink(missing_ok=True)
        raise
    savepoint.commit()
    return SubmitResult(True, None, app)


def _get(db: Session, app_id: uuid.UUID | None, *, for_update: bool = False) -> MembershipApplication | None:
    if app_id is None:
        return None
    stmt = select(MembershipApplication).where(MembershipApplication.id == app_id)
    return db.execute(stmt.with_for_update() if for_update else stmt).scalar_one_or_none()


def _internal_link(db: Session, app: MembershipApplication) -> str:
    from app.services.settings import get_system_settings

    return f"{get_system_settings(db).app_base_url}/app/mitglieder/antraege/{app.id}"


def _notify_staff(db: Session, app: MembershipApplication, text: str, dedup: str) -> None:
    users = notifications.users_with_permission(db, PERMISSION)
    notifications.notify(
        db,
        [u.id for u in users],
        type="portal_antrag",
        text=text,
        dedup_key=dedup,
        link=f"/mitglieder/antraege/{app.id}",
    )


def confirm(db: Session, token: str) -> MembershipApplication | None:
    """Bestätigungslink einlösen: Der Antrag gilt als eingegangen (Double-Opt-in). Ungültig/abgelaufen: None."""
    v = portal.consume_verification(db, "application", token)
    app = _get(db, v.subject_id if v else None, for_update=True)
    if app is None or app.status != "unconfirmed":
        return None
    app.status, app.confirmed_at = "received", utcnow()
    _event(db, app, "confirmed")
    _notify_staff(db, app, f"Neuer Aufnahmeantrag {app.reference} aus dem Mitgliederportal.", f"application:{app.id}")
    ctx: dict[str, str | None] = {"name": display_name(app), "referenz": app.reference}
    outbox.queue_mail(
        db,
        "portal_antrag_eingang",
        app.email,
        ctx,
        ("membership_application", str(app.id)),
        idempotency_key=f"application-received:{app.id}",
    )
    if app.guardian_email and app.guardian_email.lower() != app.email.lower():
        outbox.queue_mail(
            db,
            "portal_antrag_eingang",
            app.guardian_email,
            {"name": app.guardian_name, "referenz": app.reference},
            ("membership_application", str(app.id)),
            idempotency_key=f"application-received-guardian:{app.id}",
        )
    box = portal.get_settings(db).notification_address
    if box:
        outbox.queue_mail(
            db,
            "portal_antrag_intern",
            str(box),
            {"referenz": app.reference, "link": _internal_link(db, app)},
            ("membership_application", str(app.id)),
            idempotency_key=f"application-box:{app.id}",
        )
    audit.record(
        db, "portal.application.confirmed", audit.SYSTEM, object_type="membership_application", object_id=app.id
    )
    db.flush()
    return app


# ------------------------------------------------------------------------------------- Rückfragen


def _last_question(db: Session, app: MembershipApplication) -> str | None:
    return db.scalar(
        select(ApplicationEvent.text)
        .where(ApplicationEvent.application_id == app.id, ApplicationEvent.kind == "question")
        .order_by(ApplicationEvent.created_at.desc())
        .limit(1)
    )


def question_for(db: Session, token: str) -> tuple[MembershipApplication, str] | None:
    """Offene Rückfrage zu einem Antwortlink, ohne ihn einzulösen."""
    v = portal.peek_verification(db, "question", token)
    app = _get(db, v.subject_id if v else None)
    if app is None or app.status != "question":
        return None
    return app, _last_question(db, app) or ""


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=200)
    text: str | None = Field(default=None, max_length=4000)
    withdraw: bool = False


def answer(db: Session, body: AnswerIn) -> MembershipApplication | None:
    """Antwort auf eine Rückfrage oder Rückzug des Antrags durch den Antragsteller (Link einmal nutzbar)."""
    text = _clean(body.text)
    if not body.withdraw and text is None:
        raise bad_request("Bitte geben Sie eine Antwort ein.", {"text": "Pflichtfeld"})
    if portal.has_control_chars(text, multiline=True):
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"text": portal.CONTROL_CHAR_MESSAGE})
    if not question_for(db, body.token):
        return None
    v = portal.consume_verification(db, "question", body.token)
    app = _get(db, v.subject_id if v else None, for_update=True)
    if app is None or app.status != "question":
        return None
    if body.withdraw:
        app.status, app.decided_at, app.decided_by = "withdrawn", utcnow(), None
        app.decision_note = "Vom Antragsteller im Portal zurückgezogen."
        _event(db, app, "withdrawn", text)
        message = f"Aufnahmeantrag {app.reference} wurde vom Antragsteller zurückgezogen."
    else:
        app.status = "in_review"
        _event(db, app, "answer", text)
        message = f"Antwort auf die Rückfrage zum Aufnahmeantrag {app.reference}."
    _notify_staff(db, app, message, f"application-answer:{app.id}:{utcnow().isoformat()}")
    audit.record(
        db,
        "portal.application.withdrawn" if body.withdraw else "portal.application.answered",
        audit.SYSTEM,
        object_type="membership_application",
        object_id=app.id,
    )
    db.flush()
    return app


# ------------------------------------------------------------------------------- Interne Bearbeitung


def get_application(db: Session, app_id: uuid.UUID, *, for_update: bool = False) -> MembershipApplication:
    app = _get(db, app_id, for_update=for_update)
    if app is None or app.status == "unconfirmed":
        raise not_found("Antrag nicht gefunden.")
    return app


def list_applications(db: Session, status: str | None = None) -> list[MembershipApplication]:
    stmt = select(MembershipApplication).where(MembershipApplication.status != "unconfirmed")
    if status == "open":
        stmt = stmt.where(MembershipApplication.status.in_(OPEN_APPLICATION_STATUSES))
    elif status:
        stmt = stmt.where(MembershipApplication.status == status)
    return list(db.execute(stmt.order_by(MembershipApplication.confirmed_at.desc())).scalars())


def open_count(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(MembershipApplication)
            .where(MembershipApplication.status.in_(OPEN_APPLICATION_STATUSES))
        )
        or 0
    )


def events(db: Session, app: MembershipApplication) -> list[ApplicationEvent]:
    return list(
        db.execute(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == app.id)
            .order_by(ApplicationEvent.created_at, ApplicationEvent.id)
        ).scalars()
    )


@dataclass
class Duplicate:
    contact: Contact
    reasons: list[str] = field(default_factory=list)


def duplicates(db: Session, app: MembershipApplication) -> list[Duplicate]:
    """Hinweise auf mögliche Dubletten (wie V-I-04): gleiche E-Mail, gleicher Name mit Geburtsdatum, gleiche Anschrift
    mit Namen. Keine automatische Zusammenführung."""
    conds = [func.lower(Contact.email) == app.email.lower()]
    if app.birth_date and app.first_name:
        conds.append(
            (func.lower(Contact.last_name) == app.last_name.lower())
            & (func.lower(Contact.first_name) == app.first_name.lower())
            & (Contact.birth_date == app.birth_date)
        )
    conds.append(
        (func.lower(Contact.last_name) == app.last_name.lower())
        & (func.lower(Contact.street) == app.street.lower())
        & (Contact.postal_code == app.postal_code)
    )
    rows = db.execute(
        select(Contact).where(Contact.anonymized_at.is_(None), or_(*conds)).order_by(Contact.last_name).limit(10)
    ).scalars()
    result: list[Duplicate] = []
    for c in rows:
        d = Duplicate(c)
        if (c.email or "").lower() == app.email.lower():
            d.reasons.append("gleiche E-Mail-Adresse")
        if (
            app.birth_date
            and c.birth_date == app.birth_date
            and (c.first_name or "").lower() == (app.first_name or "").lower()
            and c.last_name.lower() == app.last_name.lower()
        ):
            d.reasons.append("gleicher Name und Geburtsdatum")
        if (c.street or "").lower() == app.street.lower() and c.postal_code == app.postal_code:
            d.reasons.append("gleiche Anschrift")
        result.append(d)
    return result


def suggest_number(db: Session) -> str | None:
    """Nächste Nummer aus dem Nummernkreis als Vorschlag, ohne sie zu vergeben (W-15). None = Vergabe von Hand."""
    rng, _ = members.get_number_range(db)
    if not rng.auto:
        return None
    highest = members.highest_number(db, rng)
    n = max(rng.next, highest + 1 if highest is not None else 1)
    while db.get(NumberHistory, rng.format(n)) is not None:
        n += 1
    return rng.format(n)


def _check(app: MembershipApplication, version: int, allowed: tuple[str, ...]) -> None:
    if app.version != version:
        raise conflict()
    if app.status not in allowed:
        raise bad_request(
            f"Im Status „{APPLICATION_STATUS_LABELS[app.status]}“ ist das nicht möglich.", code="application_state"
        )


def start_review(db: Session, app: MembershipApplication, version: int, actor: Actor) -> None:
    _check(app, version, ("received",))
    app.status = "in_review"
    _event(db, app, "review", None, actor.user_id)
    audit.record(db, "portal.application.review", actor, object_type="membership_application", object_id=app.id)
    db.flush()


def ask(db: Session, app: MembershipApplication, version: int, text: str, actor: Actor) -> None:
    """Rückfrage per E-Mail mit Antwortlink (14 Tage); der Antrag wartet auf die Antwort."""
    text = text.strip()
    if not text:
        raise bad_request("Bitte geben Sie die Rückfrage ein.", {"text": "Pflichtfeld"})
    _check(app, version, ("received", "in_review"))
    token = portal.issue_verification(db, "question", app.email, app.id, QUESTION_VALID, limited=False)
    app.status = "question"
    _event(db, app, "question", text, actor.user_id)
    outbox.queue_mail(
        db,
        "portal_antrag_rueckfrage",
        app.email,
        {
            "name": display_name(app),
            "referenz": app.reference,
            "nachricht": text,
            "portallink": portal.link(db, "rueckfrage", token),
        },
        ("membership_application", str(app.id)),
        idempotency_key=f"application-question:{app.id}:{uuid7()}",
        created_by_user_id=actor.user_id,
    )
    audit.record(db, "portal.application.question", actor, object_type="membership_application", object_id=app.id)
    db.flush()


class AcceptIn(BaseModel):
    """Annahme: Angaben aus dem Antrag sind vorbelegt und hier änderbar (W-15)."""

    model_config = ConfigDict(extra="forbid")
    version: int
    salutation: str | None = Field(default=None, max_length=50)
    title: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=200)
    last_name: str = Field(min_length=1, max_length=300)
    contact_person: str | None = Field(default=None, max_length=300)
    birth_date: date | None = None
    street: str | None = Field(default=None, max_length=300)
    postal_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)
    #: Leer: Nummer automatisch aus dem Nummernkreis (W-15)
    number: str | None = Field(default=None, max_length=50)
    entry_date: date
    contribution_type_id: uuid.UUID
    additional_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    payment_term_id: uuid.UUID | None = None
    #: Bei Lastschrift die IBAN aus dem Antrag als Bankverbindung anlegen
    create_bank_account: bool = True


def accept(db: Session, app: MembershipApplication, body: AcceptIn, actor: Actor) -> Contact:
    """Antrag annehmen: Mitglied, Beitrag ab Eintritt und ggf. Bankverbindung anlegen; Mitteilung ohne Bankdaten.
    Bei Lastschrift entsteht kein Mandat: Es folgt auf Papier und wird von Hand erfasst (W-5)."""
    _check(app, body.version, ("received", "in_review"))
    if _clean(body.number) is None and suggest_number(db) is None:
        raise bad_request(
            "Bitte eine Mitgliedsnummer eingeben; die automatische Vergabe ist ausgeschaltet.",
            {"number": "Pflichtfeld"},
        )
    if body.payment_term_id is not None and db.get(PaymentTerm, body.payment_term_id) is None:
        raise bad_request("Bitte prüfen Sie die Auswahl.", {"payment_term_id": "Nicht vorhanden"})
    notes = [f"Aufgenommen über das Mitgliederportal, Antrag {app.reference}."]
    if app.guardian_name:
        notes.append(f"Gesetzliche Vertretung: {app.guardian_name} ({app.guardian_email}).")
    if app.remark:
        notes.append(f"Bemerkung im Antrag: {app.remark}")
    persons = []
    if app.kind == "organization" and _clean(body.contact_person):
        persons.append(members.ContactPersonIn(is_primary=True, last_name=_clean(body.contact_person)))
    number = _clean(body.number)
    contact_in = members.ContactIn(
        kind=app.kind,
        is_member=True,
        number=number,
        assign_number=number is None,
        salutation=body.salutation if app.kind == "person" else None,
        title=body.title if app.kind == "person" else None,
        last_name=body.last_name,
        first_name=body.first_name if app.kind == "person" else None,
        street=body.street,
        postal_code=body.postal_code,
        city=body.city,
        district=body.district,
        email=body.email,
        phone1=body.phone,
        birth_date=body.birth_date if app.kind == "person" else None,
        entry_date=body.entry_date,
        notes="\n".join(notes),
        contact_persons=persons,
    )
    contact = members.create_contact(db, contact_in, actor)
    contributions.create_assignment(
        db,
        contact,
        contributions.AssignmentIn(
            contribution_type_id=body.contribution_type_id,
            additional_amount=body.additional_amount,
            valid_from=body.entry_date,
            payment_term_id=body.payment_term_id,
        ),
        actor,
    )
    if app.guardian_name:
        # 0.7.5 (I-4): Vertretung aus dem Antrag; ihre Bestätigung des Antrags gilt als Zustimmung (W-6)
        confirmed = app.confirmed_at.astimezone(BERLIN).date() if app.confirmed_at else None
        guardians.from_application(db, contact, app.guardian_name, app.guardian_email, confirmed, actor)
    if app.payment_method == "direct_debit" and body.create_bank_account and app.iban_encrypted:
        iban = crypto.decrypt_secret(app.iban_encrypted, _iban_context(app.id))
        member_bank.save_account(
            db,
            contact,
            None,
            None,
            member_bank.BankAccountIn(
                iban=iban, account_holder=app.account_holder or display_name(app), valid_from=body.entry_date
            ),
            actor,
            source="portal",
        )
    app.status, app.decided_at, app.decided_by, app.contact_id = "accepted", utcnow(), actor.user_id, contact.id
    _event(db, app, "accepted", None, actor.user_id)
    recipient = _clean(body.email) or app.email
    outbox.queue_mail(
        db,
        "portal_antrag_annahme",
        recipient,
        {
            "name": " ".join(p for p in (body.title, body.first_name, body.last_name) if p)
            if app.kind == "person"
            else body.last_name,
            "referenz": app.reference,
            "mitgliedsnummer": contact.number,
            "eintritt": format_date(body.entry_date),
            "mandatshinweis": MANDATE_NOTE if app.payment_method == "direct_debit" else None,
        },
        ("membership_application", str(app.id)),
        idempotency_key=f"application-accepted:{app.id}",
        created_by_user_id=actor.user_id,
    )
    audit.record(
        db,
        "portal.application.accepted",
        actor,
        object_type="membership_application",
        object_id=app.id,
        details={"contact": str(contact.id), "number": contact.number},
    )
    db.flush()
    return contact


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    #: Interne Begründung (nicht an den Antragsteller)
    reason: str = Field(max_length=2000)
    #: Mitteilung an den Antragsteller (optional, erscheint in der E-Mail)
    message: str | None = Field(default=None, max_length=4000)


def reject(db: Session, app: MembershipApplication, body: RejectIn, actor: Actor) -> None:
    reason = body.reason.strip()
    if not reason:
        raise bad_request("Bitte geben Sie eine Begründung an.", {"reason": "Pflichtfeld"})
    _check(app, body.version, OPEN_APPLICATION_STATUSES)
    message = _clean(body.message)
    app.status, app.decided_at, app.decided_by, app.decision_note = "rejected", utcnow(), actor.user_id, reason
    _event(db, app, "rejected", message, actor.user_id)
    outbox.queue_mail(
        db,
        "portal_antrag_ablehnung",
        app.email,
        {"name": display_name(app), "referenz": app.reference, "nachricht": message},
        ("membership_application", str(app.id)),
        idempotency_key=f"application-rejected:{app.id}",
        created_by_user_id=actor.user_id,
    )
    audit.record(db, "portal.application.rejected", actor, object_type="membership_application", object_id=app.id)
    db.flush()


class WithdrawIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    note: str = Field(max_length=2000)


def mark_withdrawn(db: Session, app: MembershipApplication, body: WithdrawIn, actor: Actor) -> None:
    """Rückzug, den der Antragsteller dem Verein auf anderem Weg mitgeteilt hat (keine E-Mail)."""
    note = body.note.strip()
    if not note:
        raise bad_request("Bitte geben Sie an, wie der Rückzug mitgeteilt wurde.", {"note": "Pflichtfeld"})
    _check(app, body.version, OPEN_APPLICATION_STATUSES)
    app.status, app.decided_at, app.decided_by, app.decision_note = "withdrawn", utcnow(), actor.user_id, note
    _event(db, app, "withdrawn", None, actor.user_id)
    audit.record(db, "portal.application.withdrawn", actor, object_type="membership_application", object_id=app.id)
    db.flush()


def proof_logged(db: Session, app: MembershipApplication, actor: Actor) -> bytes:
    data = read_proof(app)
    _event(db, app, "proof_viewed", None, actor.user_id)
    audit.record(db, "portal.application.proof_viewed", actor, object_type="membership_application", object_id=app.id)
    db.flush()
    return data


def reveal_iban(app: MembershipApplication) -> str | None:
    if app.iban_encrypted is None:
        return None
    return crypto.decrypt_secret(app.iban_encrypted, _iban_context(app.id))


# ------------------------------------------------------------------------------------------ Aufräumen


def cleanup_unconfirmed(db: Session, now: datetime | None = None) -> int:
    """Unbestätigte Anträge nach 7 Tagen löschen, mitsamt Nachweis-Datei (W-13)."""
    limit = (now or utcnow()) - UNCONFIRMED_RETENTION
    old = list(
        db.execute(
            select(MembershipApplication).where(
                MembershipApplication.status == "unconfirmed", MembershipApplication.created_at < limit
            )
        ).scalars()
    )
    if not old:
        return 0
    deleted = cast(
        "CursorResult[Any]",
        db.execute(delete(MembershipApplication).where(MembershipApplication.id.in_([a.id for a in old]))),
    ).rowcount
    db.flush()
    for app in old:
        remove_proof(app)
    return deleted or 0
