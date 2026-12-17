from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.notifications.service import notify
from app.orders import service as orders
from app.stock.models import StockItem


def need(item: StockItem) -> int:
    """Сколько докупить, если остаток ниже минимума."""
    if item.qty >= item.min_qty or item.min_qty <= 0:
        return 0
    return item.reorder_qty or max(item.min_qty * 2 - item.qty, 1)


async def reorder(
    db: AsyncSession, redis: Redis, user: User, items: list[StockItem]
) -> list[orders.AddResult]:
    out = []
    for i in items:
        n = need(i)
        if n:
            out.append(await orders.add_best_offer(db, redis, user, i.brand, i.code, n))
    return out


async def auto_reorder(db: AsyncSession, redis: Redis) -> int:
    """Раз в день: кончается то, что помечено «докупать само» — кладём в корзину и сообщаем."""
    day = datetime.now(UTC).strftime("%Y%m%d")
    rows = await db.execute(
        select(StockItem, User)
        .join(User, User.id == StockItem.user_id)
        .where(StockItem.auto_reorder.is_(True), StockItem.qty < StockItem.min_qty)
        .order_by(StockItem.user_id)
    )
    by_user: dict = {}
    for item, user in rows:
        if await redis.set(f"stock:auto:{item.id}:{day}", "1", nx=True, ex=2 * 86400):
            by_user.setdefault(user.id, (user, []))[1].append(item)
    sent = 0
    for user, items in by_user.values():
        added = [r for r in await reorder(db, redis, user, items) if r.ok]
        if not added:
            continue
        names = ", ".join(f"{r.brand} {r.code}" for r in added[:5])
        await notify(
            db,
            user,
            "stock",
            f"Склад: заканчивается {len(added)} поз.",
            f"Положили в корзину: {names}. Проверьте и оформите заказ.",
            "/cart",
        )
        sent += 1
    await db.commit()
    return sent
