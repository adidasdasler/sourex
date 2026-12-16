from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.billing.models import Tariff
from app.billing.service import grant
from app.core.config import get_settings
from app.core.deps import DbSession
from app.points import service
from app.points.models import PointsEntry

router = APIRouter(prefix="/points", tags=["points"])


class Entry(BaseModel):
    delta: int
    reason: str
    created_at: datetime


@router.get("")
async def my_points(user: CurrentUser, db: DbSession) -> dict:
    rows = await db.scalars(
        select(PointsEntry)
        .where(PointsEntry.user_id == user.id)
        .order_by(PointsEntry.created_at.desc())
        .limit(50)
    )
    s = get_settings()
    return {
        "balance": await service.balance(db, user.id),
        "history": [Entry(delta=e.delta, reason=e.reason, created_at=e.created_at) for e in rows],
        "for_review": s.points_for_review,
        "for_photo": s.points_for_photo,
    }


class RedeemIn(BaseModel):
    tariff: str


@router.post("/redeem")
async def redeem(body: RedeemIn, user: CurrentUser, db: DbSession) -> dict:
    """Оплатить подписку баллами: 1 балл = 1 ₽."""
    t = await db.get(Tariff, body.tariff)
    if t is None or not t.is_active or t.kind != "personal" or t.hours < 720:
        raise HTTPException(422, "Баллами можно оплатить подписку от месяца")
    have = await service.balance(db, user.id)
    if have < t.price:
        raise HTTPException(409, f"Не хватает {t.price - have} баллов")
    await service.add(db, user.id, -t.price, f"Подписка «{t.title}»", None)
    sub = await grant(db, user.id, t)
    return {"balance": have - t.price, "ends_at": sub.ends_at.isoformat()}
