"""Dokumenttypen und Nummernkreise (Phase 0.3.3, Festlegungen S-1 und S-3 vom 21.12.2026).

S-1: Zwei Dokumenttypen plus Storno – **Beitragsrechnung** für Beiträge und Spenden aus dem Pool (ohne
Umsatzsteuer, ohne E-Rechnung), **Rechnung** für selbst hinterlegte Erlöse (ab 0.3.5) und **Storno**. Die
Überschriften sind umbenennbar.

S-3: Keine Vorgaben. Ein Kreis je Dokumenttyp mit Jahr, lückenlos: ``BR-2027-00001``. Präfix und Stellenzahl sind
unter sys → Vereinseinstellungen einstellbar. Die laufende Nummer liegt in ``number_counters`` und wird unter
Zeilensperre in derselben Transaktion wie die Festschreibung vergeben: Bricht die Festschreibung ab, wird auch die
Nummer nicht verbraucht. Eine Datenbank-Sequenz würde dagegen Lücken lassen.
"""

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import NumberCounter, Setting

SETTING_KEY = "document_numbers"

TYPE_LABELS = {
    "contribution_invoice": "Beitragsrechnung",
    "invoice": "Rechnung",
    "cancellation": "Storno",
    # Mahnwesen (0.7.1): eigener Kreis für Zahlungserinnerungen und Mahnungen
    "dunning": "Mahnung",
    # Spenden (0.7.3): eigener Kreis für Zuwendungsbestätigungen
    "donation_receipt": "Zuwendungsbestätigung",
}


class DocumentFormat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: Überschrift des Dokuments, z. B. „Beitragsrechnung“ (S-1: umbenennbar)
    title: str = Field(min_length=1, max_length=60)
    prefix: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9]+$")
    #: Stellen der laufenden Nummer, mit führenden Nullen
    width: int = Field(default=5, ge=3, le=9)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Pflichtfeld")
        return v

    def format(self, year: int, n: int) -> str:
        return f"{self.prefix}-{year}-{n:0{self.width}d}"


class DocumentNumbers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contribution_invoice: DocumentFormat = DocumentFormat(title="Beitragsrechnung", prefix="BR")
    invoice: DocumentFormat = DocumentFormat(title="Rechnung", prefix="RE")
    cancellation: DocumentFormat = DocumentFormat(title="Storno", prefix="ST")
    dunning: DocumentFormat = DocumentFormat(title="Mahnung", prefix="MA")
    donation_receipt: DocumentFormat = DocumentFormat(title="Zuwendungsbestätigung", prefix="ZB")

    def prefix_clashes(self) -> list[str]:
        """Dokumenttypen, deren Präfix (ohne Groß-/Kleinschreibung) schon ein vorheriger Typ verwendet."""
        seen: set[str] = set()
        clashes = []
        for t in TYPE_LABELS:
            p = self.of(t).prefix.upper()
            if p in seen:
                clashes.append(t)
            seen.add(p)
        return clashes

    def of(self, document_type: str) -> DocumentFormat:
        fmt: DocumentFormat = getattr(self, document_type)
        return fmt


def get_document_numbers(db: Session, *, lock: bool = False) -> tuple[DocumentNumbers, int]:
    stmt = select(Setting).where(Setting.key == SETTING_KEY)
    row = db.execute(stmt.with_for_update() if lock else stmt).scalar_one_or_none()
    if row is None or not isinstance(row.value, dict):
        return DocumentNumbers(), 0
    return DocumentNumbers.model_validate(row.value), row.version


def save_document_numbers(db: Session, value: DocumentNumbers, user_id: uuid.UUID | None) -> None:
    row = db.get(Setting, SETTING_KEY)
    if row is None:
        db.add(Setting(key=SETTING_KEY, value=value.model_dump(), updated_by=user_id))
    else:
        row.value, row.updated_by = value.model_dump(), user_id
    db.flush()


def peek_number(db: Session, document_type: str, year: int) -> str:
    """Nächste Nummer zur Anzeige; vergibt nichts."""
    fmt = get_document_numbers(db)[0].of(document_type)
    counter = db.get(NumberCounter, (document_type, year))
    return fmt.format(year, counter.next_value if counter else 1)


def allocate_number(db: Session, document_type: str, issue_date: date) -> str:
    """Nächste Nummer des Kreises vergeben – lückenlos, nur innerhalb der laufenden Transaktion gültig.

    Parallele Festschreibungen warten an der Zeilensperre des Zählers; ein Abbruch gibt die Nummer zurück."""
    year = issue_date.year
    db.execute(
        pg_insert(NumberCounter)
        .values(document_type=document_type, year=year, next_value=1)
        .on_conflict_do_nothing(index_elements=["document_type", "year"])
    )
    counter = db.execute(
        select(NumberCounter)
        .where(NumberCounter.document_type == document_type, NumberCounter.year == year)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    n = counter.next_value
    counter.next_value = n + 1
    db.flush()
    return get_document_numbers(db)[0].of(document_type).format(year, n)


# ------------------------------------------------------------------------------------------ Formatierung


def format_euro(amount: Decimal) -> str:
    """``Decimal('1234.5')`` → ``1.234,50 €`` (deutsche Schreibweise, ohne Gleitkomma)."""
    q = amount.quantize(Decimal("0.01"))
    sign = "-" if q < 0 else ""
    whole, frac = f"{abs(q):.2f}".split(".")
    groups: list[str] = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return f"{sign}{'.'.join(groups)},{frac} €"


def format_date(d: date | None) -> str:
    return f"{d:%d.%m.%Y}" if d else ""
