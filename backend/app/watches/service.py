"""Слежение за ценой и наличием.

Проверки расходуют дневной лимит запросов к поставщику, поэтому:
- одну и ту же деталь проверяем одним запросом для всех, кто за ней следит;
- каждую деталь не чаще, чем раз в watch_interval_hours;
- за сутки не больше watch_daily_budget запросов и только пока общий расход
  лимита ниже watch_stop_at_share — живой поиск клиентов важнее.
"""

import logging
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.catalog import service as catalog
from app.catalog.access import can_see_prices
from app.core.config import get_settings
from app.notifications.service import notify
from app.suppliers.base import SupplierError, SupplierOffer
from app.suppliers.registry import get_supplier
from app.watches.models import Watch

log = logging.getLogger("sourex.watches")


def best_state(offers: list[SupplierOffer], brand: str) -> tuple[int | None, bool, str]:
    """Лучшая цена для подписчика среди оригиналов в наличии, есть ли в наличии, название."""
    originals = [o for o in offers if not o.is_cross and o.brand.upper() == brand.upper()]
    if not originals:
        originals = [o for o in offers if not o.is_cross]
    in_stock = [o for o in originals if o.amount > 0]
    name = originals[0].name if originals else ""
    if not in_stock:
        return None, False, name
    return int(min(catalog.sell_price(o.price) for o in in_stock)), True, name


async def add_watch(db: AsyncSession, redis: Redis, user: User, brand: str, code: str) -> Watch:
    brand, code = catalog.normalize_brand(brand), catalog.normalize_code(code)
    w = await db.scalar(
        select(Watch).where(Watch.user_id == user.id, Watch.brand == brand, Watch.code == code)
    )
    if w:
        return w
    offers = await catalog.search_offers(redis, get_supplier(), brand, code)  # из кэша
    price, in_stock, name = best_state(offers, brand)
    w = Watch(
        user_id=user.id,
        brand=brand,
        code=code,
        name=name,
        last_price=price,
        start_price=price,
        in_stock=in_stock,
        checked_at=datetime.now(UTC),
    )
    db.add(w)
    await db.commit()
    return w


async def _budget_left(redis: Redis) -> int:
    s = get_settings()
    today = f"{datetime.now(UTC):%Y%m%d}"
    used_by_watches = int(await redis.get(f"watch:checks:{today}") or 0)
    total = int(await redis.get(f"supplier:{get_supplier().name}:requests:{today}") or 0)
    if total >= s.autoeuro_daily_search_limit * s.watch_stop_at_share:
        return 0
    return max(s.watch_daily_budget - used_by_watches, 0)


async def check_watches(db: AsyncSession, redis: Redis, max_articles: int | None = None) -> dict:
    """Проверить детали, которые давно не проверяли, и разослать уведомления."""
    s = get_settings()
    budget = await _budget_left(redis)
    if max_articles is not None:
        budget = min(budget, max_articles)
    if budget <= 0:
        return {"checked": 0, "notified": 0, "skipped": "budget"}
    stale = datetime.now(UTC) - timedelta(hours=s.watch_interval_hours)
    articles = (
        await db.execute(
            select(Watch.brand, Watch.code, func.min(Watch.checked_at).label("oldest"))
            .where(or_(Watch.checked_at.is_(None), Watch.checked_at < stale))
            .group_by(Watch.brand, Watch.code)
            .order_by(func.min(Watch.checked_at).nulls_first())
            .limit(budget)
        )
    ).all()
    checked = notified = 0
    supplier = get_supplier()
    key = f"watch:checks:{datetime.now(UTC):%Y%m%d}"
    for brand, code, _ in articles:
        try:
            offers = await catalog.search_offers(redis, supplier, brand, code, fresh=True)
        except SupplierError as e:
            log.warning("watch check %s %s failed: %s", brand, code, e)
            break  # лимит или поставщик недоступен: продолжим в следующий раз
        await redis.incr(key)
        await redis.expire(key, 2 * 86400)
        checked += 1
        price, in_stock, name = best_state(offers, brand)
        watches = await db.scalars(select(Watch).where(Watch.brand == brand, Watch.code == code))
        for w in watches:
            notified += await _compare_and_notify(db, w, price, in_stock, name)
    await db.commit()
    return {"checked": checked, "notified": notified}


async def _compare_and_notify(
    db: AsyncSession, w: Watch, price: int | None, in_stock: bool, name: str
) -> int:
    s = get_settings()
    user = await db.get(User, w.user_id)
    title = f"{w.brand} {w.code}"
    link = f"/search?code={w.code}&brand={w.brand}"
    sent = 0
    if user and not user.is_blocked and await can_see_prices(db, user):
        if in_stock and not w.in_stock:
            await notify(
                db,
                user,
                "back_in_stock",
                f"Снова в наличии: {title}",
                f"{name or title} снова в наличии"
                + (f", цена для вас {price:,} ₽.".replace(",", " ") if price else "."),
                link,
            )
            sent += 1
        elif (
            in_stock
            and price is not None
            and w.last_price is not None
            and price <= w.last_price * (1 - s.watch_min_drop_percent / 100)
        ):
            await notify(
                db,
                user,
                "price_drop",
                f"Подешевело: {title}",
                f"{name or title}: было {w.last_price:,} ₽, стало {price:,} ₽.".replace(",", " "),
                link,
            )
            sent += 1
    w.in_stock = in_stock
    if price is not None:
        w.last_price = price
    if name:
        w.name = name
    w.checked_at = datetime.now(UTC)
    return sent
