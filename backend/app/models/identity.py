"""Benutzer, Rollen, Rechte, Sitzungen."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._types import check_in, created_at, updated_at, uuid_pk

ACCOUNT_TYPES = ("local", "ldap")
# Ein Verein je Installation (V-R-01): Rollen gelten vereinsweit. Objektbezogene Prüfungen
# (z. B. eigene Bankzugänge, Portal-Identitäten) erfolgen in app/authz/policy.py.
SCOPE_TYPES = ("global",)
SESSION_STATES = ("active", "suspended", "revoked", "expired")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(check_in("account_type", ACCOUNT_TYPES), name="account_type"),
        CheckConstraint("account_type = 'local' OR password_hash IS NULL", name="ldap_no_password"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    account_type: Mapped[str] = mapped_column(String(10), nullable=False)
    username: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    directory_id: Mapped[str | None] = mapped_column(String(200), unique=True)
    directory_dn: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    last_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    email: Mapped[str | None] = mapped_column(String(320))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Je Konto verlangte Zwei-Faktor-Anmeldung (OE-34); Administrationsrechte verlangen sie immer.
    mfa_enforced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    mfa_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Benachrichtigungsarten, die zusätzlich per E-Mail gehen (TA-M08, NB-1); Voreinstellung: keine.
    notification_email: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), nullable=False, default=list, server_default="{}"
    )
    mfa_pending_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    mfa_recovery_hashes: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    # Zuletzt verwendeter TOTP-Zeitschritt – verhindert die Wiederverwendung eines Codes.
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger)
    ldap_last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}

    role_assignments: Mapped[list["UserRoleAssignment"]] = relationship(
        back_populates="user", foreign_keys="UserRoleAssignment.user_id"
    )

    @property
    def display_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name or self.username


class Permission(Base):
    __tablename__ = "permissions"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    __table_args__ = (CheckConstraint(check_in("kind", ("system", "object")), name="kind"),)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = uuid_pk()
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    permissions: Mapped[list["RolePermission"]] = relationship(cascade="all, delete-orphan", lazy="selectin")

    @property
    def permission_keys(self) -> set[str]:
        return {p.permission_key for p in self.permissions}


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_key: Mapped[str] = mapped_column(ForeignKey("permissions.key", ondelete="CASCADE"), primary_key=True)


class UserRoleAssignment(Base):
    __tablename__ = "user_role_assignments"
    __table_args__ = (
        CheckConstraint(check_in("scope_type", SCOPE_TYPES), name="scope_type"),
        Index("ix_ura_active", "user_id", postgresql_where=text("revoked_at IS NULL")),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = created_at()
    valid_until: Mapped[date | None] = mapped_column(Date)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="role_assignments", foreign_keys=[user_id])
    role: Mapped[Role] = relationship(lazy="joined")


class UserSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint(check_in("state", SESSION_STATES), name="state"),
        CheckConstraint(check_in("auth_method", ACCOUNT_TYPES), name="auth_method"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    auth_method: Mapped[str] = mapped_column(String(10), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    mfa_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mfa_setup_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mfa_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at()
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ldap_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ldap_last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_reason: Mapped[str | None] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(300))

    user: Mapped[User] = relationship(lazy="joined")


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[uuid.UUID] = uuid_pk()
    username_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    account_type: Mapped[str] = mapped_column(String(10), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = created_at()


class KerberosReplay(Base):
    """Bereits verwendete Kerberos-Anmeldetokens (Schutz vor Wiedereinspielen, 0.5.5)."""

    __tablename__ = "kerberos_replay"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = created_at()


__all__ = [
    "User",
    "Permission",
    "Role",
    "RolePermission",
    "UserRoleAssignment",
    "UserSession",
    "LoginAttempt",
    "KerberosReplay",
    "UniqueConstraint",
    "UUID",
]


class UserAvatar(Base):
    """Freiwilliges Profilbild, nur von der Person selbst hochgeladen; wird mit dem Benutzer gelöscht."""

    __tablename__ = "user_avatars"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = updated_at()
