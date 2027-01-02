"""Sys → Anbindungen → E-Mail-Versand: SMTP, Testmail, Versandprotokoll (TA-M01–M03, TA-M06).

Das Passwort wird nie ausgegeben.
"""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.errors import conflict, not_found
from app.db.session import get_db
from app.models import EmailMessage
from app.services import audit, outbox, smtp
from app.services.ldap_config import validate_ca_pem
from app.workers.trigger import MAIL, RELEASE, trigger

router = APIRouter(prefix="/admin/smtp", tags=["Administration: E-Mail"])
_smtp = require_system("system.smtp.manage")
_smtp_view = require_any_system("system.smtp.read", "system.smtp.manage")


class SmtpOut(BaseModel):
    enabled: bool
    host: str
    port: int
    security: str
    username: str | None
    password_set: bool
    from_address: str
    from_name: str
    reply_to: str | None
    ca_certificates_pem: str
    timeout_seconds: int
    max_attempts: int
    version: int


class SmtpIn(BaseModel):
    version: int
    enabled: bool
    host: str = Field(max_length=255)
    port: int = Field(ge=1, le=65535)
    security: Literal["starttls", "tls", "none_internal_relay"]
    confirm_unencrypted: bool = False
    username: str | None = Field(default=None, max_length=255)
    # None = unverändert lassen, "" = löschen
    password: str | None = Field(default=None, max_length=500)
    from_address: EmailStr | Literal[""]
    from_name: str = Field(default="", max_length=200)
    reply_to: EmailStr | None = None
    ca_certificates_pem: str = Field(default="", max_length=100_000)
    timeout_seconds: int = Field(default=20, ge=5, le=120)
    max_attempts: int = Field(default=6, ge=1, le=10)

    @model_validator(mode="after")
    def _check(self) -> "SmtpIn":
        if self.security == "none_internal_relay" and not self.confirm_unencrypted:
            raise ValueError("Unverschlüsselter Versand muss ausdrücklich als internes Relay bestätigt werden.")
        if self.security == "none_internal_relay" and (self.username or self.password):
            raise ValueError("Ohne Verschlüsselung ist keine Anmeldung zulässig.")
        if self.enabled and (not self.host.strip() or not self.from_address):
            raise ValueError("Für den Versand sind Server und Absenderadresse erforderlich.")
        return self


def _out(cfg) -> SmtpOut:  # noqa: ANN001
    return SmtpOut(
        enabled=cfg.enabled,
        host=cfg.host,
        port=cfg.port,
        security=cfg.security,
        username=cfg.username,
        password_set=cfg.password_enc is not None,
        from_address=cfg.from_address,
        from_name=cfg.from_name,
        reply_to=cfg.reply_to,
        ca_certificates_pem=cfg.ca_certificates_pem,
        timeout_seconds=cfg.timeout_seconds,
        max_attempts=cfg.max_attempts,
        version=cfg.version,
    )


@router.get("", response_model=SmtpOut)
def read(_: Principal = Depends(_smtp_view), db: Session = Depends(get_db)) -> SmtpOut:
    cfg = smtp.get_config(db)
    db.commit()
    return _out(cfg)


@router.put("", response_model=SmtpOut)
def write(body: SmtpIn, actor: Principal = Depends(_smtp), db: Session = Depends(get_db)) -> SmtpOut:
    cfg = smtp.get_config(db)
    if cfg.version != body.version:
        raise conflict()
    validate_ca_pem(body.ca_certificates_pem)
    changed = []
    for key in (
        "enabled",
        "host",
        "port",
        "security",
        "username",
        "from_address",
        "from_name",
        "reply_to",
        "ca_certificates_pem",
        "timeout_seconds",
        "max_attempts",
    ):
        value = getattr(body, key)
        if isinstance(value, str):
            value = value.strip() if key != "ca_certificates_pem" else value
        if key in ("username", "reply_to") and not value:
            value = None
        if getattr(cfg, key) != value:
            setattr(cfg, key, value)
            changed.append(key)
    if body.password is not None:
        cfg.password_enc = encrypt_secret(body.password, smtp.password_context()) if body.password else None
        changed.append("password")
    cfg.updated_by = actor.user.id
    audit.record(
        db, "config.smtp.updated", actor.actor, object_type="config", object_id="smtp", details={"fields": changed}
    )
    db.commit()
    if cfg.enabled:
        trigger(RELEASE)  # ausstehende Update-Mitteilung, sobald versendet werden kann
    return _out(cfg)


class TestIn(BaseModel):
    to: EmailStr


class TestOut(BaseModel):
    ok: bool
    message: str


@router.post("/test", response_model=TestOut)
def test_send(body: TestIn, actor: Principal = Depends(_smtp), db: Session = Depends(get_db)) -> TestOut:
    """Testversand mit der gespeicherten Konfiguration. Fehlermeldungen enthalten keine Zugangsdaten."""
    cfg = smtp.get_config(db)
    domain = cfg.from_address.rsplit("@", 1)[-1] if "@" in cfg.from_address else "vamireo-verein.invalid"
    mail = smtp.OutgoingMail(
        to=str(body.to),
        subject="Testnachricht von VAMIREO.verein",
        body="Diese Nachricht bestätigt, dass der E-Mail-Versand von VAMIREO.verein funktioniert.\n",
        message_id=f"<{uuid.uuid4()}@{domain}>",
    )
    if get_settings().training_mode:
        result = TestOut(ok=False, message="Übungsinstallation: Es werden keine E-Mails versendet.")
    else:
        try:
            smtp.send(cfg, mail)
            result = TestOut(ok=True, message="Die Testnachricht wurde an den Mailserver übergeben.")
        except smtp.SmtpError as exc:
            result = TestOut(ok=False, message=f"Versand fehlgeschlagen: {exc}")
    audit.record(
        db, "config.smtp.tested", actor.actor, object_type="config", object_id="smtp", details={"ok": result.ok}
    )
    db.commit()
    return result


# --------------------------------------------------------------------------- Versandprotokoll (TA-M06)


class MessageLogOut(BaseModel):
    """Eintrag im Versandprotokoll. Der Inhalt der Nachricht wird nicht ausgegeben (Datensparsamkeit)."""

    id: uuid.UUID
    created_at: datetime
    to_address: str
    template_key: str | None
    subject: str
    status: str
    attempts: int
    last_error: str | None
    handed_over_at: datetime | None
    related_type: str | None


class MessageLogPage(BaseModel):
    items: list[MessageLogOut]
    total: int


@router.get("/messages", response_model=MessageLogPage)
def message_log(
    status: str | None = Query(default=None, max_length=30),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(_smtp_view),
    db: Session = Depends(get_db),
) -> MessageLogPage:
    stmt = select(EmailMessage)
    if status:
        stmt = stmt.where(EmailMessage.status == status)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(EmailMessage.to_address.ilike(like), EmailMessage.template_key.ilike(like)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(EmailMessage.created_at.desc()).limit(limit).offset(offset)).scalars()
    return MessageLogPage(items=[MessageLogOut.model_validate(m, from_attributes=True) for m in rows], total=total)


@router.post("/messages/{message_id}/requeue", response_model=MessageLogOut)
def requeue_message(
    message_id: uuid.UUID, actor: Principal = Depends(_smtp), db: Session = Depends(get_db)
) -> MessageLogOut:
    """Fehlgeschlagene Nachricht erneut senden – derselbe Auftrag, keine neue Nachricht (V-B-06)."""
    msg = db.get(EmailMessage, message_id)
    if msg is None:
        raise not_found()
    if msg.status != "fehlgeschlagen":
        raise conflict("Nur fehlgeschlagene Nachrichten können erneut gesendet werden.")
    outbox.requeue(db, msg)
    audit.record(db, "email.requeued", actor.actor, object_type="email_message", object_id=msg.id)
    db.commit()
    trigger(MAIL)
    return MessageLogOut.model_validate(msg, from_attributes=True)
