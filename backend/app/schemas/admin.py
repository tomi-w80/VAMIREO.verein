import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.common import ORM
from app.services.settings import SystemSettings


class RoleAssignmentOut(ORM):
    id: uuid.UUID
    role_id: uuid.UUID
    role_name: str
    role_key: str
    scope_type: str
    reason: str | None
    granted_by: uuid.UUID | None
    granted_at: datetime
    valid_until: date | None
    revoked_at: datetime | None
    # Rolle mit Administrationsrechten an einem Domänenkonto: verleiht diese Rechte nicht (TA-P01)
    admin_rights_ineffective: bool = False


class UserListItem(ORM):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    email: str | None
    account_type: str
    is_active: bool
    mfa_enabled: bool
    mfa_enforced: bool
    last_login_at: datetime | None
    role_names: list[str] = []


class UserDetail(UserListItem):
    directory_dn: str | None
    ldap_last_sync_at: datetime | None
    must_change_password: bool
    locked_until: datetime | None
    created_at: datetime
    version: int
    mfa_mandatory: bool = False
    assignments: list[RoleAssignmentOut] = []


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=100, pattern=r"^[A-Za-z0-9._@-]+$")
    first_name: str = Field(min_length=1, max_length=200)
    last_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    password: str = Field(min_length=1, max_length=256)


class UserUpdate(BaseModel):
    version: int
    first_name: str | None = Field(default=None, min_length=1, max_length=200)
    last_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    is_active: bool | None = None
    mfa_enforced: bool | None = None


class PasswordReset(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class RoleAssign(BaseModel):
    role_id: uuid.UUID
    scope_type: Literal["global"] = "global"
    valid_until: date | None = None
    reason: str | None = Field(default=None, max_length=1000)


class PermissionOut(ORM):
    key: str
    category: str
    description: str
    kind: str


class RoleOut(ORM):
    id: uuid.UUID
    key: str
    name: str
    description: str
    is_system: bool
    version: int
    permissions: list[str]
    active_assignments: int = 0


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    permissions: list[str] = []


class RoleUpdate(BaseModel):
    version: int
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    permissions: list[str] | None = None


class LdapConfigOut(BaseModel):
    enabled: bool
    mode: Literal["active_directory", "generic"]
    server_hosts: list[str]
    port: int
    security: Literal["ldaps", "starttls"]
    base_dn: str
    bind_dn: str
    bind_password_set: bool
    user_filter: str
    access_group_dn: str
    nested_groups: bool
    active_filter: str | None
    attr_username: str
    attr_directory_id: str
    attr_first_name: str
    attr_last_name: str
    attr_email: str
    ca_certificates_pem: str
    ca_certificates: list[dict]
    revalidate_interval_seconds: int
    timeout_seconds: int
    version: int
    updated_at: datetime | None


class LdapConfigIn(BaseModel):
    version: int
    enabled: bool
    mode: Literal["active_directory", "generic"]
    server_hosts: list[str] = Field(max_length=10)
    port: int = Field(ge=1, le=65535)
    security: Literal["ldaps", "starttls"]
    base_dn: str = Field(max_length=1000)
    bind_dn: str = Field(max_length=1000)
    # None = unverändert lassen, "" = löschen
    bind_password: str | None = Field(default=None, max_length=512)
    user_filter: str = Field(max_length=2000)
    access_group_dn: str = Field(max_length=1000)
    nested_groups: bool = False
    active_filter: str | None = Field(default=None, max_length=2000)
    attr_username: str = Field(min_length=1, max_length=100)
    attr_directory_id: str = Field(min_length=1, max_length=100)
    attr_first_name: str = Field(min_length=1, max_length=100)
    attr_last_name: str = Field(min_length=1, max_length=100)
    attr_email: str = Field(min_length=1, max_length=100)
    ca_certificates_pem: str = Field(default="", max_length=200_000)
    revalidate_interval_seconds: int = Field(ge=60, le=3600)
    timeout_seconds: int = Field(ge=1, le=30)


class LdapTestUser(BaseModel):
    username: str = Field(min_length=1, max_length=256)
    password: str | None = Field(default=None, max_length=512)


class LdapTestResult(BaseModel):
    success: bool
    message: str
    details: dict = {}


class AuditEntryOut(ORM):
    id: int
    occurred_at: datetime
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    object_type: str | None
    object_id: str | None
    details: dict


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int


class ReleaseNotificationOut(BaseModel):
    version: str
    notified_at: str
    recipients: int


class SystemSettingsOut(SystemSettings):
    version: int
    # Zuletzt per E-Mail gemeldete Version (nur lesend)
    release_notification: ReleaseNotificationOut | None = None


class SystemSettingsIn(BaseModel):
    """Teilaktualisierung: nicht übermittelte Felder behalten ihren Wert; geprüft wird das Ergebnis."""

    model_config = ConfigDict(extra="forbid")
    version: int
    values: dict[str, Any]
