"""Erlöse des Vereins (Phase 0.3.5, Festlegung S-2 vom 21.12.2026).

Der Verein hinterlegt seine Erlöse selbst, z. B. Vermietung, Kurse oder Sponsoring: Bezeichnung, Einzelpreis netto
und die steuerliche Behandlung (Steuersatz bzw. Befreiungshinweis). Rechnungen übernehmen diese Angaben als Kopie
in ihre Positionen (``invoice_lines``); spätere Änderungen am Erlös wirken nicht auf bestehende Rechnungen.
Benutzte Erlöse werden nicht gelöscht, sondern deaktiviert.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.domain.revenue import TAX_CATEGORIES
from app.models._types import check_in, created_at, updated_at, uuid_pk


class RevenueItem(Base):
    __tablename__ = "revenue_items"
    __table_args__ = (
        CheckConstraint(check_in("tax_category", TAX_CATEGORIES), name="tax_category"),
        CheckConstraint("unit_price >= 0", name="unit_price"),
        CheckConstraint(
            "(tax_category = 'S' AND tax_rate > 0 AND tax_rate < 100 AND tax_note IS NULL) OR "
            "(tax_category <> 'S' AND tax_rate = 0 AND tax_note IS NOT NULL)",
            name="tax_consistent",
        ),
        Index("uq_revenue_items_name", text("lower(name)"), unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    #: erscheint unter der Bezeichnung auf der Rechnung (optional)
    description: Mapped[str | None] = mapped_column(String(500))
    #: Mengeneinheit, z. B. „Stunde“ oder „Teilnahme“ (optional)
    unit: Mapped[str | None] = mapped_column(String(30))
    #: Einzelpreis netto (V-K-01)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_category: Mapped[str] = mapped_column(String(1), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    #: Pflichthinweis bei Befreiung bzw. fehlender Steuerbarkeit
    tax_note: Mapped[str | None] = mapped_column(String(300))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
