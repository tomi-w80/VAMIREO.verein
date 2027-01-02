"""Übungsinstallation (0.9.4, AB-2): Kennzeichnung „ÜBUNG“, kein E-Mail-Versand, kein echter Bankabruf.

Ausschließlich erfundene Daten (V-X-04).
"""

import io

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select

from app.core.config import get_settings
from app.models import Contact, EmailMessage
from app.services import fints_config, outbox, smtp, training
from tests.api.test_mail import configure
from tests.conftest import login, make_role, make_user

MEMBERS = "/api/internal/v1/members"


@pytest.fixture
def training_on(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("VEREIN_TRAINING_MODE", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _text(content: bytes) -> str:
    return " ".join(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(content)).pages).split())


def test_branding_shows_training_flag(client, monkeypatch):  # noqa: ANN001
    assert client.get("/api/public/v1/branding").json()["training"] is False
    monkeypatch.setenv("VEREIN_TRAINING_MODE", "true")
    get_settings.cache_clear()
    try:
        assert client.get("/api/public/v1/branding").json()["training"] is True
    finally:
        get_settings.cache_clear()


def test_every_pdf_is_stamped(db, training_on):  # noqa: ANN001
    from app.main import create_app

    db.add(Contact(kind="person", is_member=True, last_name="Übungsperson", first_name="Ulla", number="90.001"))
    make_role(db, "uebung_export", ["members.read", "members.export"])
    make_user(db, "uebung.export", roles=["uebung_export"])
    db.commit()
    with TestClient(create_app(), base_url="https://testserver") as c:
        s = login(c, "uebung.export")
        r = s.client.get(f"{MEMBERS}/export.pdf", params={"columns": ["last_name", "number"]})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.headers["cache-control"] == "no-store"
    text = _text(r.content)
    assert "ÜBUNG – erfundene Daten" in text and "Übungsperson" in text
    box = PdfReader(io.BytesIO(r.content)).pages[0].mediabox
    assert box.width > box.height  # Querformat bleibt erhalten


def test_stamp_keeps_unreadable_data() -> None:
    assert training.stamp_pdf(b"kein pdf") == b"kein pdf"


def test_mails_are_marked_and_not_sent(db, training_on, monkeypatch):  # noqa: ANN001
    configure(db, None)

    def _never(*_a, **_k):  # noqa: ANN002, ANN003, ANN202
        raise AssertionError("In der Übungsinstallation wird nichts versendet")

    monkeypatch.setattr(smtp, "send", _never)
    outbox.queue_mail(
        db,
        "benachrichtigung",
        "ulla.uebung@example.invalid",
        {"vorname": "Ulla", "nachname": "Übung", "betreff": "Test", "hinweis": "Erfundener Hinweis."},
        idempotency_key="uebung-1",
    )
    db.commit()
    assert outbox.dispatch_due(db) == {"sent": 0, "retry": 0, "failed": 0}
    msg = db.scalars(select(EmailMessage)).one()
    assert msg.subject.startswith("[ÜBUNG] ") and msg.status == "ausstehend"


def test_smtp_test_mail_refused(db, client_factory, training_on):  # noqa: ANN001
    configure(db, None)
    user = make_user(db, "it.uebung", roles=["administrator"], mfa=True)
    s = login(client_factory(), "it.uebung", totp_secret=user.totp_secret_for_tests)
    r = s.client.post("/api/internal/v1/admin/smtp/test", json={"to": "test@example.org"})
    assert r.status_code == 200 and r.json() == {
        "ok": False,
        "message": "Übungsinstallation: Es werden keine E-Mails versendet.",
    }


def test_fints_unavailable_in_training(db, monkeypatch):  # noqa: ANN001
    monkeypatch.setenv("VEREIN_BANKING_FINTS", "true")
    monkeypatch.setattr(fints_config, "product_id", lambda _db: "FIKTIVE-PRODUKT-ID")
    monkeypatch.setattr(fints_config, "host_allowed", lambda _b: True)
    get_settings.cache_clear()
    try:
        monkeypatch.setattr(fints_config, "list_banks", lambda _db: [type("B", (), {"active": True})()])
        assert len(fints_config.usable_banks(db)) == 1
        monkeypatch.setenv("VEREIN_TRAINING_MODE", "true")
        get_settings.cache_clear()
        assert fints_config.usable_banks(db) == []
    finally:
        get_settings.cache_clear()
