"""Надёжность поставки и честная дата доставки по нашим собственным заказам.

Для каждого склада поставщика считаем, какая доля позиций пришла в пункт выдачи
не позже обещанной даты и на сколько в среднем опаздывали. Пока заказов мало
(меньше MIN_SAMPLE), рейтинг не показываем, а дату считаем по сроку поставщика.
"""

import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.delivery.providers import get_delivery
from app.orders.models import Order, OrderEvent, OrderItem

MIN_SAMPLE = 5
CACHE_KEY = "reliability:v1"
CACHE_SECONDS = 3600


async def compute(db: AsyncSession) -> dict[str, dict]:
    """{"supplier|склад": {"orders": n, "on_time_percent": p, "avg_delay_days": d}}"""
    ready_at = {
        order_id: at
        for order_id, at in await db.execute(
            select(OrderEvent.order_id, OrderEvent.at).where(OrderEvent.status == "ready")
        )
    }
    stats: dict = defaultdict(lambda: {"n": 0, "on_time": 0, "delay": 0})
    if not ready_at:
        return {}
    rows = await db.execute(
        select(OrderItem.supplier, OrderItem.warehouse, OrderItem.eta_date, OrderItem.order_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(OrderItem.order_id.in_(list(ready_at)), OrderItem.eta_date.is_not(None))
    )
    for supplier, warehouse, eta, order_id in rows:
        got = ready_at[order_id].date()
        s = stats[f"{supplier}|{warehouse}"]
        s["n"] += 1
        late = (got - eta).days
        if late <= 0:
            s["on_time"] += 1
        s["delay"] += max(late, 0)
    return {
        k: {
            "orders": v["n"],
            "on_time_percent": round(v["on_time"] / v["n"] * 100),
            "avg_delay_days": round(v["delay"] / v["n"], 1),
        }
        for k, v in stats.items()
    }


async def refresh(db: AsyncSession, redis: Redis) -> dict:
    data = await compute(db)
    await redis.set(CACHE_KEY, json.dumps(data), ex=CACHE_SECONDS)
    return data


async def cached(redis: Redis) -> dict:
    raw = await redis.get(CACHE_KEY)
    return json.loads(raw) if raw else {}


def rating(stats: dict, supplier: str, warehouse: str) -> dict | None:
    s = stats.get(f"{supplier}|{warehouse}")
    return s if s and s["orders"] >= MIN_SAMPLE else None


async def eta_date(
    redis: Redis,
    supplier: str,
    warehouse: str,
    supplier_days: int | None,
    today: date | None = None,
    stats: dict | None = None,
) -> date | None:
    """«Привезём до…»: срок поставщика + доставка до пункта выдачи
    + средняя задержка этого склада по нашим заказам (если данных достаточно)."""
    if supplier_days is None:
        return None
    today = today or datetime.now(UTC).date()
    stats = stats if stats is not None else await cached(redis)
    r = rating(stats, supplier, warehouse)
    extra = round(r["avg_delay_days"] + 0.49) if r else 0
    return today + timedelta(days=supplier_days + get_delivery().max_days + extra)
