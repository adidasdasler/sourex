import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal

from redis.asyncio import Redis

from app.catalog.normalize import normalize_code  # noqa: F401  реэкспорт
from app.core.config import get_settings
from app.suppliers.base import BrandMatch, SupplierClient, SupplierError, SupplierOffer

log = logging.getLogger("sourex.catalog")


class SearchLimitExceeded(SupplierError):
    pass


async def _count_request(redis: Redis, supplier: str) -> None:
    """Считаем запросы к поставщику за сутки, чтобы не упереться в его лимит."""
    key = f"supplier:{supplier}:requests:{datetime.now(UTC):%Y%m%d}"
    n = await redis.incr(key)
    if n == 1:
        await redis.expire(key, 2 * 86400)
    limit = get_settings().autoeuro_daily_search_limit
    if n > limit:
        raise SearchLimitExceeded("Дневной лимит запросов к поставщику исчерпан")
    if n == int(limit * 0.8):
        log.warning("supplier %s: 80%% of daily limit used", supplier)


async def search_brands(redis: Redis, supplier: SupplierClient, code: str) -> list[BrandMatch]:
    code = normalize_code(code)
    key = f"cache:{supplier.name}:brands:{code}"
    if cached := await redis.get(key):
        return [BrandMatch(**b) for b in json.loads(cached)]
    await _count_request(redis, supplier.name)
    brands = await supplier.search_brands(code)
    await redis.set(
        key, json.dumps([asdict(b) for b in brands]), ex=get_settings().brands_cache_seconds
    )
    return brands


def _offer_to_json(o: SupplierOffer) -> dict:
    d = asdict(o)
    d["price"] = str(o.price)
    return d


def _offer_from_json(d: dict) -> SupplierOffer:
    return SupplierOffer(**{**d, "price": Decimal(d["price"])})


def normalize_brand(brand: str) -> str:
    return brand.strip().upper()


async def search_offers(
    redis: Redis,
    supplier: SupplierClient,
    brand: str,
    code: str,
    with_crosses: bool = True,
    fresh: bool = False,
) -> list[SupplierOffer]:
    """Предложения по артикулу. fresh=True идёт мимо кэша (перед оплатой заказа)."""
    code = normalize_code(code)
    brand = normalize_brand(brand)
    key = f"cache:{supplier.name}:offers:{brand}:{code}:{int(with_crosses)}"
    if not fresh and (cached := await redis.get(key)):
        return [_offer_from_json(d) for d in json.loads(cached)]
    await _count_request(redis, supplier.name)
    offers = await supplier.search_offers(brand, code, with_crosses)
    await redis.set(
        key,
        json.dumps([_offer_to_json(o) for o in offers]),
        ex=get_settings().offers_cache_seconds,
    )
    return offers


def retail_price(purchase: Decimal) -> Decimal:
    """Примерная розничная цена в обычном магазине: для сравнения и счётчика экономии."""
    markup = Decimal(str(get_settings().retail_markup_percent))
    return (purchase * (1 + markup / 100)).quantize(Decimal("1"), rounding=ROUND_CEILING)


def sell_price(purchase: Decimal) -> Decimal:
    """Цена для подписчика: закупка плюс наценка, округлённая вверх до рубля."""
    markup = Decimal(str(get_settings().subscriber_markup_percent))
    return (purchase * (1 + markup / 100)).quantize(Decimal("1"), rounding=ROUND_CEILING)
