"""Strukturierte JSON-Protokolle ohne personenbezogene Inhalte."""

import json
import logging
import sys

from app.core.time import utcnow


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # Zugriffsprotokolle von uvicorn enthalten URLs mit IDs, aber keine Inhalte – Stufe WARNING genügt.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("ldap3").setLevel(logging.WARNING)
