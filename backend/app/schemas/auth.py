import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class LoginRequest(BaseModel):
    account_type: Literal["ldap", "local"]
    username: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=1, max_length=512)


class GrantOut(BaseModel):
    role_key: str
    role_name: str
    scope_type: str


class MeUser(ORM):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    display_name: str
    email: str | None
    account_type: str
    mfa_enabled: bool
    mfa_mandatory: bool = False
    must_change_password: bool


class AppLink(BaseModel):
    key: str
    label: str
    url: str


class WorkspaceOut(BaseModel):
    """Angaben für Kopfzeile und App-Umschalter (nur bei vollständiger Anmeldung)."""

    organization_name: str
    app_links: list[AppLink]
    avatar_url: str | None


class MeOut(BaseModel):
    user: MeUser
    csrf_token: str
    session_stage: Literal["full", "mfa_required", "mfa_setup_required", "password_change_required"]
    permissions: list[str]
    grants: list[GrantOut]
    has_business_role: bool
    workspace: WorkspaceOut | None = None


class MfaCode(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=512)
    new_password: str = Field(min_length=1, max_length=512)
