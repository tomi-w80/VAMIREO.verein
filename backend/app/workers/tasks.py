import logging
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, Result, delete, or_, update

from app.core.time import utcnow
from app.db.session import get_sessionmaker
from app.models import LoginAttempt, UserSession
from app.services.ldap_sessions import revalidate_due_sessions
from app.workers.celery_app import celery_app

log = logging.getLogger(__name__)

LOGIN_ATTEMPT_RETENTION = timedelta(days=30)  # docs/DATENMODELL.md
ENDED_SESSION_RETENTION = timedelta(days=7)


def _rowcount(result: Result[Any]) -> int:
    return cast("CursorResult[Any]", result).rowcount or 0


@celery_app.task(name="verein.ldap_revalidate")
def ldap_revalidate() -> dict[str, int]:
    with get_sessionmaker()() as db:
        counts = revalidate_due_sessions(db)
    if counts["revoked"] or counts["unavailable"]:
        log.info("LDAP-Nachprüfung", extra={"counts": counts})
    return counts


@celery_app.task(name="verein.sessions_cleanup")
def sessions_cleanup() -> int:
    now = utcnow()
    with get_sessionmaker()() as db:
        db.execute(
            update(UserSession)
            .where(
                UserSession.state.in_(("active", "suspended")),
                or_(UserSession.idle_expires_at < now, UserSession.absolute_expires_at < now),
            )
            .values(state="expired")
        )
        removed = _rowcount(
            db.execute(
                delete(UserSession).where(
                    UserSession.state.in_(("expired", "revoked")),
                    UserSession.absolute_expires_at < now - ENDED_SESSION_RETENTION,
                )
            )
        )
        db.commit()
    return removed


@celery_app.task(name="verein.login_attempts_cleanup")
def login_attempts_cleanup() -> int:
    with get_sessionmaker()() as db:
        removed = _rowcount(
            db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < utcnow() - LOGIN_ATTEMPT_RETENTION))
        )
        db.commit()
    return removed


@celery_app.task(name="verein.mail_dispatch")
def mail_dispatch() -> dict[str, int]:
    from app.services.outbox import dispatch_due

    with get_sessionmaker()() as db:
        counts = dispatch_due(db)
    if counts["retry"] or counts["failed"]:
        log.warning("E-Mail-Versand mit Fehlern", extra={"counts": counts})
    return counts


@celery_app.task(name="verein.release_notify")
def release_notify() -> dict[str, object]:
    """Update-Mitteilung an alle Mitarbeitenden, einmal je Version (idempotent)."""
    from app.services import release_notes

    with get_sessionmaker()() as db:
        return release_notes.notify(db)


@celery_app.task(name="verein.import_sources_expire")
def import_sources_expire() -> dict[str, int]:
    """WISO-Originaldateien 90 Tage nach dem Hochladen löschen (OE-17)."""
    from app.services import member_import

    with get_sessionmaker()() as db:
        result = member_import.expire_sources(db)
        db.commit()
    return result


@celery_app.task(name="verein.notifications_cleanup")
def notifications_cleanup() -> int:
    """Gelesene Benachrichtigungen nach der eingestellten Frist löschen (TA-BN03)."""
    from app.models import Notification
    from app.services.settings import get_system_settings

    with get_sessionmaker()() as db:
        days = get_system_settings(db).notification_retention_days
        removed = _rowcount(
            db.execute(
                delete(Notification).where(
                    Notification.read_at.is_not(None), Notification.read_at < utcnow() - timedelta(days=days)
                )
            )
        )
        db.commit()
    return removed


@celery_app.task(name="verein.invoice_deliveries_process")
def invoice_deliveries_process() -> dict[str, int]:
    """Angestoßene Rechnungsversände vorbereiten: PDF, E-Mail mit Anhang in die Outbox bzw. Druckliste (B-13)."""
    from app.services.delivery import process_pending
    from app.workers.trigger import MAIL, trigger

    with get_sessionmaker()() as db:
        counts = process_pending(db)
    if counts["queued"]:
        trigger(MAIL)
    if counts["failed"]:
        log.warning("Rechnungsversand: Vorbereitung fehlgeschlagen", extra={"counts": counts})
    return counts


@celery_app.task(name="verein.invoice_drafts_generate")
def invoice_drafts_generate() -> dict[str, int]:
    """Fällige Rechnungen als Entwurf zur Freigabe erzeugen (V-B-04, B-12). Wiederholbar ohne Doppelungen."""
    from app.services import billing
    from app.services.audit import SYSTEM

    with get_sessionmaker()() as db:
        result = billing.generate(db, SYSTEM, origin="automatic")
        db.commit()
    counts = {"created": result.created, "issues": len(result.issues), "already_billed": result.already_billed}
    if result.issues:
        log.info("Rechnungsentwürfe: Fälle zur Prüfung", extra={"counts": counts})
    return counts


@celery_app.task(name="verein.reminders_notify")
def reminders_notify() -> dict[str, int]:
    """Tägliche Hinweise (NB-1): Mahnvorschläge (höchstens einmal je Tag) und fällige Einträge der Löschliste
    (höchstens einmal je Monat)."""
    from app.services import dunning, privacy

    with get_sessionmaker()() as db:
        result = {"dunning": dunning.notify_proposals(db), "privacy": privacy.notify_due(db)}
        db.commit()
    return result


@celery_app.task(name="verein.portal_cleanup")
def portal_cleanup() -> dict[str, int]:
    """Abgelaufene E-Mail-Bestätigungen, alte Zählereignisse (0.6.0) und unbestätigte Aufnahmeanträge nach 7 Tagen
    (0.6.1, W-13) löschen."""
    from app.services import applications, portal

    with get_sessionmaker()() as db:
        result = portal.cleanup(db)
        result["applications"] = applications.cleanup_unconfirmed(db)
        db.commit()
    return result
