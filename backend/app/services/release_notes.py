"""Update-Mitteilungen per E-Mail an alle Mitarbeitenden (Wunsch des Auftraggebers, 0.3.1).

Läuft eine neue Version, legt der Hintergrunddienst genau einmal je Version und Person einen
Versandauftrag in der Outbox an. Inhalt ist der Abschnitt der Version aus `CHANGELOG.md` (dieselbe
Quelle wie sys → Info → Software-Info), als reiner Text. Wurden Versionen übersprungen, enthält die
Mitteilung alle Abschnitte seit der zuletzt gemeldeten Version.

Empfänger sind alle aktiven Benutzerkonten mit E-Mail-Adresse – unabhängig von Rollen. Die Mitteilung
enthält keine Mitgliederdaten. Abschaltbar unter sys → Einstellungen (`release_mail_enabled`).
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import Setting, User
from app.services import audit, outbox, smtp
from app.services.settings import get_system_settings
from app.services.templates import Rendered
from app.version import PRODUCT_NAME, __version__

log = logging.getLogger(__name__)

STATE_KEY = "release_notification"
TEMPLATE_KEY = "software_update"
_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\](.*)$")


def _changelog_path() -> Path | None:
    for candidate in (Path(__file__).resolve().parents[3] / "CHANGELOG.md", Path("/app/CHANGELOG.md")):
        if candidate.is_file():
            return candidate
    return None


def parse_version(value: str) -> tuple[int, int, int] | None:
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", value.strip())
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


@dataclass(frozen=True)
class Section:
    version: tuple[int, int, int]
    title: str
    body: str


def sections(markdown: str) -> list[Section]:
    """Versionsabschnitte des Changelogs in Dateireihenfolge (neueste zuerst); „Unveröffentlicht“ entfällt."""
    found: list[Section] = []
    current: tuple[tuple[int, int, int], str] | None = None
    lines: list[str] = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            if current:
                found.append(Section(current[0], current[1], "\n".join(lines).strip()))
            m = _HEADING.match(line)
            current = ((int(m.group(1)), int(m.group(2)), int(m.group(3))), line[3:].strip()) if m else None
            lines = []
        elif current:
            lines.append(line)
    if current:
        found.append(Section(current[0], current[1], "\n".join(lines).strip()))
    return found


def to_plain_text(markdown: str) -> str:
    """Einfache Markdown-Auszeichnung (wie im Changelog verwendet) in lesbaren Text umwandeln."""
    out: list[str] = []
    for line in markdown.splitlines():
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        text = text.replace("**", "").replace("`", "")
        heading = re.match(r"^#{3,6}\s+(.*)$", text)
        if heading:
            title = heading.group(1).strip()
            out.extend([title, "-" * len(title)])
        else:
            out.append(text.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _state(db: Session) -> Setting | None:
    return db.execute(select(Setting).where(Setting.key == STATE_KEY).with_for_update()).scalar_one_or_none()


def status(db: Session) -> dict | None:
    row = db.get(Setting, STATE_KEY)
    return dict(row.value) if row and isinstance(row.value, dict) else None


def compose(first_name: str, entries: list[Section], version: str, base_url: str) -> tuple[str, str]:
    subject = f"{PRODUCT_NAME} {version}: Neuerungen"
    parts = [
        f"Hallo {first_name}," if first_name else "Hallo,",
        "",
        f"{PRODUCT_NAME} wurde auf Version {version} aktualisiert. Die Änderungen im Überblick:",
    ]
    for entry in entries:
        heading = f"Version {entry.title.replace('[', '').replace(']', '')}"
        parts += ["", heading, "=" * len(heading), "", to_plain_text(entry.body)]
    parts.append("")
    if base_url:
        parts.append(f"Software-Info und Handbuch: {base_url}/app/admin/software-info")
    else:
        parts.append("Software-Info und Handbuch finden Sie in der Anwendung unter sys → Info.")
    parts += [
        "",
        "Diese Nachricht wurde automatisch an alle Mitarbeitenden mit Zugang versendet.",
    ]
    return subject, "\n".join(parts)


def notify(db: Session, *, version: str = __version__, changelog: str | None = None) -> dict[str, object]:
    """Meldet die laufende Version einmalig. Idempotent; ohne aktiven SMTP-Versand wird gewartet."""
    current = parse_version(version)
    if current is None:
        return {"skipped": "version"}
    if not get_system_settings(db).release_mail_enabled:
        db.rollback()
        return {"skipped": "disabled"}
    if not smtp.get_config(db).enabled:
        # Erst melden, wenn versendet werden kann; sonst lägen veraltete Mitteilungen in der Outbox.
        db.rollback()
        return {"skipped": "smtp"}
    state = _state(db)
    last = parse_version(str(state.value.get("version", ""))) if state and isinstance(state.value, dict) else None
    if last is not None and last >= current:
        db.rollback()
        return {"skipped": "already"}
    if changelog is None:
        path = _changelog_path()
        changelog = path.read_text(encoding="utf-8") if path else ""
    entries = [s for s in sections(changelog) if s.version <= current and (last is None or s.version > last)]
    if last is None:
        entries = [s for s in entries if s.version == current]
    base_url = get_system_settings(db).app_base_url
    recipients = list(
        db.execute(
            select(User).where(User.is_active.is_(True), User.email.is_not(None), User.email != "").order_by(User.id)
        ).scalars()
    )
    queued = 0
    for user in recipients:
        subject, body = compose(user.first_name, entries, version, base_url)
        if outbox.enqueue(
            db,
            idempotency_key=f"release:{version}:{user.id}",
            to_address=user.email or "",
            rendered=Rendered(subject=subject, body=body, template_key=TEMPLATE_KEY, template_version=1),
            audience="intern",
            recipient_user_id=user.id,
        ):
            queued += 1
    value = {"version": version, "notified_at": utcnow().isoformat(), "recipients": queued}
    if state is None:
        db.add(Setting(key=STATE_KEY, value=value))
    else:
        state.value = value
    audit.record(
        db,
        "release.notified",
        audit.SYSTEM,
        object_type="config",
        object_id=STATE_KEY,
        details={"version": version, "recipients": queued, "sections": len(entries)},
        system=True,
    )
    db.commit()
    log.info("Update-Mitteilung %s an %d Empfänger in die Outbox gestellt", version, queued)
    return {"version": version, "queued": queued}
