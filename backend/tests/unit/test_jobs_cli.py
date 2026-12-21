"""Hintergrundjobs, CLI und Demodaten (gegen die Testdatenbank)."""

import io
from datetime import timedelta

from sqlalchemy import func, select

from tests.conftest import make_user


def test_sessions_cleanup_marks_and_removes(db):
    from app.authn import sessions
    from app.core.time import utcnow
    from app.models import UserSession
    from app.workers.tasks import sessions_cleanup

    user = make_user(db, "job.person")
    sessions.create(db, user, "local", user_agent=None, mfa_required=False, mfa_setup_required=False)
    old = sessions.create(db, user, "local", user_agent=None, mfa_required=False, mfa_setup_required=False)
    db.commit()
    s_old = db.execute(select(UserSession).where(UserSession.id == old[1].id)).scalar_one()
    s_old.idle_expires_at = utcnow() - timedelta(days=20)
    s_old.absolute_expires_at = utcnow() - timedelta(days=20)
    db.commit()
    assert sessions_cleanup() == 1
    db.expire_all()
    assert db.execute(select(func.count()).select_from(UserSession)).scalar() == 1


def test_login_attempts_cleanup(db):
    from app.core.time import utcnow
    from app.models import LoginAttempt
    from app.workers.tasks import login_attempts_cleanup

    db.add(
        LoginAttempt(
            username_hash="a" * 64, account_type="local", success=False, created_at=utcnow() - timedelta(days=31)
        )
    )
    db.add(LoginAttempt(username_hash="b" * 64, account_type="local", success=False))
    db.commit()
    assert login_attempts_cleanup() == 1


def test_create_admin_cli(db, monkeypatch, client_factory):
    from app.cli import main

    monkeypatch.setattr("sys.stdin", io.StringIO("Erst-Admin-Passwort-2026\n"))
    assert (
        main(
            [
                "create-admin",
                "--username",
                "erst.admin",
                "--first-name",
                "Erst",
                "--last-name",
                "Admin",
                "--password-stdin",
            ]
        )
        == 0
    )
    monkeypatch.setattr("sys.stdin", io.StringIO("Erst-Admin-Passwort-2026\n"))
    assert (
        main(["create-admin", "--username", "zweit.admin", "--first-name", "Z", "--last-name", "A", "--password-stdin"])
        == 1
    )  # existiert bereits
    from tests.conftest import login

    s = login(client_factory(), "erst.admin", "Erst-Admin-Passwort-2026")
    assert s.me["session_stage"] == "mfa_setup_required"
    assert main(["verify-audit"]) == 0


def test_create_admin_rejects_weak_password(monkeypatch):
    from app.cli import main

    monkeypatch.setattr("sys.stdin", io.StringIO("schwach\n"))
    assert (
        main(["create-admin", "--username", "x.admin", "--first-name", "X", "--last-name", "Y", "--password-stdin"])
        == 1
    )
