"""Mitgliederportal, Grundgerüst (0.6.0, OE-07, V-P-01, W-1, W-7, W-14).

Alle Angaben sind erfunden. Die Virenprüfung wird außer im EICAR-Test durch einen Ersatz ersetzt, der „sauber“ meldet
(ClamAV läuft in der CI-Umgebung des Backends nicht).
"""

from datetime import timedelta

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import func, select

from app.core.time import berlin_today
from app.main import app
from app.models import AuditEntry, LegalDocument, PortalRateEvent, PortalVerification, SmtpConfig
from app.services import clamav, organization
from app.services import portal as svc
from tests.conftest import PDF_BYTES, login, make_role, make_user, set_settings

ADMIN = "/api/internal/v1/admin/portal"
PUBLIC = "/api/public/v1/portal"

# Öffentliche Endpunkte, abschließend (KONZEPT_PHASE_0.6 §2): jeder neue muss hier bewusst ergänzt werden.
EXPECTED_PUBLIC = {
    ("GET", "/api/public/v1/branding"),
    ("GET", "/api/public/v1/branding/logo"),
    ("GET", "/api/public/v1/portal/info"),
    ("GET", "/api/public/v1/portal/imprint"),
    ("GET", "/api/public/v1/portal/documents/{kind}"),
    # Aufnahmeantrag (0.6.1)
    ("GET", "/api/public/v1/portal/application/form"),
    ("POST", "/api/public/v1/portal/application"),
    ("POST", "/api/public/v1/portal/application/confirm"),
    ("POST", "/api/public/v1/portal/application/question"),
    ("POST", "/api/public/v1/portal/application/answer"),
    # Beitragsänderung (0.6.2)
    ("GET", "/api/public/v1/portal/change/start"),
    ("POST", "/api/public/v1/portal/change/link"),
    ("POST", "/api/public/v1/portal/change/form"),
    ("POST", "/api/public/v1/portal/change"),
}


@pytest.fixture
def clean_scan(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(True))


def _upload(s, kind: str, valid_from, label: str = "Fassung Test", data: bytes = PDF_BYTES, name: str = "text.pdf"):  # noqa: ANN001, ANN202
    return s.client.post(
        f"{ADMIN}/documents",
        data={"kind": kind, "version_label": label, "valid_from": valid_from.isoformat()},
        files={"file": (name, data, "application/pdf")},
    )


def _ready(db, admin) -> None:  # noqa: ANN001
    """Alle Voraussetzungen mit erfundenen Angaben erfüllen."""
    org = organization.Organization.model_validate(
        {
            **organization.get_organization(db).model_dump(),
            "name": "Beispielverein Musterstadt e. V.",
            "street": "Musterweg 1",
            "postal_code": "01234",
            "city": "Beispielstadt",
            "email": "info@beispielverein.example",
            "representatives": [{"name": "Erika Beispiel", "function": "Vorsitzende"}],
        }
    )
    organization.save_organization(db, org, None)
    set_settings(db, app_base_url="https://verein.example")
    cfg = db.get(SmtpConfig, 1)
    cfg.enabled = True
    db.commit()
    yesterday = berlin_today() - timedelta(days=1)
    for kind in ("satzung", "beitragsordnung", "datenschutz"):
        assert _upload(admin, kind, yesterday).status_code == 201


def _put(s, **values):  # noqa: ANN001, ANN003, ANN202
    current = s.client.get(ADMIN).json()
    return s.client.put(ADMIN, json={**current["settings"], **values, "version": current["version"]})


def test_public_routes_are_exactly_the_known_list():
    found = set()
    for ctx in iter_route_contexts(app.routes):
        route = ctx.original_route
        if isinstance(route, APIRoute) and ctx.path.startswith("/api/public/"):
            found |= {(m, ctx.path) for m in ctx.methods or []}
    assert found == EXPECTED_PUBLIC


def test_disabled_by_default_and_answers_unavailable(client):  # noqa: ANN001
    r = client.get(f"{PUBLIC}/info")
    assert r.status_code == 200
    assert r.json()["enabled"] is False and r.json()["message"] == "Das Portal ist derzeit nicht verfügbar."
    assert r.json()["documents"] == [] and r.headers["cache-control"] == "no-store"
    for path in ("/imprint", "/documents/satzung"):
        r = client.get(PUBLIC + path)
        assert r.status_code == 503 and r.json()["code"] == "portal_disabled"


def test_admin_rights(db, client_factory, admin, clean_scan):  # noqa: ANN001
    # Fachliche Rollen sehen die Portal-Einstellungen nicht
    make_role(db, "mv", ["members.read", "members.write"])
    make_user(db, "mv.test", roles=["mv"])
    s = login(client_factory(), "mv.test")
    assert s.client.get(ADMIN).status_code == 403
    # Nur ansehen: keine Änderungen, kein Hochladen
    make_role(db, "portal_view", ["system.portal.read"])
    viewer = make_user(db, "pv.test", roles=["portal_view"], mfa=True)
    v = login(client_factory(), "pv.test", totp_secret=viewer.totp_secret_for_tests)
    assert v.client.get(ADMIN).status_code == 200
    assert _put(v, intro_text="x").status_code == 403
    assert _upload(v, "satzung", berlin_today()).status_code == 403
    # Administrator: alles
    r = admin.client.get(ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["settings"]["enabled"] is False and body["public_path"] == "/portal/"
    assert any("Satzung" in m for m in body["missing"])


def test_enable_requires_all_requirements(db, admin, client, clean_scan):  # noqa: ANN001
    r = _put(admin, enabled=True)
    assert r.status_code == 400 and r.json()["code"] == "portal_not_ready"
    for part in ("Anschrift", "Vertretungsberechtigte", "Satzung", "Beitragsordnung", "Datenschutzhinweise",
                 "Öffentliche Adresse", "E-Mail-Versand"):  # fmt: skip
        assert part in r.json()["message"], part
    _ready(db, admin)
    assert admin.client.get(ADMIN).json()["missing"] == []
    r = _put(admin, enabled=True, intro_text="  Willkommen im Portal.\n\n\n\nZweiter Absatz.  ")
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["intro_text"] == "Willkommen im Portal.\n\nZweiter Absatz."
    # Öffentlich sichtbar: Name, Begrüßung, gültige Fassungen – keine internen Kennungen
    info = client.get(f"{PUBLIC}/info").json()
    assert info["enabled"] is True and info["name"] == "Beispielverein Musterstadt e. V."
    assert [d["kind"] for d in info["documents"]] == ["satzung", "beitragsordnung", "datenschutz"]
    assert all("id" not in d for d in info["documents"])
    imprint = client.get(f"{PUBLIC}/imprint").json()
    assert imprint["city"] == "Beispielstadt" and imprint["representatives"][0]["function"] == "Vorsitzende"
    assert "iban" not in imprint and "tax_number" not in imprint
    pdf = client.get(f"{PUBLIC}/documents/satzung")
    assert pdf.status_code == 200 and pdf.content == PDF_BYTES and pdf.headers["content-type"] == "application/pdf"
    assert client.get(f"{PUBLIC}/documents/unbekannt").status_code == 404
    # Protokoll ohne Texte
    entry = (
        db.execute(
            select(AuditEntry).where(AuditEntry.action == "config.portal.updated").order_by(AuditEntry.id.desc())
        )
        .scalars()
        .first()
    )
    assert entry.details["enabled"] is True and "intro_text" in entry.details["changed"]
    assert "Willkommen" not in str(entry.details)
    # Ausschalten ist jederzeit möglich
    assert _put(admin, enabled=False).status_code == 200
    assert client.get(f"{PUBLIC}/imprint").status_code == 503


def test_settings_conflict_and_validation(admin):  # noqa: ANN001
    current = admin.client.get(ADMIN).json()
    body = {**current["settings"], "version": current["version"]}
    assert admin.client.put(ADMIN, json={**body, "min_fill_seconds": 1}).status_code == 422
    assert admin.client.put(ADMIN, json={**body, "notification_address": "kein-postfach"}).status_code == 422
    assert admin.client.put(ADMIN, json={**body, "unknown": 1}).status_code == 422
    ok = admin.client.put(ADMIN, json={**body, "notification_address": "antraege@beispielverein.example"})
    assert ok.status_code == 200
    assert admin.client.put(ADMIN, json=body).status_code == 409


def test_legal_document_versions(db, admin, clean_scan):  # noqa: ANN001
    today = berlin_today()
    assert _upload(admin, "satzung", today - timedelta(days=400), "Fassung 2025").status_code == 201
    r = _upload(admin, "satzung", today - timedelta(days=500), "älter")
    assert r.status_code == 400 and "später gelten" in r.json()["message"]
    assert _upload(admin, "satzung", today, "Fassung heute").status_code == 201
    r = _upload(admin, "satzung", today + timedelta(days=30), "Fassung künftig", name="../../Satzung neu")
    assert r.status_code == 201
    states = {d["version_label"]: d["state"] for d in r.json()["documents"]}
    assert states == {"Fassung 2025": "abgelöst", "Fassung heute": "gilt heute", "Fassung künftig": "gilt künftig"}
    future = next(d for d in r.json()["documents"] if d["version_label"] == "Fassung künftig")
    assert future["filename"] == "Satzung neu.pdf"
    current = next(d for d in r.json()["documents"] if d["state"] == "gilt heute")
    # Eine gültige Fassung kann nicht zurückgezogen werden, eine künftige mit Grund schon
    r = admin.client.post(f"{ADMIN}/documents/{current['id']}/withdraw", json={"reason": "Test"})
    assert r.status_code == 400 and r.json()["code"] == "legal_document_locked"
    r = admin.client.post(f"{ADMIN}/documents/{future['id']}/withdraw", json={"reason": "Beschluss aufgehoben"})
    assert r.status_code == 200
    assert {d["version_label"]: d["state"] for d in r.json()["documents"]}["Fassung künftig"] == "zurückgezogen"
    # Danach darf wieder eine künftige Fassung folgen
    assert _upload(admin, "satzung", today + timedelta(days=10), "Fassung neu").status_code == 201
    # Ablehnungen: kein PDF, leer, unbekannte Art
    assert _upload(admin, "satzung", today + timedelta(days=60), data=b"GIF89a").json()["code"] == (
        "legal_document_invalid"
    )
    assert _upload(admin, "satzung", today + timedelta(days=60), data=b"").status_code == 400
    assert _upload(admin, "hausordnung", today).status_code == 400
    # Herunterladen intern
    f = admin.client.get(f"{ADMIN}/documents/{current['id']}/file")
    assert f.status_code == 200 and f.content == PDF_BYTES
    actions = list(
        db.execute(select(AuditEntry.action).where(AuditEntry.action.like("config.portal.document%"))).scalars()
    )
    assert actions.count("config.portal.document_added") == 4 and "config.portal.document_withdrawn" in actions


def test_virus_and_scanner_outage_rejected(db, admin, monkeypatch):  # noqa: ANN001
    # EICAR erkennt ClamAV nur am Dateianfang, ein PDF beginnt mit %PDF-: Ergebnis des Scanners wird ersetzt
    monkeypatch.setattr(clamav, "scan_bytes", lambda data: clamav.ScanResult(False, "Eicar-Test-Signature"))
    r = _upload(admin, "satzung", berlin_today())
    assert r.status_code == 400 and r.json()["code"] == "virus_found"

    def unavailable(data: bytes) -> clamav.ScanResult:
        raise clamav.ScannerUnavailable()

    monkeypatch.setattr(clamav, "scan_bytes", unavailable)
    assert _upload(admin, "satzung", berlin_today()).json()["code"] == "scanner_unavailable"
    assert db.execute(select(func.count()).select_from(LegalDocument)).scalar() == 0
    entry = db.execute(select(AuditEntry).where(AuditEntry.action == "config.portal.document_rejected")).scalar_one()
    assert entry.details["signature"] == "Eicar-Test-Signature"


def test_form_token_honeypot_and_rate_limit(db):  # noqa: ANN001
    now = 1_800_000_000.0
    token = svc.issue_form_token(now)
    assert svc.check_form_token(token, 5, now + 1) == "too_fast"
    assert svc.check_form_token(token, 5, now + 6) is None
    assert svc.check_form_token(token, 5, now + 3 * 3600) == "expired"
    assert svc.check_form_token(token.replace(".", ".0", 1), 5, now + 6) == "invalid"
    assert svc.check_form_token(None, 5, now) == "missing"
    # Verstecktes Feld ausgefüllt → still verworfen
    assert svc.check_submission(db, token, "https://spam.example", "192.0.2.10", now + 10).reason == "honeypot"
    # Höchstens 5 Anträge je IP und Stunde (Voreinstellung)
    results = [svc.check_submission(db, token, "", "192.0.2.10", now + 10).accepted for _ in range(6)]
    assert results == [True] * 5 + [False]
    assert svc.check_submission(db, token, "", "192.0.2.11", now + 10).accepted is True
    # Kein Klartext der IP in der Datenbank
    keys = list(db.execute(select(PortalRateEvent.key_hmac)).scalars())
    assert keys and all("192.0.2" not in k for k in keys)


def test_verification_tokens(db):  # noqa: ANN001
    token = svc.issue_verification(db, "application", "Erika@Beispiel.example", None, timedelta(hours=24))
    stored = db.execute(select(PortalVerification)).scalar_one()
    assert token not in stored.token_hash and "beispiel" not in stored.email_hmac.lower()
    assert svc.consume_verification(db, "change", token) is None  # anderer Zweck
    assert svc.consume_verification(db, "application", token) is not None
    assert svc.consume_verification(db, "application", token) is None  # nur einmal
    assert svc.consume_verification(db, "application", "x" * 43) is None
    # Abgelaufen
    expired = svc.issue_verification(db, "application", "erika@beispiel.example", None, timedelta(seconds=-1))
    assert svc.consume_verification(db, "application", expired) is None
    # Höchstens 3 Bestätigungsmails je Adresse und Tag (Groß-/Kleinschreibung egal)
    svc.issue_verification(db, "application", "ERIKA@beispiel.example", None, timedelta(hours=1))
    with pytest.raises(svc.RateLimited):
        svc.issue_verification(db, "application", "erika@beispiel.example", None, timedelta(hours=1))
    # Aufräumen: abgelaufene nach 7 Tagen, Zählereignisse nach 2 Tagen
    later = stored.created_at + timedelta(days=9)
    result = svc.cleanup(db, later)
    assert result["verifications"] == 3 and result["rate_events"] == 3
    db.commit()
