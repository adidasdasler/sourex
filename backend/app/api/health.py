from fastapi import APIRouter
from sqlalchemy import text

from app.core.deps import DbSession, RedisDep

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: DbSession, redis: RedisDep) -> dict[str, str]:
    """Проверка, что API, база и Redis на связи."""
    await db.execute(text("SELECT 1"))
    await redis.ping()
    return {"status": "ok", "db": "ok", "redis": "ok"}
