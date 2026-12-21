"""Update-Mitteilungen per E-Mail an alle Mitarbeitenden (0.3.1).

Der Mailserver ist ein lokaler Testserver (aiosmtpd) – eine Simulation. Alle Daten sind fiktiv.
"""

from email import message_from_bytes
from email.header import decode_header, make_header

from sqlalchemy import select

from app.models import AuditEntry, EmailMessage, Setting
from app.services import release_notes
from app.services.outbox import dispatch_due
from tests.api.test_mail import configure
from tests.conftest import make_user, set_settings
from tests.smtp_server import SmtpTestServer

CHANGELOG = """# Changelog

## [Unveröffentlicht]

- noch nicht freigegeben

## [0.4.0] – 2027-01-15

Phase 4: **Kommunikation**.

### Hinzugefügt

- **Gesprächstermine** mit `ICS`-Datei, siehe [Handbuch](docs/BENUTZERHANDBUCH.md).

## [0.3.1] – 2026-12-10

### Geändert

- Editor für formatierten Text.

## [0.3.0] – 2026-12-10

- Bewerbungsworkflow.
"""


def _messages(db):  # noqa: ANN001, ANN202
    return list(
        db.execute(
            select(EmailMessage).where(EmailMessage.template_key == "software_update").order_by(EmailMessage.to_address)
        ).scalars()
    )


def _staff(db):  # noqa: ANN001, ANN202
    make_user(db, "anna.personal", first_name="Anna", roles=["administrator"])
    make_user(db, "bert.ohnerolle", first_name="Bert")
    make_user(db, "carla.ldap", first_name="Carla", account_type="ldap")
    make_user(db, "dora.inaktiv", first_name="Dora", active=False)


def test_changelog_sections_and_plain_text():
    found = release_notes.sections(CHANGELOG)
    assert [s.version for s in found] == [(0, 4, 0), (0, 3, 1), (0, 3, 0)]
    text = release_notes.to_plain_text(found[0].body)
    assert "Hinzugefügt\n-----------" in text
    assert "- Gesprächstermine mit ICS-Datei, siehe Handbuch." in text
    assert "**" not in text and "`" not in text and "](" not in text


def test_waits_for_smtp_and_respects_switch(db):  # noqa: ANN001
    _staff(db)
    assert release_notes.notify(db, version="0.4.0", changelog=CHANGELOG) == {"skipped": "smtp"}
    assert _messages(db) == [] and db.get(Setting, release_notes.STATE_KEY) is None
    configure(db, None)
    set_settings(db, release_mail_enabled=False)
    assert release_notes.notify(db, version="0.4.0", changelog=CHANGELOG) == {"skipped": "disabled"}
    assert _messages(db) == []


def test_all_active_staff_once_per_version(db):  # noqa: ANN001
    _staff(db)
    configure(db, None)
    result = release_notes.notify(db, version="0.4.0", changelog=CHANGELOG)
    assert result == {"version": "0.4.0", "queued": 3}
    msgs = _messages(db)
    # Alle aktiven Konten mit E-Mail, unabhängig von Rollen und Kontoart; inaktive nicht
    assert [m.to_address for m in msgs] == [
        "anna.personal@example.invalid",
        "bert.ohnerolle@example.invalid",
        "carla.ldap@example.invalid",
    ]
    first = msgs[0]
    assert first.audience == "intern" and first.related_type is None
    assert first.subject == "VAMIREO.verein 0.4.0: Neuerungen"
    assert first.body_text.startswith("Hallo Anna,")
    assert "Version 0.4.0 – 2027-01-15" in first.body_text and "Gesprächstermine" in first.body_text
    # Erstmeldung: nur die laufende Version, nichts Älteres und nichts Unveröffentlichtes
    assert "Editor für formatierten Text" not in first.body_text
    assert "noch nicht freigegeben" not in first.body_text
    assert "sys → Info" in first.body_text
    # Zweiter Lauf (auch nach Neustart des Dienstes): keine weitere Nachricht
    assert release_notes.notify(db, version="0.4.0", changelog=CHANGELOG) == {"skipped": "already"}
    assert len(_messages(db)) == 3
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "release.notified")).scalar_one()
    assert entry.details == {"version": "0.4.0", "recipients": 3, "sections": 1}


def test_skipped_versions_are_summarised_and_no_mail_on_downgrade(db):  # noqa: ANN001
    make_user(db, "anna.personal", first_name="Anna")
    configure(db, None)
    set_settings(db, app_base_url="https://verein.example.org")
    assert release_notes.notify(db, version="0.3.0", changelog=CHANGELOG)["queued"] == 1
    assert release_notes.notify(db, version="0.4.0", changelog=CHANGELOG)["queued"] == 1
    newest = next(m for m in _messages(db) if "0.4.0" in m.subject)
    assert "Gesprächstermine" in newest.body_text and "Editor für formatierten Text" in newest.body_text
    assert "Bewerbungsworkflow" not in newest.body_text
    assert "https://verein.example.org/app/admin/software-info" in newest.body_text
    assert release_notes.notify(db, version="0.3.1", changelog=CHANGELOG) == {"skipped": "already"}
    assert len(_messages(db)) == 2


def test_delivered_through_outbox(db, tmp_path):  # noqa: ANN001
    make_user(db, "anna.personal", first_name="Anna")
    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        release_notes.notify(db, version="0.4.0", changelog=CHANGELOG)
        assert dispatch_due(db)["sent"] == 1
        assert server.messages[0].rcpt_tos == ["anna.personal@example.invalid"]
        mail = message_from_bytes(server.messages[0].content)
        assert str(make_header(decode_header(mail["Subject"]))) == "VAMIREO.verein 0.4.0: Neuerungen"


def test_real_changelog_contains_running_version(db):  # noqa: ANN001
    """Die mitgelieferte CHANGELOG.md hat einen Abschnitt für die laufende Version."""
    from app.version import __version__

    path = release_notes._changelog_path()
    assert path is not None
    versions = [s.version for s in release_notes.sections(path.read_text(encoding="utf-8"))]
    assert release_notes.parse_version(__version__) in versions


def test_settings_show_status_and_switch(db, admin):  # noqa: ANN001
    configure(db, None)
    release_notes.notify(db, version="0.4.0", changelog=CHANGELOG)
    r = admin.client.get("/api/internal/v1/admin/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["release_mail_enabled"] is True
    assert body["release_notification"]["version"] == "0.4.0"
    assert body["release_notification"]["recipients"] == 1  # nur die Administratorin
    r = admin.client.put(
        "/api/internal/v1/admin/settings", json={"version": body["version"], "values": {"release_mail_enabled": False}}
    )
    assert r.status_code == 200 and r.json()["release_mail_enabled"] is False
