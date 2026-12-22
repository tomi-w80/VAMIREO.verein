"""Windows-Anmeldung (Kerberos/SPNEGO): Einstellungen und Prüfung der Keytab (0.5.5)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authn.kerberos import STRONG_ENCTYPES
from app.authz.principal import Principal
from app.core.config import get_settings
from app.core.errors import conflict
from app.db.session import get_db
from app.services import audit
from app.services.kerberos import (
    KerberosSettings,
    get_kerberos_settings,
    get_kerberos_version,
    keytab_info,
    keytab_problems,
    save_kerberos_settings,
)

router = APIRouter(prefix="/admin/kerberos", tags=["Administration: Windows-Anmeldung"])
_ldap = require_system("system.ldap.manage")
_ldap_view = require_any_system("system.ldap.read", "system.ldap.manage")


class KeytabEntryOut(BaseModel):
    principal: str
    kvno: int
    enctype: str
    strong: bool


class KerberosOut(BaseModel):
    enabled: bool
    realm: str
    auto_login: bool
    version: int
    active: bool
    keytab_present: bool
    keytab_entries: list[KeytabEntryOut]
    problems: list[str]
    service_principal: str


class KerberosIn(KerberosSettings):
    version: int


def _out(db: Session) -> KerberosOut:
    cfg = get_kerberos_settings(db)
    info = keytab_info()
    problems = keytab_problems(info, cfg.realm)
    if cfg.enabled and not cfg.realm:
        problems.append("Bitte den Realm der Domäne eintragen.")
    return KerberosOut(
        enabled=cfg.enabled,
        realm=cfg.realm,
        auto_login=cfg.auto_login,
        version=get_kerberos_version(db),
        active=cfg.enabled and bool(cfg.realm) and not problems,
        keytab_present=info.present,
        keytab_entries=[
            KeytabEntryOut(
                principal=e.principal, kvno=e.kvno, enctype=e.enctype_name, strong=e.enctype in STRONG_ENCTYPES
            )
            for e in info.entries
        ],
        problems=problems,
        service_principal=get_settings().kerberos_service_principal,
    )


@router.get("", response_model=KerberosOut)
def get_kerberos(_: Principal = Depends(_ldap_view), db: Session = Depends(get_db)) -> KerberosOut:
    return _out(db)


@router.put("", response_model=KerberosOut)
def save_kerberos(body: KerberosIn, actor: Principal = Depends(_ldap), db: Session = Depends(get_db)) -> KerberosOut:
    if body.version != get_kerberos_version(db):
        raise conflict(extra={"current_version": get_kerberos_version(db)})
    old = get_kerberos_settings(db)
    new = KerberosSettings.model_validate(body.model_dump(exclude={"version"}))
    changed = sorted(k for k in new.model_fields if getattr(old, k) != getattr(new, k))
    save_kerberos_settings(db, new, actor.user.id)
    audit.record(
        db,
        "config.kerberos.updated",
        actor.actor,
        object_type="config",
        object_id="kerberos",
        details={"changed": changed, "enabled": new.enabled},
    )
    db.commit()
    return _out(db)
