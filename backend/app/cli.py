"""Kommandozeile für Betrieb und Ersteinrichtung.

verein-cli create-admin --username admin --first-name … --last-name …   (Passwort über Eingabe/STDIN)
verein-cli verify-audit
verein-cli purge-audit-log   (Audit-Einträge älter als die Aufbewahrungsfrist entfernen; Eigentümerrolle)
verein-cli training-data     (nur Übungsinstallation: erfundene Übungsdaten anlegen; Passwort der Übungsbenutzer)
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.authn import passwords
from app.core.config import get_settings
from app.core.time import utcnow
from app.db.session import get_sessionmaker
from app.models import Role, User, UserRoleAssignment
from app.services import audit
from app.services.admin_guard import admin_capable_local_users


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Passwort: ")
    if first != getpass.getpass("Passwort wiederholen: "):
        raise SystemExit("Die Passwörter stimmen nicht überein.")
    return first


def create_admin(args: argparse.Namespace) -> int:
    with get_sessionmaker()() as db:
        if admin_capable_local_users(db) and not args.force:
            print(
                "Es existiert bereits ein aktives Administratorkonto. Weitere Konten bitte über die Oberfläche anlegen."
            )
            return 1
        if db.execute(select(User.id).where(User.username == args.username)).first():
            print("Dieser Benutzername ist bereits vergeben.")
            return 1
        password = _read_password(args.password_stdin)
        problems = passwords.policy_violations(password, args.username)
        if problems:
            print("Passwort entspricht nicht der Richtlinie: " + " ".join(problems))
            return 1
        role = db.execute(select(Role).where(Role.key == "administrator")).scalar_one()
        user = User(
            account_type="local",
            username=args.username,
            first_name=args.first_name,
            last_name=args.last_name,
            email=args.email,
            is_active=True,
            password_hash=passwords.hash_password(password),
            must_change_password=False,
            password_changed_at=utcnow(),
        )
        db.add(user)
        db.flush()
        db.add(UserRoleAssignment(user_id=user.id, role_id=role.id, scope_type="global", reason="Ersteinrichtung"))
        audit.record(
            db,
            "user.created",
            audit.SYSTEM,
            object_type="user",
            object_id=user.id,
            details={"account_type": "local", "via": "cli", "role": "administrator"},
            system=True,
        )
        db.commit()
    print(
        f"Administratorkonto '{args.username}' angelegt. "
        "Bei der ersten Anmeldung wird die Zwei-Faktor-Anmeldung eingerichtet."
    )
    print("Hinweis: Administratoren erhalten keine fachlichen Rechte. Fachrollen bitte gesondert vergeben.")
    return 0


def verify_audit(_: argparse.Namespace) -> int:
    with get_sessionmaker()() as db:
        ok, checked, broken = audit.verify_chain(db)
    if ok:
        print(f"Audit-Protokoll unverändert ({checked} Einträge geprüft).")
        return 0
    print(f"Audit-Protokoll: Kette ab Eintrag {broken} unterbrochen ({checked} Einträge geprüft).")
    return 2


def purge_audit_log(args: argparse.Namespace) -> int:
    """Entfernt Audit-Einträge älter als die Aufbewahrungsfrist (SI-02). Die Laufzeitrolle darf das nicht;
    das Kommando nutzt die Eigentümerrolle der Datenbank (wie die Migration)."""
    from datetime import timedelta

    from sqlalchemy import create_engine, delete, func, text
    from sqlalchemy.orm import Session

    from app.models import AuditEntry
    from app.services.settings import get_system_settings

    s = get_settings()
    engine = create_engine(s.migration_database_url, pool_pre_ping=True)
    with Session(engine) as db:
        months = get_system_settings(db).audit_retention_months
        cutoff = utcnow() - timedelta(days=round(months * 30.44))
        count = db.execute(
            select(func.count()).select_from(AuditEntry).where(AuditEntry.occurred_at < cutoff)
        ).scalar_one()
        if args.dry_run:
            print(f"{count} Audit-Einträge älter als {months} Monate (keine Änderung).")
            return 0
        # Der Schutz-Trigger lässt Löschungen nur im Wartungsmodus dieser Transaktion zu (Migration 0001).
        db.execute(text("SET LOCAL verein.audit_maintenance = 'on'"))
        db.execute(delete(AuditEntry).where(AuditEntry.occurred_at < cutoff))
        db.execute(text("SET LOCAL verein.audit_maintenance = 'off'"))
        audit.record(db, "audit.purged", audit.SYSTEM, details={"removed": count, "months": months}, system=True)
        db.commit()
    engine.dispose()
    print(f"{count} Audit-Einträge älter als {months} Monate entfernt.")
    return 0


def training_data(args: argparse.Namespace) -> int:
    """Übungsdaten in eine leere Übungsinstallation schreiben (0.9.4, AB-2/AB-3)."""
    from app.core.time import berlin_today
    from app.services import training_data as td

    if not get_settings().training_mode:
        print("Übungsdaten gibt es nur in einer Übungsinstallation (VEREIN_TRAINING_MODE=true).")
        return 1
    password = _read_password(args.password_stdin)
    with get_sessionmaker()() as db:
        try:
            counts = td.seed(db, today=berlin_today(), password=password)
        except td.TrainingDataRefused as exc:
            print(str(exc))
            return 1
    print(f"Übungsdaten für „{td.CLUB_NAME}“ angelegt (ÜBUNG – erfundene Daten):")
    for key, label in td.LABELS.items():
        if counts.get(key):
            print(f"  {label}: {counts[key]}")
    users = ", ".join(td.usernames())
    print(f"Übungsbenutzer (alle mit dem eingegebenen Passwort, ohne Zwei-Faktor): {users}")
    for note in td.notes_of(counts):
        print("Hinweis: " + note)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verein-cli", description="VAMIREO.verein – Betriebskommandos")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-admin", help="Erstes lokales Administratorkonto anlegen")
    p.add_argument("--username", required=True)
    p.add_argument("--first-name", required=True)
    p.add_argument("--last-name", required=True)
    p.add_argument("--email")
    p.add_argument("--password-stdin", action="store_true", help="Passwort aus der ersten Zeile von STDIN lesen")
    p.add_argument("--force", action="store_true", help="Auch anlegen, wenn bereits ein Administrator existiert")
    p.set_defaults(func=create_admin)
    sub.add_parser("verify-audit", help="Hash-Kette des Audit-Protokolls prüfen").set_defaults(func=verify_audit)
    p = sub.add_parser("purge-audit-log", help="Audit-Einträge nach Ablauf der Aufbewahrungsfrist entfernen")
    p.add_argument("--dry-run", action="store_true", help="Nur zählen, nichts löschen")
    p.set_defaults(func=purge_audit_log)
    p = sub.add_parser("training-data", help="Nur Übungsinstallation: erfundene Übungsdaten anlegen")
    p.add_argument("--password-stdin", action="store_true", help="Passwort der Übungsbenutzer aus STDIN lesen")
    p.set_defaults(func=training_data)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
