"""Benachrichtigungen der Glocke (TA-BN01, TA-BN02)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import created_at, uuid_pk


class Notification(Base):
    """In-App-Hinweis an eine Person. Enthält nur so viele personenbezogene Daten wie nötig (TA-BN02).

    `link` ist ein relativer Pfad innerhalb der Anwendung (z. B. ``/mitglieder/<id>``); beim Öffnen gelten
    die normalen Rechte des Vorgangs.
    """

    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedup_key", name="uq_notifications_dedup"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    link: Mapped[str | None] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(150), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
