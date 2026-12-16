import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.points.models import PointsEntry


async def balance(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.coalesce(func.sum(PointsEntry.delta), 0)).where(
                PointsEntry.user_id == user_id
            )
        )
    )


async def add(
    db: AsyncSession, user_id: uuid.UUID, delta: int, reason: str, ref: str | None
) -> bool:
    """Начислить один раз на ref. Коммит делает вызывающий."""
    if ref and await db.scalar(
        select(PointsEntry.id).where(PointsEntry.user_id == user_id, PointsEntry.ref == ref)
    ):
        return False
    db.add(PointsEntry(user_id=user_id, delta=delta, reason=reason, ref=ref))
    return True
