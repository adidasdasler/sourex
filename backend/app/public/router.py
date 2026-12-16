"""Публичная статистика для главной и рекламы: «наши клиенты экономят столько-то»."""

import json
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.deps import DbSession, RedisDep
from app.orders.models import Order, OrderItem

router = APIRouter(prefix="/public", tags=["public"])

CACHE_KEY = "public:stats:v1"
MIN_CLIENTS = 10  # меньше — цифры случайные, не показываем
EXCLUDE = ("canceled", "refund_pending", "awaiting_payment")


async def compute(db) -> dict:
    since = datetime.now(UTC) - timedelta(days=365)
    rows = await db.execute(
        select(Order.user_id, Order.paid_at, OrderItem.price, OrderItem.retail_price, OrderItem.qty)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.paid_at.is_not(None), Order.status.not_in(EXCLUDE))
    )
    total = 0
    year: dict = {}
    for user_id, paid_at, price, retail, qty in rows:
        s = max(retail - price, 0) * qty
        total += s
        if paid_at >= since:
            year[user_id] = year.get(user_id, 0) + s
    orders = await db.scalar(
        select(func.count())
        .select_from(Order)
        .where(Order.paid_at.is_not(None), Order.status.not_in(EXCLUDE))
    )
    clients = len(year)
    return {
        "ready": clients >= MIN_CLIENTS,
        "clients_year": clients,
        "avg_savings_year": round(sum(year.values()) / clients) if clients else 0,
        "total_savings": total,
        "orders": orders or 0,
    }


@router.get("/stats")
async def stats(db: DbSession, redis: RedisDep) -> dict:
    cached = await redis.get(CACHE_KEY)
    if cached:
        return json.loads(cached)
    data = await compute(db)
    await redis.set(CACHE_KEY, json.dumps(data), ex=3600)
    return data
