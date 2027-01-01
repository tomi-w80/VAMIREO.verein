"""Benachrichtigungen je Art auch per E-Mail und neue Hinweise (Phase 0.9.2, TA-M08, TA-K04, NB-1, NB-2).

Ausschließlich erfundene Personen und Beträge (V-X-04). Der E-Mail-Versand wird nur bis zur Ausgangswarteschlange
geprüft (kein Versand an echte Adressen).
"""

from datetime import date
from types import SimpleNamespace

from sqlalchemy import select

from app.core.time import utcnow
from app.models import AuditEntry, EmailMessage, Notification, Setting, User
from app.services import billing, dunning, notifications, outbox, privacy
from tests.api.test_dunning import DUN, _draft, day  # noqa: F401 – Fixtures
from tests.api.test_finance import _invoice, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import login, make_role, make_user, set_settings

NOTE = "/api/internal/v1/notifications/settings"


def _mails(db, user: User) -> list[EmailMessage]:  # noqa: ANN001
    return list(
        db.scalars(
            select(EmailMessage).where(
                EmailMessage.template_key == notifications.MAIL_TEMPLATE, EmailMessage.recipient_user_id == user.id
            )
        )
    )


def _notes(db, user: User, type: str) -> list[Notification]:  # noqa: ANN001
    return list(db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.type == type)))


def _user(db, username: str) -> User:  # noqa: ANN001
    return db.execute(select(User).where(User.username == username)).scalar_one()


def test_settings_offer_kinds_by_rights_default_off_and_audit(db, staff):  # noqa: ANN001, F811
    r = staff.client.get(NOTE)
    assert r.status_code == 200, r.text
    body = r.json()
    keys = [k["key"] for k in body["kinds"]]
    # Mitgliederverwaltung und Abrechnung: Anträge aus dem Portal und die Arten der Abrechnung, nichts aus sys
    assert keys == ["billing.drafts", "approval.pending", "dunning.proposals", "portal_antrag"]
    assert all(k["email"] is False for k in body["kinds"]) and body["email_address"] == "abr.fest@example.invalid"

    r = staff.client.put(NOTE, json={"email_kinds": ["gibt.es.nicht"]})
    assert r.status_code == 400
    r = staff.client.put(NOTE, json={"email_kinds": ["dunning.proposals", "dunning.proposals"]})
    assert r.status_code == 200, r.text
    assert [k["key"] for k in r.json()["kinds"] if k["email"]] == ["dunning.proposals"]
    db.expire_all()
    assert _user(db, "abr.fest").notification_email == ["dunning.proposals"]
    audit = db.scalars(select(AuditEntry).where(AuditEntry.action == "user.notification_email_changed")).one()
    assert audit.details == {"before": [], "after": ["dunning.proposals"]}
    # unverändert speichern erzeugt keinen weiteren Eintrag
    staff.client.put(NOTE, json={"email_kinds": ["dunning.proposals"]})
    assert (
        db.scalar(select(AuditEntry.id).where(AuditEntry.action == "user.notification_email_changed").offset(1)) is None
    )


def test_dunning_proposals_daily_with_mail_only_when_chosen(db, staff, client_factory, day):  # noqa: ANN001, F811
    set_settings(db, app_base_url="https://verein.example.invalid")
    _invoice(db, staff, "Mahnprobe")
    make_user(db, "zweite.abrechnung", roles=["billing"])
    assert staff.client.put(NOTE, json={"email_kinds": ["dunning.proposals"]}).status_code == 200
    db.expire_all()
    anke, other = _user(db, "abr.fest"), _user(db, "zweite.abrechnung")

    assert dunning.notify_proposals(db, date(2027, 3, 16)) == 0  # noch nichts fällig
    assert dunning.notify_proposals(db, date(2027, 3, 17)) == 1
    assert dunning.notify_proposals(db, date(2027, 3, 17)) == 1  # zweiter Lauf am selben Tag: kein zweiter Hinweis
    db.commit()
    assert len(_notes(db, anke, "dunning.proposals")) == 1 and len(_notes(db, other, "dunning.proposals")) == 1
    mails = _mails(db, anke)
    assert len(mails) == 1 and _mails(db, other) == []  # nur wer die Art gewählt hat
    m = mails[0]
    assert m.to_address == "abr.fest@example.invalid"
    assert "Neuer Hinweis: Mahnvorschläge liegen vor" in m.subject
    assert "https://verein.example.invalid/app/abrechnung/mahnungen" in m.body_text
    assert "Mahnprobe" not in m.subject + m.body_text  # keine Namen von Mitgliedern (NB-2, TA-BN02)
    assert "40" not in m.body_text  # keine Beträge

    dunning.notify_proposals(db, date(2027, 3, 18))  # neuer Tag: neuer Hinweis
    db.commit()
    assert len(_notes(db, anke, "dunning.proposals")) == 2 and len(_mails(db, anke)) == 2


def test_approval_pending_only_with_four_eyes_and_not_for_creator(db, staff, client_factory, day):  # noqa: ANN001, F811
    a = _invoice(db, staff, "Vierauge")
    b = _invoice(db, staff, "Zweitauge")
    approver = make_user(db, "freigabe.zwei", roles=["billing"])
    s = login(client_factory(), "freigabe.zwei")
    assert s.client.put(NOTE, json={"email_kinds": ["approval.pending"]}).status_code == 200
    day(date(2027, 3, 17))
    # ohne Vier-Augen-Prinzip kein Hinweis
    assert _draft(staff, [a["recipient_contact_id"]]).status_code == 201
    assert _notes(db, approver, "approval.pending") == []

    db.merge(Setting(key="billing", value={**billing.get_settings(db).model_dump(mode="json"), "four_eyes": True}))
    db.commit()
    assert _draft(staff, [b["recipient_contact_id"]]).status_code == 201
    db.expire_all()
    notes = _notes(db, approver, "approval.pending")
    assert [n.text for n in notes] == ["1 Mahnungsentwürfe warten auf Ihre Freigabe."]
    assert notes[0].link == "/abrechnung/mahnungen"
    assert len(_mails(db, approver)) == 1
    assert _notes(db, _user(db, "abr.fest"), "approval.pending") == []  # nicht an die erstellende Person


def test_privacy_due_at_most_once_a_month(db, monkeypatch):  # noqa: ANN001
    make_role(db, "loeschung", ["privacy.deletions"])
    make_user(db, "loeschen.test", roles=["loeschung"])
    person = _user(db, "loeschen.test")
    monkeypatch.setattr(privacy, "overview", lambda db, _day: SimpleNamespace(candidates=[1, 2]))
    assert privacy.notify_due(db, date(2027, 4, 1)) == 2
    privacy.notify_due(db, date(2027, 4, 20))
    db.commit()
    notes = _notes(db, person, "privacy.due")
    assert len(notes) == 1 and notes[0].text.startswith("2 Einträge in der Löschliste")
    privacy.notify_due(db, date(2027, 5, 2))
    db.commit()
    assert len(_notes(db, person, "privacy.due")) == 2
    assert _mails(db, person) == []  # Voreinstellung: keine E-Mail


def test_failed_notification_mail_does_not_start_a_chain(db, admin):  # noqa: ANN001
    user = _user(db, "admin.test")
    assert admin.client.put(NOTE, json={"email_kinds": ["versand_fehlgeschlagen"]}).status_code == 200
    db.expire_all()
    # eine fehlgeschlagene Benachrichtigungs-E-Mail meldet sich nur in der Glocke
    notifications.notify(db, [user.id], type="versand_fehlgeschlagen", text="Probe", dedup_key="probe")
    db.commit()
    first = _mails(db, user)
    assert len(first) == 1
    msg = first[0]
    msg.attempts = msg.max_attempts - 1
    outbox._failed(db, msg, "Testfehler", utcnow())
    db.commit()
    assert len(_notes(db, user, "versand_fehlgeschlagen")) == 2
    assert len(_mails(db, user)) == 1  # keine weitere E-Mail
