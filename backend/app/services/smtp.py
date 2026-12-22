"""SMTP-Versand (EM-01, OE-03).

TLS wird immer mit Zertifikats- und Hostnamenprüfung aufgebaut. Unverschlüsselt ist nur ein
ausdrücklich als internes Relay konfigurierter Server zulässig – dann ohne Anmeldung, damit keine
Zugangsdaten im Klartext übertragen werden.
"""

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage as MimeMessage
from email.utils import formataddr, formatdate

from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret
from app.models import SmtpConfig

_CONTEXT = "smtp_config.password"


class SmtpError(Exception):
    """Fehler beim Versand; die Meldung enthält keine Zugangsdaten."""


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str  # z. B. "application/pdf"
    content: bytes


@dataclass(frozen=True)
class OutgoingMail:
    to: str
    subject: str
    body: str
    message_id: str
    # Kalenderdatei (iCalendar, CRLF) als Anhang `termin.ics`; METHOD steht in der Datei selbst
    ics: str | None = None
    # Dateianhänge (seit 0.3.4, z. B. Rechnungs-PDF)
    attachments: tuple[Attachment, ...] = ()


def get_config(db: Session) -> SmtpConfig:
    cfg = db.get(SmtpConfig, 1)
    if cfg is None:
        cfg = SmtpConfig(id=1)
        db.add(cfg)
        db.flush()
    return cfg


def password_of(cfg: SmtpConfig) -> str | None:
    return decrypt_secret(cfg.password_enc, _CONTEXT) if cfg.password_enc else None


def password_context() -> str:
    return _CONTEXT


def _tls_context(cfg: SmtpConfig) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if cfg.ca_certificates_pem.strip():
        ctx.load_verify_locations(cadata=cfg.ca_certificates_pem)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def sanitize(exc: BaseException, secret: str | None) -> str:
    if isinstance(exc, smtplib.SMTPResponseException):
        detail = exc.smtp_error
        text = f"SMTP {exc.smtp_code}: {detail.decode(errors='replace') if isinstance(detail, bytes) else detail}"
    elif isinstance(exc, smtplib.SMTPRecipientsRefused):
        text = "Empfängeradresse abgelehnt"
    elif isinstance(exc, ssl.SSLCertVerificationError):
        text = f"TLS-Zertifikat ungültig: {exc.verify_message}"
    else:
        text = f"{type(exc).__name__}: {exc}"
    if secret:
        text = text.replace(secret, "***")
    return " ".join(text.split())[:300]


def _mime(cfg: SmtpConfig, mail: OutgoingMail) -> MimeMessage:
    msg = MimeMessage()
    msg["From"] = formataddr((cfg.from_name, cfg.from_address)) if cfg.from_name else cfg.from_address
    msg["To"] = mail.to
    if cfg.reply_to:
        msg["Reply-To"] = cfg.reply_to
    msg["Subject"] = mail.subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = mail.message_id
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(mail.body, charset="utf-8")
    if mail.ics:
        method = "REQUEST"
        for line in mail.ics.splitlines():
            if line.startswith("METHOD:"):
                method = line.split(":", 1)[1].strip()
        msg.add_attachment(
            mail.ics.encode("utf-8"),
            maintype="text",
            subtype="calendar",
            filename="termin.ics",
            params={"method": method, "charset": "utf-8"},
        )
    for att in mail.attachments:
        maintype, _, subtype = att.content_type.partition("/")
        msg.add_attachment(att.content, maintype=maintype, subtype=subtype or "octet-stream", filename=att.filename)
    return msg


def send(cfg: SmtpConfig, mail: OutgoingMail) -> None:
    """Übergibt die Nachricht an den SMTP-Server oder wirft SmtpError."""
    if not cfg.enabled or not cfg.host or not cfg.from_address:
        raise SmtpError("SMTP ist nicht konfiguriert oder deaktiviert.")
    secret = password_of(cfg)
    try:
        if cfg.security == "tls":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                cfg.host, cfg.port, timeout=cfg.timeout_seconds, context=_tls_context(cfg)
            )
        else:
            client = smtplib.SMTP(cfg.host, cfg.port, timeout=cfg.timeout_seconds)
        with client:
            client.ehlo()
            if cfg.security == "starttls":
                if not client.has_extn("starttls"):
                    raise SmtpError("Der Server bietet kein STARTTLS an; Versand ohne Verschlüsselung ist unzulässig.")
                client.starttls(context=_tls_context(cfg))
                client.ehlo()
            if cfg.username and secret is not None:
                if cfg.security == "none_internal_relay":
                    raise SmtpError("Anmeldung ohne Verschlüsselung ist nicht zulässig.")
                client.login(cfg.username, secret)
            client.send_message(_mime(cfg, mail))
    except SmtpError:
        raise
    except (smtplib.SMTPException, OSError, ssl.SSLError) as exc:
        raise SmtpError(sanitize(exc, secret)) from None
