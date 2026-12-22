"""Sofortanstoß von Hintergrundaufgaben nach einem Commit (z. B. E-Mail-Versand).

Der Anstoß läuft in einem eigenen Thread, damit die Anfrage nie auf den Broker wartet. Ist der
Broker nicht erreichbar, übernimmt der Zeitplan des Schedulers; der Vorgang selbst ist bereits
gespeichert.
"""

import logging
import threading

log = logging.getLogger(__name__)

MAIL = "verein.mail_dispatch"
RELEASE = "verein.release_notify"
DELIVERIES = "verein.invoice_deliveries_process"


def _send(task_names: tuple[str, ...]) -> None:
    try:
        from app.workers.celery_app import celery_app

        with celery_app.connection_for_write() as conn:
            conn.ensure_connection(max_retries=1, timeout=2)
            for name in task_names:
                celery_app.send_task(name, connection=conn, retry=False)
    except Exception:  # noqa: BLE001
        log.warning("Hintergrundaufgabe konnte nicht sofort angestoßen werden; der Zeitplan übernimmt.")


def trigger(*task_names: str) -> None:
    threading.Thread(target=_send, args=(task_names,), name="task-trigger", daemon=True).start()
