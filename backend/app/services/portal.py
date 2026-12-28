"""Mitgliederportal, Grundgerüst (0.6.0, OE-07, docs/KONZEPT_PHASE_0.6.md §2 und §3).

Enthält die Portal-Einstellungen (Schalter, Texte, Grenzwerte), die Rechtstexte in Fassungen, die Voraussetzungen für
das Einschalten und die Bausteine des Missbrauchsschutzes: Formular-Token mit Mindestausfüllzeit, verstecktes Feld,
Anfragebegrenzung und E-Mail-Bestätigung mit Einmal-Token. Externe Dienste (CAPTCHA o. Ä.) werden nicht verwendet
(TA-G02). Das Portal ist nach der Installation ausgeschaltet; die Anwendung schaltet es nie selbst ein.
"""

import hashlib
import hmac
import secrets
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, cast

from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.orm import Session

from app.core.crypto import hmac_hex
from app.core.time import berlin_today, utcnow
from app.models import LegalDocument, PortalRateEvent, PortalVerification, Setting, SmtpConfig
from app.models.portal import LEGAL_KIND_LABELS, LEGAL_KINDS, VERIFICATION_PURPOSES

_KEY = "portal"
#: Pfad des Portals auf der bestehenden Adresse (W-1)
PUBLIC_PATH = "/portal/"
MAX_LEGAL_SIZE = 10_000_000
FORM_TOKEN_MAX_AGE = 2 * 3600
VERIFICATION_RETENTION = timedelta(days=7)
RATE_EVENT_RETENTION = timedelta(days=2)


class PortalError(ValueError):
    """Fachlicher Fehler; die Meldung richtet sich an die Benutzer."""


class RateLimited(Exception):
    """Grenzwert erreicht. Im Portal wird der Grund nicht genannt."""


def _text(v: str) -> str:
    # Zeilenumbrüche bleiben, Leerzeichen am Rand und überzählige Leerzeilen entfallen
    lines = [line.rstrip() for line in v.replace("\r\n", "\n").split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


class PortalSettings(BaseModel):
    enabled: bool = False
    #: Begrüßungstext auf der Startseite des Portals
    intro_text: str = Field(default="", max_length=4000)
    #: Ergänzung zum Impressum, z. B. inhaltlich verantwortliche Person; Grundangaben kommen aus Sys → Organisation
    imprint_extra: str = Field(default="", max_length=10000)
    #: Sammelpostfach des Vereins für Hinweise auf neue Anträge (W-12, genutzt ab 0.6.1)
    notification_address: EmailStr | None = None
    #: Mindestausfüllzeit eines Formulars in Sekunden
    min_fill_seconds: int = Field(default=5, ge=2, le=120)
    #: Anträge je IP-Adresse und Stunde
    submissions_per_hour_per_ip: int = Field(default=5, ge=1, le=100)
    #: Bestätigungsmails je E-Mail-Adresse und Tag
    mails_per_day_per_address: int = Field(default=3, ge=1, le=20)

    @field_validator("intro_text", "imprint_extra")
    @classmethod
    def _clean(cls, v: str) -> str:
        return _text(v)


def get_settings(db: Session) -> PortalSettings:
    row = db.get(Setting, _KEY)
    data = row.value if row and isinstance(row.value, dict) else {}
    return PortalSettings.model_validate({k: v for k, v in data.items() if k in PortalSettings.model_fields})


def get_settings_version(db: Session) -> int:
    row = db.get(Setting, _KEY)
    return row.version if row else 0


def save_settings(db: Session, new: PortalSettings, user_id: uuid.UUID | None) -> Setting:
    row = db.get(Setting, _KEY)
    if row is None:
        row = Setting(key=_KEY, value=new.model_dump(mode="json"), updated_by=user_id)
        db.add(row)
    else:
        row.value = new.model_dump(mode="json")
        row.updated_by = user_id
    db.flush()
    return row


def is_enabled(db: Session) -> bool:
    return get_settings(db).enabled


# --------------------------------------------------------------------------- Rechtstexte


def current_document(db: Session, kind: str, today: date | None = None) -> LegalDocument | None:
    """Gültige Fassung: spätestes „gültig ab“ bis heute, nicht zurückgezogen."""
    today = today or berlin_today()
    return db.execute(
        select(LegalDocument)
        .where(LegalDocument.kind == kind, LegalDocument.valid_from <= today, LegalDocument.withdrawn_at.is_(None))
        .order_by(LegalDocument.valid_from.desc(), LegalDocument.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def list_documents(db: Session) -> list[LegalDocument]:
    return list(
        db.execute(select(LegalDocument).order_by(LegalDocument.kind, LegalDocument.valid_from.desc())).scalars()
    )


def _filename(name: str, kind: str) -> str:
    base = PureWindowsPath(PurePosixPath(name or "").name).name.strip()
    base = "".join(ch for ch in base if ch.isprintable() and ch not in '"\\/')[:150]
    if not base.lower().endswith(".pdf"):
        base = f"{LEGAL_KIND_LABELS[kind]}.pdf" if not base else f"{base}.pdf"
    return base


def check_pdf(data: bytes) -> None:
    if not data:
        raise PortalError("Die Datei ist leer.")
    if len(data) > MAX_LEGAL_SIZE:
        raise PortalError("Die Datei darf höchstens 10 MB groß sein.")
    if not data.startswith(b"%PDF-"):
        raise PortalError("Bitte eine PDF-Datei hochladen.")


def add_document(
    db: Session,
    kind: str,
    version_label: str,
    valid_from: date,
    filename: str,
    data: bytes,
    user_id: uuid.UUID | None,
) -> LegalDocument:
    if kind not in LEGAL_KINDS:
        raise PortalError("Unbekannte Art des Rechtstexts.")
    label = " ".join(version_label.split())
    if not label:
        raise PortalError("Bitte die Fassung bezeichnen, z. B. „Fassung vom 12.03.2027“.")
    check_pdf(data)
    latest = db.execute(
        select(func.max(LegalDocument.valid_from)).where(
            LegalDocument.kind == kind, LegalDocument.withdrawn_at.is_(None)
        )
    ).scalar_one_or_none()
    if latest is not None and valid_from <= latest:
        raise PortalError(
            f"Eine neue Fassung muss später gelten als die letzte ({latest.strftime('%d.%m.%Y')}). "
            "Eine noch nicht gültige Fassung kann zurückgezogen werden."
        )
    doc = LegalDocument(
        kind=kind,
        version_label=label[:100],
        valid_from=valid_from,
        filename=_filename(filename, kind),
        content=data,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        created_by=user_id,
    )
    db.add(doc)
    db.flush()
    return doc


def withdraw_document(db: Session, doc: LegalDocument, reason: str, user_id: uuid.UUID | None) -> None:
    reason = " ".join(reason.split())
    if not reason:
        raise PortalError("Bitte einen Grund angeben.")
    if doc.withdrawn_at is not None:
        raise PortalError("Diese Fassung ist bereits zurückgezogen.")
    if doc.valid_from <= berlin_today():
        raise PortalError("Eine bereits gültige Fassung kann nicht zurückgezogen werden; laden Sie eine neue hoch.")
    doc.withdrawn_at = utcnow()
    doc.withdrawn_by = user_id
    doc.withdrawn_reason = reason[:500]
    db.flush()


# --------------------------------------------------------------------------- Voraussetzungen


def missing_requirements(db: Session) -> list[str]:
    """Was fehlt, damit das Portal eingeschaltet werden kann (W-14). Leere Liste = bereit."""
    from app.services import organization
    from app.services.settings import get_system_settings

    missing: list[str] = []
    org = organization.get_organization(db)
    if org.name == organization.DEFAULT_NAME:
        missing.append("Name des Vereins (Sys → Organisation)")
    if not (org.street and org.postal_code and org.city):
        missing.append("Anschrift des Vereins für das Impressum (Sys → Organisation)")
    if not org.email:
        missing.append("E-Mail-Adresse des Vereins für das Impressum (Sys → Organisation)")
    if not org.representatives:
        missing.append("Vertretungsberechtigte Person für das Impressum (Sys → Organisation)")
    for kind in LEGAL_KINDS:
        if current_document(db, kind) is None:
            missing.append(f"Gültige Fassung: {LEGAL_KIND_LABELS[kind]}")
    if not get_system_settings(db).app_base_url:
        missing.append("Öffentliche Adresse der Anwendung für Links in E-Mails (Sys → System → Einstellungen)")
    smtp = db.get(SmtpConfig, 1)
    if smtp is None or not smtp.enabled:
        missing.append("E-Mail-Versand eingeschaltet (Sys → E-Mail-Versand)")
    return missing


# --------------------------------------------------------------------------- Eingaben aus dem Internet

CONTROL_CHAR_MESSAGE = "Enthält unzulässige Steuerzeichen"


def has_control_chars(value: str | None, *, multiline: bool = False) -> bool:
    """Steuerzeichen (außer Zeilenumbruch und Tabulator in mehrzeiligen Feldern) sind in Portal-Eingaben unzulässig.

    Sie würden sonst in Stammdaten, E-Mails, PDF und SEPA-Dateien (XML erlaubt sie nicht) weitergereicht (0.6.3).
    """
    if not value:
        return False
    allowed = {"\n", "\r", "\t"} if multiline else set()
    return any((ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029") and c not in allowed for c in value)


def control_char_errors(
    values: Mapping[str, str | None], multiline: set[str] | frozenset[str] = frozenset()
) -> dict[str, str]:
    """Fehler je Feld für Werte mit Steuerzeichen."""
    return {k: CONTROL_CHAR_MESSAGE for k, v in values.items() if has_control_chars(v, multiline=k in multiline)}


# --------------------------------------------------------------------------- Missbrauchsschutz


def issue_form_token(now: float | None = None) -> str:
    """Signierter Zeitstempel; belegt, dass das Formular vorher abgerufen wurde (ohne Speicherung)."""
    issued = int(now if now is not None else time.time())
    return f"{issued}.{hmac_hex('portal-form-token', str(issued))[:32]}"


def check_form_token(token: str | None, min_seconds: int, now: float | None = None) -> str | None:
    """Fehlercode oder None. Zu schnell ausgefüllt, zu alt oder gefälscht wird abgelehnt."""
    if not token or "." not in token:
        return "missing"
    issued_raw, sig = token.split(".", 1)
    if not issued_raw.isdigit() or not hmac.compare_digest(sig, hmac_hex("portal-form-token", issued_raw)[:32]):
        return "invalid"
    age = (now if now is not None else time.time()) - int(issued_raw)
    if age < min_seconds:
        return "too_fast"
    if age > FORM_TOKEN_MAX_AGE:
        return "expired"
    return None


def _key(action: str, key: str) -> str:
    return hmac_hex("portal-rate", f"{action}:{key.strip().lower()}")


def hit(db: Session, action: str, key: str, limit: int, window: timedelta) -> bool:
    """Zählt ein Ereignis, sofern der Grenzwert im Zeitfenster noch nicht erreicht ist. False = abgelehnt."""
    key_hmac = _key(action, key)
    since = utcnow() - window
    count = db.execute(
        select(func.count())
        .select_from(PortalRateEvent)
        .where(
            PortalRateEvent.action == action,
            PortalRateEvent.key_hmac == key_hmac,
            PortalRateEvent.created_at >= since,
        )
    ).scalar_one()
    if count >= limit:
        return False
    db.add(PortalRateEvent(action=action, key_hmac=key_hmac, created_at=utcnow()))
    db.flush()
    return True


@dataclass(frozen=True)
class SubmissionCheck:
    accepted: bool
    reason: str | None = None  # nur intern (Protokoll/Test), nie an den Absender


def check_submission(
    db: Session, form_token: str | None, honeypot: str | None, ip: str | None, now: float | None = None
) -> SubmissionCheck:
    """Prüft einen Formularversand: verstecktes Feld, Formular-Token mit Mindestzeit, Anfragen je IP und Stunde."""
    cfg = get_settings(db)
    if honeypot and honeypot.strip():
        return SubmissionCheck(False, "honeypot")
    token_error = check_form_token(form_token, cfg.min_fill_seconds, now)
    if token_error:
        return SubmissionCheck(False, f"form_token_{token_error}")
    if not hit(db, "submission", ip or "unbekannt", cfg.submissions_per_hour_per_ip, timedelta(hours=1)):
        return SubmissionCheck(False, "rate_ip")
    return SubmissionCheck(True)


# --------------------------------------------------------------------------- E-Mail-Bestätigung


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_verification(
    db: Session,
    purpose: str,
    email: str,
    subject_id: uuid.UUID | None,
    valid_for: timedelta,
    *,
    limited: bool = True,
) -> str:
    """Einmal-Token für einen Bestätigungslink. Gespeichert wird nur der Hash. Je Adresse und Tag begrenzt, außer bei
    Links, die eine angemeldete Person auslöst (``limited=False``, z. B. Rückfragen zu einem Antrag)."""
    if purpose not in VERIFICATION_PURPOSES:
        raise ValueError(purpose)
    cfg = get_settings(db)
    if limited and not hit(db, "mail", email, cfg.mails_per_day_per_address, timedelta(days=1)):
        raise RateLimited()
    token = secrets.token_urlsafe(32)
    db.add(
        PortalVerification(
            purpose=purpose,
            token_hash=_token_hash(token),
            email_hmac=_key("email", email),
            subject_id=subject_id,
            expires_at=utcnow() + valid_for,
        )
    )
    db.flush()
    return token


def peek_verification(db: Session, purpose: str, token: str) -> PortalVerification | None:
    """Prüft ein Token, ohne es einzulösen (z. B. um eine Rückfrage anzuzeigen)."""
    if not token or len(token) > 200:
        return None
    row = db.execute(
        select(PortalVerification).where(PortalVerification.token_hash == _token_hash(token))
    ).scalar_one_or_none()
    if row is None or row.purpose != purpose or row.used_at is not None or row.expires_at <= utcnow():
        return None
    return row


def link(db: Session, page: str, token: str) -> str:
    """Link ins Portal mit dem Token im Fragment: Es erscheint so weder in Protokollen des Servers noch als Referrer."""
    from app.services.settings import get_system_settings

    return f"{get_system_settings(db).app_base_url}{PUBLIC_PATH}?seite={page}#t={token}"


def consume_verification(db: Session, purpose: str, token: str) -> PortalVerification | None:
    """Löst ein Token genau einmal ein. Unbekannt, abgelaufen, schon verwendet oder anderer Zweck: None."""
    if not token or len(token) > 200:
        return None
    row = db.execute(
        select(PortalVerification).where(PortalVerification.token_hash == _token_hash(token)).with_for_update()
    ).scalar_one_or_none()
    now = utcnow()
    if row is None or row.purpose != purpose or row.used_at is not None or row.expires_at <= now:
        return None
    row.used_at = now
    db.flush()
    return row


def cleanup(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Abgelaufene Bestätigungen (nach 7 Tagen) und alte Zählereignisse (nach 2 Tagen) löschen."""
    now = now or utcnow()
    verifications = cast(
        "CursorResult[Any]",
        db.execute(delete(PortalVerification).where(PortalVerification.expires_at < now - VERIFICATION_RETENTION)),
    ).rowcount
    events = cast(
        "CursorResult[Any]",
        db.execute(delete(PortalRateEvent).where(PortalRateEvent.created_at < now - RATE_EVENT_RETENTION)),
    ).rowcount
    db.flush()
    return {"verifications": verifications or 0, "rate_events": events or 0}
