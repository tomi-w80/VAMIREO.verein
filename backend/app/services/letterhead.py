"""Briefpapier des Vereins und Satzspiegel der Dokumente (Festlegung S-4 vom 21.12.2026).

Der Verein lädt sein Briefpapier als PDF hoch (Seite 1, optional eine Folgeseite). Briefkopf, Fußzeile und alle
Angaben darauf stammen allein aus diesem PDF; die Anwendung druckt nur den Inhalt in die einstellbaren Ränder.

Das hochgeladene PDF wird geprüft, bevor es gespeichert wird: Inhalt statt Endung, nicht verschlüsselt, DIN A4 hoch,
höchstens zwei Seiten, keine aktiven Inhalte (JavaScript, Aktionen, eingebettete Dateien, Formulare) und
Virenprüfung. Briefpapier wird nie gelöscht, sondern nur deaktiviert: Festgeschriebene Rechnungen verweisen auf das
Briefpapier, mit dem sie erstellt wurden, und bleiben damit jederzeit gleich reproduzierbar.
"""

import hashlib
import io
import re
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Letterhead, Setting

MAX_SIZE = 5_000_000
#: DIN A4 hoch in Punkt (1 pt = 1/72 Zoll); Toleranz für Rundungen verschiedener Programme
A4_PT = (595.28, 841.89)
_TOLERANCE_PT = 3.0
#: Höchstzahl untersuchter Objekte – schützt vor absichtlich aufgeblähten Dateien
_MAX_OBJECTS = 50_000
#: Schlüssel, die aktive Inhalte einleiten; Briefpapier ist reine Gestaltung
_ACTIVE_KEYS = {
    "/JavaScript",
    "/JS",
    "/OpenAction",
    "/AA",
    "/Launch",
    "/EmbeddedFile",
    "/EmbeddedFiles",
    "/RichMedia",
    "/XFA",
    "/AcroForm",
}
_ACTIVE_ACTIONS = {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData", "/ResetForm", "/GoToR", "/GoToE"}
#: Anmerkungen (z. B. Links auf die Webseite) werden beim Zusammenfügen nicht übernommen und nicht geprüft
_SKIPPED_KEYS = {"/Parent", "/Annots"}


class LetterheadError(ValueError):
    """Das hochgeladene Briefpapier ist nicht verwendbar; die Meldung richtet sich an die Benutzer."""


def _scan_active_content(reader: PdfReader) -> None:
    stack: list[Any] = [reader.trailer]
    seen: set[tuple[int, int]] = set()
    while stack:
        obj = stack.pop()
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > _MAX_OBJECTS:
                raise LetterheadError("Die PDF-Datei ist zu komplex für ein Briefpapier.")
            obj = obj.get_object()
        if isinstance(obj, DictionaryObject):
            for name, value in obj.items():
                if name in _ACTIVE_KEYS:
                    raise LetterheadError(
                        "Das Briefpapier enthält aktive Inhalte (z. B. Skripte, Formularfelder oder eingebettete "
                        "Dateien). Bitte ein reines Gestaltungs-PDF hochladen."
                    )
                if name == "/S" and isinstance(value, NameObject) and value in _ACTIVE_ACTIONS:
                    raise LetterheadError(
                        "Das Briefpapier enthält Aktionen. Bitte ein reines Gestaltungs-PDF hochladen."
                    )
                if name not in _SKIPPED_KEYS:
                    stack.append(value)
        elif isinstance(obj, ArrayObject):
            stack.extend(obj)


def inspect_pdf(data: bytes) -> int:
    """Prüft ein Briefpapier und liefert die Seitenzahl (1 oder 2)."""
    if len(data) > MAX_SIZE:
        raise LetterheadError("Das Briefpapier darf höchstens 5 MB groß sein.")
    if not data.startswith(b"%PDF-"):
        raise LetterheadError("Bitte eine PDF-Datei hochladen.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise LetterheadError("Verschlüsselte oder kennwortgeschützte PDF-Dateien sind nicht zulässig.")
        pages = list(reader.pages)
        if not 1 <= len(pages) <= 2:
            raise LetterheadError(
                "Das Briefpapier muss eine oder zwei Seiten haben: Seite 1 und optional eine Folgeseite."
            )
        for page in pages:
            box = page.mediabox
            width, height = float(box.width), float(box.height)
            rotate = int(page.get("/Rotate", 0) or 0) % 360
            if rotate in (90, 270):
                width, height = height, width
            if abs(width - A4_PT[0]) > _TOLERANCE_PT or abs(height - A4_PT[1]) > _TOLERANCE_PT:
                raise LetterheadError("Das Briefpapier muss das Format DIN A4 hoch haben (210 × 297 mm).")
            if rotate:
                raise LetterheadError("Das Briefpapier darf nicht gedreht sein; bitte als DIN A4 hoch speichern.")
        _scan_active_content(reader)
    except LetterheadError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise LetterheadError("Die PDF-Datei ist beschädigt oder nicht lesbar.") from exc
    return len(pages)


def clean_filename(name: str | None) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()
    return base[:200] or "briefpapier.pdf"


def active_letterhead(db: Session) -> Letterhead | None:
    return db.execute(select(Letterhead).where(Letterhead.active)).scalar_one_or_none()


def store_letterhead(db: Session, filename: str, data: bytes, page_count: int, user_id: uuid.UUID | None) -> Letterhead:
    """Neues Briefpapier aktivieren; das bisherige bleibt für festgeschriebene Rechnungen erhalten."""
    deactivate(db)
    row = Letterhead(
        filename=clean_filename(filename),
        content=data,
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=page_count,
        active=True,
        created_by=user_id,
    )
    db.add(row)
    db.flush()
    return row


def deactivate(db: Session) -> Letterhead | None:
    current = active_letterhead(db)
    if current is not None:
        current.active = False
        db.flush()
    return current


# ----------------------------------------------------------------------------------------------- Satzspiegel

LAYOUT_KEY = "document_layout"


class DocumentLayout(BaseModel):
    """Ränder in Millimetern, Voreinstellung nach DIN 5008 Form B."""

    #: linker und rechter Rand
    margin_left: int = Field(default=25, ge=10, le=60)
    margin_right: int = Field(default=20, ge=10, le=60)
    #: Oberkante des Anschriftfelds auf Seite 1
    address_top: int = Field(default=45, ge=20, le=150)
    #: Beginn des Brieftextes auf Seite 1 (unterhalb von Anschrift und Angaben rechts daneben)
    body_top: int = Field(default=98, ge=60, le=220)
    #: oberer Rand der Folgeseiten
    follow_top: int = Field(default=30, ge=10, le=150)
    #: unterer Rand, z. B. für die Fußzeile des Briefpapiers
    margin_bottom: int = Field(default=30, ge=10, le=120)
    #: kleine Absenderzeile über der Anschrift (Rücksendeangabe)
    sender_line: bool = True
    #: bei einseitigem Briefpapier Seite 1 auch für die Folgeseiten verwenden
    repeat_on_follow_pages: bool = True

    @model_validator(mode="after")
    def _consistent(self) -> "DocumentLayout":
        if self.body_top < self.address_top + 40:
            raise ValueError("Der Brieftext muss mindestens 40 mm unter der Oberkante der Anschrift beginnen.")
        if self.margin_left + self.margin_right > 100:
            raise ValueError("Linker und rechter Rand zusammen dürfen höchstens 100 mm betragen.")
        if self.body_top + self.margin_bottom > 260:
            raise ValueError("Für den Brieftext auf Seite 1 bleibt zu wenig Platz.")
        return self


class DocumentLayoutIn(DocumentLayout):
    model_config = ConfigDict(extra="forbid")
    version: int


def get_layout(db: Session) -> tuple[DocumentLayout, int]:
    row = db.get(Setting, LAYOUT_KEY)
    if row is None or not isinstance(row.value, dict):
        return DocumentLayout(), 0
    return DocumentLayout.model_validate(row.value), row.version


def save_layout(db: Session, value: DocumentLayout, user_id: uuid.UUID | None) -> None:
    data = DocumentLayout.model_validate(value.model_dump()).model_dump()
    row = db.get(Setting, LAYOUT_KEY)
    if row is None:
        db.add(Setting(key=LAYOUT_KEY, value=data, updated_by=user_id))
    else:
        row.value, row.updated_by = data, user_id
    db.flush()


def layout_snapshot(db: Session) -> dict[str, Any]:
    """Briefpapier und Satzspiegel, die für ein Dokument gelten – wird bei der Festschreibung gespeichert."""
    current = active_letterhead(db)
    return {"letterhead_id": str(current.id) if current else None, **get_layout(db)[0].model_dump()}
