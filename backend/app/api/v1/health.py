from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.core.dependencies import DB
from app.core.exceptions import AppError

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "MediNexus AI API"}


@router.get("/health/live")
async def health_live():
    return {
        "status": "ok",
        "service": "MediNexus AI API",
        "checks": {"process": "ok"},
        "environment": get_settings().app_env,
    }


@router.get("/health/ready")
async def health_ready(db: DB):
    settings = get_settings()
    checks = {"database": "ok"}

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise AppError("DB_UNAVAILABLE", "Database is not reachable", 503) from None

    if settings.redis_url:
        try:
            import redis.asyncio as redis
            r = redis.from_url(settings.redis_url)
            await r.ping()
            await r.aclose()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "degraded"

    return {
        "status": "ok",
        "service": "MediNexus AI API",
        "checks": checks,
        "environment": settings.app_env,
        "feature_flags": sorted(settings.enabled_feature_flags),
    }


@router.get("/health/db")
@router.get("/api/health/database")
async def health_db(db: DB):
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise AppError("DB_UNAVAILABLE", "Database is not reachable", 503) from None
    return {"status": "ok", "database": "connected"}


@router.get("/health/redis")
async def health_redis():
    url = get_settings().redis_url
    if not url:
        raise AppError("REDIS_NOT_CONFIGURED", "REDIS_URL is not set", 503)
    try:
        import redis.asyncio as redis
        r = redis.from_url(url)
        await r.ping()
        await r.aclose()
    except Exception:
        raise AppError("REDIS_UNAVAILABLE", "Redis is not reachable", 503) from None
    return {"status": "ok"}
