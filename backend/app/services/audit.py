"""Audit-Log mit Hash-Kette (SI-02).

Einträge enthalten nur Referenzen und nicht-sensible Metadaten. Die Kette wird unter einer
transaktionsgebundenen Advisory-Lock fortgeschrieben, damit parallele Einträge eine lückenlose
Reihenfolge erhalten.
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.crypto import hmac_hex
from app.models import AuditEntry

_LOCK_KEY = 7_201_501  # beliebige, projektweit feste Advisory-Lock-Kennung
_GENESIS = b"\x00" * 32


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID | None
    ip: str | None = None

    @property
    def type(self) -> str:
        return "user" if self.user_id else "anonymous"


SYSTEM = Actor(None)


def _canonical(entry: AuditEntry) -> bytes:
    payload = {
        "occurred_at": entry.occurred_at.isoformat(),
        "actor_type": entry.actor_type,
        "actor_user_id": str(entry.actor_user_id) if entry.actor_user_id else None,
        "action": entry.action,
        "object_type": entry.object_type,
        "object_id": entry.object_id,
        "details": entry.details,
        "ip_hash": entry.ip_hash,
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def ip_hash(ip: str | None) -> str | None:
    return hmac_hex("audit-ip", ip)[:32] if ip else None


def record(
    db: Session,
    action: str,
    actor: Actor,
    *,
    object_type: str | None = None,
    object_id: Any = None,
    details: dict | None = None,
    system: bool = False,
) -> AuditEntry:
    """Schreibt einen Audit-Eintrag in die laufende Transaktion (Commit durch den Aufrufer)."""
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    prev = db.execute(select(AuditEntry.hash).order_by(AuditEntry.id.desc()).limit(1)).scalar() or _GENESIS
    now = db.execute(text("SELECT clock_timestamp()")).scalar()
    entry = AuditEntry(
        occurred_at=now,
        actor_type="system" if system else actor.type,
        actor_user_id=actor.user_id,
        action=action,
        object_type=object_type,
        object_id=str(object_id) if object_id is not None else None,
        details=details or {},
        ip_hash=ip_hash(actor.ip),
        prev_hash=prev,
        hash=b"",
    )
    entry.hash = hashlib.sha256(prev + _canonical(entry)).digest()
    db.add(entry)
    db.flush()
    return entry


def verify_chain(db: Session, batch: int = 5000) -> tuple[bool, int, int | None]:
    """Prüft die Hash-Kette. Rückgabe: (gültig, geprüfte Einträge, erste fehlerhafte ID)."""
    prev = None
    checked = 0
    last_id = 0
    while True:
        rows = (
            db.execute(select(AuditEntry).where(AuditEntry.id > last_id).order_by(AuditEntry.id).limit(batch))
            .scalars()
            .all()
        )
        if not rows:
            return True, checked, None
        for e in rows:
            # Nach einer Aufbewahrungsbereinigung beginnt die Kette beim ältesten verbliebenen Eintrag.
            expected_prev = e.prev_hash if prev is None else prev
            if e.prev_hash != expected_prev or hashlib.sha256(e.prev_hash + _canonical(e)).digest() != e.hash:
                return False, checked, e.id
            prev = e.hash
            checked += 1
            last_id = e.id
