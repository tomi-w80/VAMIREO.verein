"""E-Mail-Versand: Warteschlange, Wiederholung, SMTP, Vorlagen, Versandprotokoll (TA-M01–M06).

Der Mailserver ist ein lokaler Testserver (aiosmtpd) mit eigener Test-CA – eine **Simulation**, kein
realer Mailserver des Auftraggebers (TA-M09, TA-T03).
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.time import utcnow
from tests.conftest import login, make_user
from tests.smtp_server import PASSWORD, USER, SmtpTestServer

SMTP = "/api/internal/v1/admin/smtp"


@pytest.fixture
def it_admin(db, client_factory):  # noqa: ANN001, ANN201
    user = make_user(db, "it.admin", roles=["administrator"], mfa=True)
    return login(client_factory(), "it.admin", totp_secret=user.totp_secret_for_tests)


def configure(db, server: SmtpTestServer | None, *, port=None, password=PASSWORD, security="starttls"):  # noqa: ANN001, ANN201
    from app.core.crypto import encrypt_secret
    from app.services import smtp

    cfg = smtp.get_config(db)
    cfg.enabled = True
    cfg.host = "localhost"
    cfg.port = port or (server.port if server else 1)
    cfg.security = security
    cfg.username = USER
    cfg.password_enc = encrypt_secret(password, smtp.password_context())
    cfg.from_address = "verein@example.org"
    cfg.from_name = "Verein (Test)"
    cfg.ca_certificates_pem = server.ca_pem if server else ""
    cfg.timeout_seconds = 5
    db.commit()
    return cfg


def _queue(db, key: str = "test-1"):  # noqa: ANN001, ANN202
    """Fachlicher Aufruf über die Schnittstelle des Anwendungsbereichs (TA-M04)."""
    from app.services.outbox import queue_mail

    msg_id = queue_mail(
        db,
        "benachrichtigung",
        "erika.musterfrau@example.invalid",
        {"vorname": "Erika", "nachname": "Musterfrau", "betreff": "Test", "hinweis": "Fiktiver Hinweis."},
        ("member", "00000000-0000-0000-0000-000000000001"),
        idempotency_key=key,
    )
    db.commit()
    return msg_id


def test_queue_mail_interface_is_idempotent(db):
    """Wiederholter Aufruf (z. B. Job-Retry) erzeugt keinen zweiten Versand (V-B-06)."""
    from app.models import EmailMessage

    first = _queue(db)
    assert first is not None
    assert _queue(db) is None
    msg = db.execute(select(EmailMessage)).scalar_one()
    assert msg.related_type == "member" and msg.template_key == "benachrichtigung"
    assert msg.subject.startswith("Mein Verein e. V.")  # Platzhalter {{verein}} aus Sys → Organisation
    assert "Fiktiver Hinweis." in msg.body_text


def test_queue_mail_rejects_missing_required_placeholder(db):
    from app.services.outbox import queue_mail
    from app.services.templates import TemplateError

    with pytest.raises(TemplateError, match="Pflichtplatzhalter"):
        queue_mail(db, "benachrichtigung", "x@example.invalid", {"vorname": "X"}, idempotency_key="k")


def test_smtp_outage_retries_and_notifies_admins(db, it_admin, tmp_path):
    """Nicht erreichbarer Server: begrenzte, gestaffelte Wiederholung, dann „fehlgeschlagen“ und Hinweis (TA-M03)."""
    from app.models import EmailMessage, Notification
    from app.services.outbox import dispatch_due

    configure(db, None, port=1)
    _queue(db)
    msg = db.execute(select(EmailMessage)).scalar_one()
    for attempt in range(1, msg.max_attempts + 1):
        counts = dispatch_due(db)
        db.refresh(msg)
        assert msg.attempts == attempt
        if attempt < msg.max_attempts:
            assert counts["retry"] == 1 and msg.status == "ausstehend"
            assert msg.next_attempt_at > utcnow()  # gestaffelte Wiederholung, keine Dauerschleife
            assert dispatch_due(db)["retry"] == 0  # nicht vor Fälligkeit
            msg.next_attempt_at = utcnow() - timedelta(seconds=1)
            db.commit()
    assert msg.status == "fehlgeschlagen" and msg.last_error and "Connection" in msg.last_error
    assert PASSWORD not in msg.last_error
    assert dispatch_due(db) == {"sent": 0, "retry": 0, "failed": 0}
    note = db.execute(select(Notification).where(Notification.type == "versand_fehlgeschlagen")).scalar_one()
    assert str(note.user_id) == it_admin.me["user"]["id"]
    bell = it_admin.client.get("/api/internal/v1/notifications").json()
    assert bell[0]["link"] == "/admin/smtp" and bell[0]["read_at"] is None
    # Versandprotokoll mit Filter, ohne Nachrichteninhalt; erneut senden ohne neue Nachricht (TA-M06)
    log = it_admin.client.get(f"{SMTP}/messages", params={"status": "fehlgeschlagen"}).json()
    assert log["total"] == 1 and "body_text" not in log["items"][0]
    r = it_admin.client.post(f"{SMTP}/messages/{msg.id}/requeue")
    assert r.status_code == 200 and r.json()["status"] == "ausstehend"
    assert it_admin.client.post(f"{SMTP}/messages/{msg.id}/requeue").status_code == 409
    with SmtpTestServer(tmp_path) as server:
        configure(db, server)
        assert dispatch_due(db)["sent"] == 1
        assert len(server.messages) == 1
    assert db.execute(select(EmailMessage)).scalars().all() == [msg]
    assert it_admin.client.post("/api/internal/v1/notifications/read").status_code == 204
    assert it_admin.client.get("/api/internal/v1/notifications").json()[0]["read_at"] is not None


def test_disabled_smtp_leaves_messages_pending(db):
    from app.models import EmailMessage
    from app.services.outbox import dispatch_due

    _queue(db)
    assert dispatch_due(db) == {"sent": 0, "retry": 0, "failed": 0}
    msg = db.execute(select(EmailMessage)).scalar_one()
    assert msg.status == "ausstehend" and msg.attempts == 0


def test_tls_certificate_is_verified(db, tmp_path):
    """Fremde CA: kein Versand, kein Rückfall auf unverschlüsselt."""
    from app.models import EmailMessage
    from app.services.outbox import dispatch_due

    with SmtpTestServer(tmp_path) as server:
        cfg = configure(db, server)
        cfg.ca_certificates_pem = ""  # Test-CA nicht hinterlegt
        db.commit()
        _queue(db)
        assert dispatch_due(db)["retry"] == 1
        msg = db.execute(select(EmailMessage)).scalar_one()
        assert "Zertifikat" in msg.last_error
        assert server.messages == []


def test_unencrypted_relay_forbids_login(db, tmp_path):
    from app.services import smtp

    cfg = configure(db, None, security="none_internal_relay")
    with pytest.raises(smtp.SmtpError, match="ohne Verschlüsselung"):
        with SmtpTestServer(tmp_path, starttls=False) as server:
            cfg.port = server.port
            smtp.send(cfg, smtp.OutgoingMail("x@example.org", "Test", "Test", "<a@example.org>"))


def test_smtp_admin_never_returns_password(db, it_admin, tmp_path):
    """Konfiguration ohne Klartextgeheimnis (TA-B08, TA-G10); Testmail mit verständlichem Ergebnis (TA-M02)."""
    from app.models import AuditEntry

    cfg = it_admin.client.get(SMTP).json()
    assert "password" not in cfg and cfg["password_set"] is False
    with SmtpTestServer(tmp_path) as server:
        body = {
            "version": cfg["version"],
            "enabled": True,
            "host": "localhost",
            "port": server.port,
            "security": "starttls",
            "username": USER,
            "password": "Falsches-Passwort-1",
            "from_address": "verein@example.org",
            "from_name": "Verein (Test)",
            "reply_to": None,
            "ca_certificates_pem": server.ca_pem,
            "timeout_seconds": 5,
            "max_attempts": 6,
        }
        r = it_admin.client.put(SMTP, json=body)
        assert r.status_code == 200, r.text
        saved = r.json()
        assert saved["password_set"] is True and "Falsches-Passwort-1" not in r.text
        test = it_admin.client.post(f"{SMTP}/test", json={"to": "pruefung@example.org"}).json()
        assert test["ok"] is False and "Falsches-Passwort-1" not in test["message"] and "535" in test["message"]
        r = it_admin.client.put(SMTP, json={**body, "password": PASSWORD, "version": saved["version"]})
        test = it_admin.client.post(f"{SMTP}/test", json={"to": "pruefung@example.org"}).json()
        assert test["ok"] is True, test
        assert len(server.messages) == 1
    # Passwort unverändert lassen (None) und nicht im Audit-Log
    r2 = it_admin.client.put(SMTP, json={**body, "password": None, "version": r.json()["version"]})
    assert r2.json()["password_set"] is True
    logs = " ".join(str(e.details) for e in db.execute(select(AuditEntry)).scalars())
    assert PASSWORD not in logs and "Falsches-Passwort-1" not in logs


def test_smtp_validation(it_admin):
    cfg = it_admin.client.get(SMTP).json()
    base = {
        "version": cfg["version"],
        "enabled": True,
        "host": "relay.example.org",
        "port": 25,
        "security": "none_internal_relay",
        "username": None,
        "from_address": "verein@example.org",
    }
    assert it_admin.client.put(SMTP, json=base).status_code == 422  # ohne ausdrückliche Bestätigung
    assert it_admin.client.put(SMTP, json={**base, "confirm_unencrypted": True}).status_code == 200


def test_smtp_config_requires_system_right(db, client):
    make_user(db, "ohne.rechte")
    s = login(client, "ohne.rechte")
    assert s.client.get(SMTP).status_code == 403
    assert s.client.get(f"{SMTP}/messages").status_code == 403


def test_template_editing_rules(it_admin):
    s = it_admin
    catalog = s.client.get("/api/internal/v1/admin/email-templates").json()
    assert set(catalog["placeholders"]) >= {"vorname", "nachname", "verein", "link"}
    t = next(t for t in catalog["templates"] if t["key"] == "benachrichtigung")
    url = f"/api/internal/v1/admin/email-templates/{t['id']}"
    r = s.client.put(
        url, json={"version": t["version"], "subject": t["subject"], "body_text": "Hallo {{geburtsdatum}}"}
    )
    assert r.status_code == 400 and "Unbekannte Platzhalter" in r.json()["message"]
    r = s.client.put(
        url, json={"version": t["version"], "subject": t["subject"], "body_text": "Hallo {{vorname}}, danke."}
    )
    assert r.status_code == 400 and "Pflichtplatzhalter" in r.json()["message"]
    preview = s.client.post(f"{url}/preview", json={"subject": t["subject"], "body_text": t["body_text"]}).json()
    assert "Musterverein e. V." in preview["subject"]  # fiktive Beispieldaten
    body = t["body_text"].replace("Guten Tag", "Hallo")
    r = s.client.put(url, json={"version": t["version"], "subject": t["subject"], "body_text": body})
    assert r.status_code == 200 and r.json()["version"] == t["version"] + 1
