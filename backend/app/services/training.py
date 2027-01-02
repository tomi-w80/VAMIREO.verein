"""Übungsinstallation (0.9.4, AB-2): Kennzeichnung „ÜBUNG – erfundene Daten“.

Mit ``VEREIN_TRAINING_MODE`` trägt jede Seite einen Hinweis (Oberfläche), jedes ausgelieferte PDF einen Stempel
(Middleware in ``app.main``) und jeder E-Mail-Betreff die Vorsilbe „[ÜBUNG]“. E-Mails werden nicht versendet
(``outbox.dispatch_due``), FinTS bleibt aus (``fints_config.usable_banks``). Die Kennzeichnung ändert keine
gespeicherten Daten: Archivierte PDFs werden erst beim Ausliefern gestempelt.
"""

from __future__ import annotations

import io
import logging
from functools import lru_cache

from pypdf import PdfReader, PdfWriter

from app.core.config import get_settings

log = logging.getLogger(__name__)

LABEL = "ÜBUNG – erfundene Daten"
SUBJECT_PREFIX = "[ÜBUNG] "


def active() -> bool:
    return get_settings().training_mode


def mail_subject(subject: str) -> str:
    if not active() or subject.startswith(SUBJECT_PREFIX):
        return subject
    return SUBJECT_PREFIX + subject


@lru_cache(maxsize=16)
def _stamp(width: int, height: int) -> bytes:
    """Einseitiges PDF in der Seitengröße mit dem Stempel (Punkte, gerundet)."""
    from weasyprint import HTML

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    @page {{ size: {width}pt {height}pt; margin: 0; }}
    html, body {{ margin: 0; height: 100%; }}
    .band {{ position: absolute; top: 0; left: 0; right: 0; background: #b00020; color: #fff;
      font: bold 9pt sans-serif; text-align: center; padding: 2pt 0; }}
    .big {{ position: absolute; top: 45%; left: 0; right: 0; text-align: center; color: #b00020; opacity: 0.18;
      font: bold {max(48, min(width, height) // 5)}pt sans-serif; transform: rotate(-30deg); }}
    </style></head><body><div class="band">{LABEL} – kein gültiges Dokument</div>
    <div class="big">ÜBUNG</div></body></html>"""
    return HTML(string=html).write_pdf()


def stamp_pdf(data: bytes) -> bytes:
    """Stempelt jede Seite. Nicht lesbare PDFs bleiben unverändert (der Hinweis steht dann nur in der Oberfläche)."""
    try:
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data), strict=False))
        for page in writer.pages:
            box = page.mediabox
            stamp = PdfReader(io.BytesIO(_stamp(round(float(box.width)), round(float(box.height))))).pages[0]
            page.merge_translated_page(stamp, float(box.left), float(box.bottom), over=True)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:  # noqa: BLE001 – Stempel ist Zusatz, die Auslieferung darf daran nicht scheitern
        log.warning("Übungsstempel konnte nicht gesetzt werden", exc_info=True)
        return data
