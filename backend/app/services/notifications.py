"""Benachrichtigungen der Glocke (TA-BN01–BN03), E-Mail je Art (TA-M08, NB-1, NB-2) und Ermittlung der Empfänger."""

import uuid
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.time import berlin_today
from app.models import Notification, Role, RolePermission, User, UserRoleAssignment

#: Vorlage für die E-Mail zu einer Benachrichtigung (sys → E-Mail-Vorlagen, Grundausstattung)
MAIL_TEMPLATE = "benachrichtigung"


@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    #: Rechte, über die eine Person Hinweise dieser Art erhält (für die Auswahl in den Benutzereinstellungen)
    permissions: tuple[str, ...]


#: Arten, die per E-Mail wählbar sind (NB-1). Die Reihenfolge ist die der Benutzereinstellungen.
KINDS: tuple[Kind, ...] = (
    Kind("billing.drafts", "Neue Rechnungsentwürfe", ("billing.prepare", "billing.approve")),
    Kind("approval.pending", "Entwurf wartet auf Ihre Freigabe (Vier-Augen-Prinzip)", ("billing.approve",)),
    Kind("dunning.proposals", "Mahnvorschläge liegen vor", ("billing.prepare",)),
    Kind("portal_antrag", "Anträge aus dem Mitgliederportal", ("portal.applications",)),
    Kind("migration.reconciliation", "Datenübernahme: Abstimmungsprotokolle", ("migration.reconcile",)),
    Kind("privacy.due", "Löschliste: fällige Einträge", ("privacy.deletions",)),
    Kind("versand_fehlgeschlagen", "E-Mail-Versand fehlgeschlagen", ("system.smtp.manage",)),
)
KIND_KEYS = frozenset(k.key for k in KINDS)
_LABELS = {k.key: k.label for k in KINDS}


def _app_link(db: Session, link: str | None) -> str:
    from app.services.settings import get_system_settings

    base = get_system_settings(db).app_base_url
    if not base:
        return "Bitte in VAMIREO.verein unter „Benachrichtigungen“ nachsehen."
    return f"{base}/app{link or '/benachrichtigungen'}"


def _mail(db: Session, user: User, notification_id: uuid.UUID, type: str, text: str, link: str | None) -> None:
    """E-Mail zur Benachrichtigung: nur Hinweistext und Link (NB-2); der Text enthält keine Mitglieds- oder Bankdaten
    (TA-BN02)."""
    from app.services import outbox

    assert user.email
    outbox.queue_mail(
        db,
        MAIL_TEMPLATE,
        user.email,
        {
            "vorname": user.first_name,
            "nachname": user.last_name,
            "betreff": f"Neuer Hinweis: {_LABELS.get(type, 'Benachrichtigung')}",
            "hinweis": text,
            "link": _app_link(db, link),
        },
        ("notification", str(notification_id)),
        idempotency_key=f"notification:{notification_id}",
        recipient_user_id=user.id,
    )


def notify(
    db: Session,
    user_ids: list[uuid.UUID],
    *,
    type: str,
    text: str,
    dedup_key: str,
    link: str | None = None,
    email: bool = True,
) -> None:
    """Legt je Person höchstens eine Benachrichtigung je `dedup_key` an (wiederholte Läufe erzeugen keine Dubletten).

    Hat die Person die Art in ihren Benutzereinstellungen gewählt und eine E-Mail-Adresse, geht der Hinweis zusätzlich
    per E-Mail über die Ausgangswarteschlange (NB-2). ``email=False`` unterdrückt das (z. B. für Hinweise über
    fehlgeschlagene Benachrichtigungs-E-Mails, damit keine Kette entsteht).
    """
    for uid in user_ids:
        new_id = db.execute(
            insert(Notification)
            .values(id=uuid.uuid4(), user_id=uid, type=type, text=text, dedup_key=dedup_key, link=link)
            .on_conflict_do_nothing(constraint="uq_notifications_dedup")
            .returning(Notification.id)
        ).scalar_one_or_none()
        if new_id is None or not email or type not in KIND_KEYS:
            continue
        user = db.get(User, uid)
        if user is not None and user.is_active and user.email and type in (user.notification_email or []):
            _mail(db, user, new_id, type, text, link)


def users_with_permission(db: Session, permission: str) -> list[User]:
    """Aktive Personen, die das Recht über eine gültige Rollenzuweisung halten.

    Administrationsrechte (``system.*``) wirken nur bei lokalen Konten (TA-P01); AD-Konten werden dafür
    nicht berücksichtigt.
    """
    today = berlin_today()
    stmt = (
        select(User)
        .join(UserRoleAssignment, UserRoleAssignment.user_id == User.id)
        .join(Role, Role.id == UserRoleAssignment.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .where(
            User.is_active.is_(True),
            RolePermission.permission_key == permission,
            UserRoleAssignment.revoked_at.is_(None),
            or_(UserRoleAssignment.valid_until.is_(None), UserRoleAssignment.valid_until >= today),
        )
        .distinct()
        .order_by(User.id)
    )
    if permission.startswith("system."):
        stmt = stmt.where(User.account_type == "local")
    return list(db.execute(stmt).scalars())


def approvers_except(db: Session, user_id: uuid.UUID | None) -> list[uuid.UUID]:
    """Personen mit Freigaberecht für Rechnungen und Mahnungen, ohne die erstellende Person (Vier-Augen, NB-1)."""
    return [u.id for u in users_with_permission(db, "billing.approve") if u.id != user_id]


def notify_approval(db: Session, *, creator: uuid.UUID | None, text: str, dedup_key: str, link: str) -> None:
    """Hinweis „Entwurf wartet auf Ihre Freigabe“ – nur bei eingeschaltetem Vier-Augen-Prinzip und nur für Entwürfe,
    die eine Person angelegt hat (automatisch erzeugte Entwürfe meldet „Neue Rechnungsentwürfe“)."""
    from app.services import billing

    if creator is None or not billing.get_settings(db).four_eyes:
        return
    users = approvers_except(db, creator)
    if users:
        notify(db, users, type="approval.pending", text=text, dedup_key=dedup_key, link=link)
