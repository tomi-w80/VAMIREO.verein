"""Benachrichtigungen der angemeldeten Person (Glocke in der Kopfzeile, TA-K03, TA-BN01)."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.authn.deps import authenticated
from app.authz.principal import Principal
from app.core.errors import bad_request
from app.core.time import utcnow
from app.db.session import get_db
from app.models import Notification
from app.services import audit
from app.services import notifications as svc

router = APIRouter(tags=["Benachrichtigungen"])
_user = authenticated()


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    text: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(principal: Principal = Depends(_user), db: Session = Depends(get_db)) -> list[NotificationOut]:
    rows = db.execute(
        select(Notification)
        .where(Notification.user_id == principal.user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).scalars()
    return [NotificationOut.model_validate(n, from_attributes=True) for n in rows]


@router.post("/notifications/read", status_code=204)
def mark_read(
    ids: list[uuid.UUID] | None = None, principal: Principal = Depends(_user), db: Session = Depends(get_db)
) -> None:
    stmt = update(Notification).where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
    if ids:
        stmt = stmt.where(Notification.id.in_(ids))
    db.execute(stmt.values(read_at=utcnow()))
    db.commit()


# ------------------------------------------------------------------------- E-Mail je Art (TA-M08, TA-K04, NB-1)


class KindOut(BaseModel):
    key: str
    label: str
    email: bool


class SettingsOut(BaseModel):
    #: E-Mail-Adresse des Benutzerkontos; ohne Adresse gibt es nur die Glocke
    email_address: str | None
    kinds: list[KindOut]


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_kinds: list[str] = Field(default_factory=list, max_length=20)


def _settings(principal: Principal) -> SettingsOut:
    chosen = set(principal.user.notification_email or [])
    kinds = [
        KindOut(key=k.key, label=k.label, email=k.key in chosen)
        for k in svc.KINDS
        if k.key in chosen or any(principal.holds(p) for p in k.permissions)
    ]
    return SettingsOut(email_address=principal.user.email, kinds=kinds)


@router.get("/notifications/settings", response_model=SettingsOut)
def notification_settings(principal: Principal = Depends(_user)) -> SettingsOut:
    """Benachrichtigungsarten der Person mit Schalter „auch per E-Mail“ (Voreinstellung aus). Angeboten werden die
    Arten, die die Person über ihre Rechte erhalten kann, und bereits gewählte."""
    return _settings(principal)


@router.put("/notifications/settings", response_model=SettingsOut)
def save_notification_settings(
    body: SettingsIn, principal: Principal = Depends(_user), db: Session = Depends(get_db)
) -> SettingsOut:
    unknown = sorted(set(body.email_kinds) - svc.KIND_KEYS)
    if unknown:
        raise bad_request("Unbekannte Benachrichtigungsart: " + ", ".join(unknown))
    user = principal.user
    before = sorted(user.notification_email or [])
    after = sorted(set(body.email_kinds))
    if after != before:
        user.notification_email = after
        audit.record(
            db,
            "user.notification_email_changed",
            principal.actor,
            object_type="user",
            object_id=user.id,
            details={"before": before, "after": after},
        )
        db.commit()
    return _settings(principal)
