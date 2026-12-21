"""Einstellungen und Ablauf der Windows-Anmeldung (Kerberos/SPNEGO, 0.5.5)."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.kerberos import STRONG_ENCTYPES, KeytabInfo, read_keytab
from app.core.config import get_settings
from app.core.time import utcnow
from app.models import KerberosReplay, Setting

_KEY = "kerberos"
# Kerberos-Authenticatoren sind höchstens 5 Minuten gültig (Uhrenabweichung); 15 Minuten Sperre reichen sicher.
REPLAY_WINDOW = timedelta(minutes=15)


class KerberosSettings(BaseModel):
    enabled: bool = False
    # Realm der Domäne in Großbuchstaben, z. B. FIRMA.LOCAL. Nur Benutzer aus diesem Realm werden angenommen.
    realm: str = Field(default="", max_length=200)
    # Auf der Anmeldeseite automatisch versuchen (sonst nur über die Schaltfläche „Mit Windows-Anmeldung anmelden“)
    auto_login: bool = True

    @field_validator("realm")
    @classmethod
    def _realm(cls, v: str) -> str:
        v = v.strip().upper()
        if v and not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,199}", v):
            raise ValueError("Realm wie FIRMA.LOCAL angeben (Buchstaben, Ziffern, Punkt, Bindestrich)")
        return v


def get_kerberos_settings(db: Session) -> KerberosSettings:
    row = db.get(Setting, _KEY)
    data: dict[str, Any] = row.value if row and isinstance(row.value, dict) else {}
    return KerberosSettings.model_validate(data)


def get_kerberos_version(db: Session) -> int:
    row = db.get(Setting, _KEY)
    return row.version if row else 0


def save_kerberos_settings(db: Session, new: KerberosSettings, user_id: uuid.UUID | None) -> Setting:
    row = db.get(Setting, _KEY)
    if row is None:
        row = Setting(key=_KEY, value=new.model_dump(mode="json"), updated_by=user_id)
        db.add(row)
    else:
        row.value = new.model_dump(mode="json")
        row.updated_by = user_id
    db.flush()
    return row


def keytab_info() -> KeytabInfo:
    return read_keytab(get_settings().kerberos_keytab)


def keytab_problems(info: KeytabInfo, realm: str) -> list[str]:
    """Hinweise für die Administration; leer = Keytab ist nutzbar."""
    if not info.present:
        return ["Es ist keine Keytab hinterlegt (Datei secrets/kerberos.keytab ist leer oder fehlt)."]
    if not info.readable or info.error:
        return [info.error or "Die Keytab-Datei ist nicht lesbar."]
    problems = []
    http = [e for e in info.entries if e.principal.upper().startswith("HTTP/")]
    if not http:
        problems.append("Die Keytab enthält keinen Dienst-Prinzipal der Form HTTP/<hostname>@REALM.")
    if http and not any(e.enctype in STRONG_ENCTYPES for e in http):
        problems.append("Die Keytab enthält nur unsichere Verschlüsselung (RC4/DES); bitte mit AES neu erzeugen.")
    if realm and http and not any(e.principal.upper().endswith("@" + realm) for e in http):
        problems.append(f"Kein Dienst-Prinzipal aus dem Realm {realm} in der Keytab.")
    return problems


def is_active(db: Session) -> bool:
    cfg = get_kerberos_settings(db)
    return cfg.enabled and bool(cfg.realm) and not keytab_problems(keytab_info(), cfg.realm)


def register_token(db: Session, token: bytes) -> bool:
    """Merkt sich ein Token. False, wenn es schon einmal verwendet wurde (Wiedereinspielen)."""
    now = utcnow()
    db.execute(delete(KerberosReplay).where(KerberosReplay.seen_at < now - REPLAY_WINDOW))
    digest = hashlib.sha256(token).hexdigest()
    try:
        with db.begin_nested():
            db.add(KerberosReplay(token_hash=digest, seen_at=now))
            db.flush()
    except IntegrityError:
        return False
    return True
