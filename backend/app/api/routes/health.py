from fastapi import APIRouter

from app.core.config import get_settings
from app.core.db import get_db_conn
from app.core.redis_client import get_redis_status

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check():
    settings = get_settings()
    db_ok = False
    try:
        with get_db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                db_ok = True
    except Exception:
        db_ok = False

    redis_status = get_redis_status()
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.app_name,
        "database": "connected" if db_ok else "unreachable",
        "redis": redis_status,
        "llm_provider": settings.llm_provider,
    }
