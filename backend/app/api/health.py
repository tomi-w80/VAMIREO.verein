from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/api/health", tags=["Betrieb"])


@router.get("/live")
def live() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready(response: Response, db: Session = Depends(get_db)) -> dict:
    """Bereitschaft: Datenbank und Redis erreichbar. Keine Details nach außen."""
    ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        ok = False
    try:
        import redis

        redis.Redis.from_url(get_settings().redis_dsn, socket_timeout=2).ping()
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "fail"}
