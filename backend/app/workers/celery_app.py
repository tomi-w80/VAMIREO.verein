"""Hintergrundverarbeitung (Celery mit Redis als Broker).

Grundausstattung (0.1.0): LDAP-Nachprüfung aktiver Sitzungen, Bereinigung abgelaufener Sitzungen und
Anmeldeversuche, E-Mail-Versand (Outbox), Update-Mitteilung je Version, Löschen gelesener
Benachrichtigungen nach der eingestellten Frist (TA-BN03). 0.3.1: tägliche Rechnungsentwürfe (B-12). 0.3.4:
Vorbereitung des Rechnungsversands (B-13).
"""

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_ready

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

celery_app = Celery("verein", broker=settings.redis_dsn, include=["app.workers.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_backend=None,
    task_ignore_result=True,
    timezone="Europe/Berlin",
    enable_utc=True,
    worker_hijack_root_logger=False,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "ldap-revalidate": {"task": "verein.ldap_revalidate", "schedule": 60.0},
        "sessions-cleanup": {"task": "verein.sessions_cleanup", "schedule": 15 * 60.0},
        "login-attempts-cleanup": {"task": "verein.login_attempts_cleanup", "schedule": 6 * 3600.0},
        # NF-04: erster Versandversuch binnen 60 Sekunden, auch wenn der Sofortanstoß verloren geht
        "mail-dispatch": {"task": "verein.mail_dispatch", "schedule": 15.0},
        # Update-Mitteilung bei neuer Version (einmal je Version; wartet, bis SMTP aktiv ist)
        "release-notify": {"task": "verein.release_notify", "schedule": 300.0},
        # TA-BN03: gelesene Benachrichtigungen nach Frist löschen
        "notifications-cleanup": {"task": "verein.notifications_cleanup", "schedule": crontab(hour=2, minute=17)},
        # OE-17: WISO-Originaldateien 90 Tage nach dem Hochladen löschen
        "import-sources-expire": {"task": "verein.import_sources_expire", "schedule": crontab(hour=2, minute=41)},
        # V-B-04/B-12: fällige Rechnungen täglich als Entwurf zur Freigabe erzeugen (Zeitzone Europe/Berlin)
        "invoice-drafts": {"task": "verein.invoice_drafts_generate", "schedule": crontab(hour=5, minute=23)},
        # NB-1 (0.9.2): Mahnvorschläge und fällige Löschungen melden (nach den Rechnungsentwürfen)
        "reminders": {"task": "verein.reminders_notify", "schedule": crontab(hour=6, minute=11)},
        # Portal (0.6.0): abgelaufene Bestätigungen und Zählereignisse löschen
        "portal-cleanup": {"task": "verein.portal_cleanup", "schedule": crontab(hour=3, minute=7)},
        # B-13: angestoßene Rechnungsversände vorbereiten, falls der Sofortanstoß verloren ging
        "invoice-deliveries": {"task": "verein.invoice_deliveries_process", "schedule": 60.0},
    },
)


@worker_ready.connect
def _announce_release(**_: object) -> None:
    """Nach dem Start (z. B. nach einem Update) die Update-Mitteilung sofort prüfen statt erst nach 5 Minuten."""
    celery_app.send_task("verein.release_notify")
