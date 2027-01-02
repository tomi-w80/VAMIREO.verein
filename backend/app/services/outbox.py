"""Transaktionale Outbox für E-Mails (WF-01, EM-01, AT-06, AT-07).

Versandaufträge werden in derselben Transaktion wie der fachliche Vorgang gespeichert. Ein Worker
übergibt sie an SMTP; Fehler führen zu begrenzten, gestaffelten Wiederholungen. Nach dem letzten
Versuch bleibt die Nachricht `fehlgeschlagen` sichtbar und die Administration erhält einen Hinweis (TA-M03).
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import CircularAttachment, EmailAttachment, EmailMessage
from app.services import audit, notifications, smtp, training
from app.services.templates import Rendered

log = logging.getLogger(__name__)

BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15), timedelta(hours=1), timedelta(hours=4))
LEASE = timedelta(minutes=5)
BATCH = 20


def _message_id(from_address: str) -> str:
    domain = from_address.rsplit("@", 1)[-1] if "@" in from_address else "vamireo-verein.invalid"
    return f"<{uuid.uuid4()}@{domain}>"


def enqueue(
    db: Session,
    *,
    idempotency_key: str,
    to_address: str,
    rendered: Rendered,
    audience: str,
    related: tuple[str, str] | None = None,
    recipient_user_id: uuid.UUID | None = None,
    created_by_user_id: uuid.UUID | None = None,
    ics_content: str | None = None,
    attachments: tuple[smtp.Attachment, ...] = (),
    shared_attachments: tuple[uuid.UUID, ...] = (),
) -> uuid.UUID | None:
    """Legt einen Versandauftrag an. ``shared_attachments`` verweist auf Anhänge eines Rundschreibens, die alle
    E-Mails des Rundschreibens teilen (0.7.4); sie folgen den eigenen Anhängen. Ein bereits vorhandener Schlüssel
    erzeugt keinen zweiten Auftrag (dann werden auch keine Anhänge gespeichert)."""
    cfg = smtp.get_config(db)
    new_id = uuid.uuid4()
    inserted = db.execute(
        insert(EmailMessage)
        .values(
            id=new_id,
            idempotency_key=idempotency_key,
            related_type=related[0] if related else None,
            related_id=related[1] if related else None,
            recipient_user_id=recipient_user_id,
            audience=audience,
            template_key=rendered.template_key,
            template_version=rendered.template_version,
            to_address=to_address,
            subject=training.mail_subject(rendered.subject),
            body_text=rendered.body,
            status="ausstehend",
            attempts=0,
            max_attempts=cfg.max_attempts,
            next_attempt_at=utcnow(),
            message_id_header=_message_id(cfg.from_address),
            created_by_user_id=created_by_user_id,
            ics_content=ics_content,
        )
        .on_conflict_do_nothing(index_elements=[EmailMessage.idempotency_key])
        .returning(EmailMessage.id)
    ).scalar_one_or_none()
    if inserted is not None:
        for pos, att in enumerate(attachments):
            db.add(
                EmailAttachment(
                    message_id=inserted,
                    position=pos,
                    filename=att.filename,
                    content_type=att.content_type,
                    content=att.content,
                )
            )
        for pos, shared_id in enumerate(shared_attachments, start=len(attachments)):
            shared = db.get(CircularAttachment, shared_id)
            assert shared is not None
            db.add(
                EmailAttachment(
                    message_id=inserted,
                    position=pos,
                    filename=shared.filename,
                    content_type="application/pdf",
                    shared_attachment_id=shared_id,
                )
            )
        db.flush()
    return inserted


def attachments_of(db: Session, message_id: uuid.UUID) -> tuple[smtp.Attachment, ...]:
    rows = db.execute(
        select(EmailAttachment, CircularAttachment.content)
        .outerjoin(CircularAttachment, CircularAttachment.id == EmailAttachment.shared_attachment_id)
        .where(EmailAttachment.message_id == message_id)
        .order_by(EmailAttachment.position)
    ).all()
    out = []
    for a, shared in rows:
        content = a.content if a.content is not None else shared
        assert content is not None
        out.append(smtp.Attachment(a.filename, a.content_type, content))
    return tuple(out)


def _claim(db: Session, now: datetime) -> list[EmailMessage]:
    rows = list(
        db.execute(
            select(EmailMessage)
            .where(
                or_(
                    (EmailMessage.status == "ausstehend") & (EmailMessage.next_attempt_at <= now),
                    (EmailMessage.status == "wird_gesendet") & (EmailMessage.lease_until < now),
                )
            )
            .order_by(EmailMessage.next_attempt_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        ).scalars()
    )
    for msg in rows:
        msg.status = "wird_gesendet"
        msg.lease_until = now + LEASE
    db.commit()
    return rows


def _failed(db: Session, msg: EmailMessage, error: str, now: datetime) -> None:
    msg.attempts += 1
    msg.last_error = error
    msg.lease_until = None
    if msg.attempts >= msg.max_attempts:
        msg.status = "fehlgeschlagen"
        msg.next_attempt_at = None
        admins = notifications.users_with_permission(db, "system.smtp.manage")
        notifications.notify(
            db,
            [u.id for u in admins],
            type="versand_fehlgeschlagen",
            text="Eine E-Mail konnte nach mehreren Versuchen nicht versendet werden. Bitte Versandprotokoll prüfen.",
            dedup_key=f"email_failed:{msg.id}",
            link="/admin/smtp",
            # keine E-Mail über eine fehlgeschlagene Benachrichtigungs-E-Mail (sonst Kette)
            email=msg.template_key != notifications.MAIL_TEMPLATE,
        )
        audit.record(
            db,
            "email.failed",
            audit.SYSTEM,
            object_type="email_message",
            object_id=msg.id,
            details={"attempts": msg.attempts, "template": msg.template_key},
            system=True,
        )
    else:
        msg.status = "ausstehend"
        msg.next_attempt_at = now + BACKOFF[min(msg.attempts - 1, len(BACKOFF) - 1)]


def dispatch_due(db: Session) -> dict[str, int]:
    """Übergibt fällige Nachrichten an SMTP. Bei deaktiviertem SMTP und in einer Übungsinstallation (0.9.4) bleiben
    sie unverändert ausstehend."""
    counts = {"sent": 0, "retry": 0, "failed": 0}
    cfg = smtp.get_config(db)
    if not cfg.enabled or get_settings().training_mode:
        db.rollback()
        return counts
    for msg in _claim(db, utcnow()):
        try:
            smtp.send(
                cfg,
                smtp.OutgoingMail(
                    msg.to_address,
                    msg.subject,
                    msg.body_text,
                    msg.message_id_header,
                    msg.ics_content,
                    attachments_of(db, msg.id),
                ),
            )
        except smtp.SmtpError as exc:
            _failed(db, msg, str(exc), utcnow())
            counts["failed" if msg.status == "fehlgeschlagen" else "retry"] += 1
        else:
            msg.status = "an_smtp_uebergeben"
            msg.handed_over_at = utcnow()
            msg.attempts += 1
            msg.lease_until = None
            msg.last_error = None
            counts["sent"] += 1
        db.commit()
    return counts


def requeue(db: Session, msg: EmailMessage) -> None:
    """Manuelle Wiederaufnahme einer fehlgeschlagenen Nachricht (neue Versuchsreihe)."""
    msg.status = "ausstehend"
    msg.attempts = 0
    msg.next_attempt_at = utcnow()
    msg.last_error = None


def queue_mail(
    db: Session,
    template_key: str,
    recipient: str,
    context: dict[str, str | None],
    related_object: tuple[str, str] | None = None,
    *,
    idempotency_key: str,
    recipient_user_id: uuid.UUID | None = None,
    created_by_user_id: uuid.UUID | None = None,
    attachments: tuple[smtp.Attachment, ...] = (),
) -> uuid.UUID | None:
    """Schnittstelle für den Anwendungsbereich (TA-M04): Vorlage rendern und in die Warteschlange stellen.

    Der Anwendungsbereich baut keine eigene SMTP-Verbindung. Der Name des Vereins wird als Platzhalter
    ``{{verein}}`` ergänzt. Ein wiederholter Aufruf mit demselben ``idempotency_key`` (z. B. nach einem
    Job-Retry) erzeugt keinen zweiten Versand (V-B-06). Gibt die ID des neuen Auftrags zurück oder None,
    wenn er schon bestand. Der Commit bleibt beim Aufrufer (transaktionale Outbox).
    """
    from app.services import organization, templates

    values = {"verein": organization.get_organization(db).name, **context}
    rendered = templates.render(db, template_key, values)
    template = templates.get_template(db, template_key)
    return enqueue(
        db,
        idempotency_key=idempotency_key,
        to_address=recipient,
        rendered=rendered,
        audience=template.audience,
        related=related_object,
        recipient_user_id=recipient_user_id,
        created_by_user_id=created_by_user_id,
        attachments=attachments,
    )
