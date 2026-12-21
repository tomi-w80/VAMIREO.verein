"""In der Datenbank gehaltene, ohne Neustart wirksame Konfiguration."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._types import check_in, updated_at


class LdapConfig(Base):
    """Genau eine Zeile (id = 1). Es gibt bewusst keine Option zum Abschalten der Zertifikatsprüfung."""

    __tablename__ = "ldap_config"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        CheckConstraint(check_in("security", ("ldaps", "starttls")), name="security"),
        CheckConstraint(check_in("mode", ("active_directory", "generic")), name="mode"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="active_directory")
    server_hosts: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=636)
    security: Mapped[str] = mapped_column(String(10), nullable=False, default="ldaps")
    base_dn: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bind_dn: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bind_password_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    user_filter: Mapped[str] = mapped_column(
        Text, nullable=False, default="(&(objectCategory=person)(objectClass=user))"
    )
    access_group_dn: Mapped[str] = mapped_column(Text, nullable=False, default="")
    nested_groups: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active_filter: Mapped[str | None] = mapped_column(Text)
    attr_username: Mapped[str] = mapped_column(String(100), nullable=False, default="sAMAccountName")
    attr_directory_id: Mapped[str] = mapped_column(String(100), nullable=False, default="objectGUID")
    attr_first_name: Mapped[str] = mapped_column(String(100), nullable=False, default="givenName")
    attr_last_name: Mapped[str] = mapped_column(String(100), nullable=False, default="sn")
    attr_email: Mapped[str] = mapped_column(String(100), nullable=False, default="mail")
    ca_certificates_pem: Mapped[str] = mapped_column(Text, nullable=False, default="")
    revalidate_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict | list | str | int | bool | None] = mapped_column(JSONB, nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class BrandingAsset(Base):
    """Hochgeladenes Logo. Ohne Eintrag wird das mitgelieferte Original-Logo verwendet."""

    __tablename__ = "branding_assets"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
