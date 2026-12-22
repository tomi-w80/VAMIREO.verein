"""System- und Versionsinformationen, Auswahllisten für die Administration."""

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.version import PRODUCT_NAME, __version__

router = APIRouter(prefix="/admin", tags=["Administration: System"])


@router.get("/system")
def system_info(_: Principal = Depends(require_system("system.info.read")), db: Session = Depends(get_db)) -> dict:
    db_version = db.execute(text("SHOW server_version")).scalar()
    migration = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    redis_ok = False
    try:
        import redis

        redis_ok = bool(redis.Redis.from_url(get_settings().redis_dsn, socket_timeout=2).ping())
    except Exception:  # noqa: BLE001 – nur Statusanzeige
        redis_ok = False
    return {
        "product": PRODUCT_NAME,
        "version": __version__,
        "environment": get_settings().environment,
        "database": {"server_version": db_version, "migration": migration},
        "redis": {"reachable": redis_ok},
    }


@router.get("/user-options")
def user_options(
    _: Principal = Depends(
        require_any_system(
            "system.users.read",
            "system.users.manage",
            "system.org.read",
            "system.org.manage",
            "system.roles.read",
            "system.roles.manage",
        )
    ),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Schlanke Personenliste für Auswahlfelder (nur Name und Benutzername)."""
    users = db.execute(select(User).where(User.is_active.is_(True)).order_by(User.last_name, User.first_name)).scalars()
    return [{"id": str(u.id), "label": f"{u.display_name} ({u.username})"} for u in users]
