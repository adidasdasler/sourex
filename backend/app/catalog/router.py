from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.auth.deps import OptionalUser
from app.catalog import service
from app.catalog.access import can_see_prices
from app.catalog.normalize import normalize_code
from app.core.deps import DbSession, RedisDep
from app.reliability import service as reliability
from app.suppliers.base import SupplierError
from app.suppliers.registry import TITLES, get_supplier, supplier_names

router = APIRouter(prefix="/catalog", tags=["catalog"])


class BrandOut(BaseModel):
    brand: str
    code: str
    name: str


class OfferOut(BaseModel):
    offer_key: str
    supplier: str = ""
    supplier_title: str = ""
    brand: str
    code: str
    name: str
    price: Decimal | None  # None, если у пользователя нет подписки
    retail_price: Decimal  # примерная цена в рознице, видна всем
    amount: int
    packing: int
    delivery_days_min: int | None
    delivery_days_max: int | None
    returnable: bool
    rejects_percent: float | None
    is_cross: bool
    warehouse: str
    eta_date: date | None  # «привезём до»
    reliability: dict | None  # {"orders", "on_time_percent", "avg_delay_days"} или None


class OffersOut(BaseModel):
    prices_visible: bool
    offers: list[OfferOut]
    suppliers: list[str] = []  # у кого искали (названия для клиента)


Code = Annotated[str, Query(min_length=2, max_length=64)]


def _supplier_error(e: SupplierError) -> HTTPException:
    return HTTPException(503, str(e) or "Поставщик временно недоступен")


@router.get("/brands")
async def brands(code: Code, redis: RedisDep) -> list[BrandOut]:
    """Шаг 1 поиска: по артикулу найти, каким брендам он принадлежит."""
    if len(normalize_code(code)) < 2:
        raise HTTPException(422, "Слишком короткий артикул")
    try:
        found = await service.search_brands(redis, get_supplier(), code)
    except SupplierError as e:
        raise _supplier_error(e) from e
    return [BrandOut(brand=b.brand, code=b.code, name=b.name) for b in found]


@router.get("/offers")
async def offers(
    brand: Annotated[str, Query(min_length=1, max_length=64)],
    code: Code,
    redis: RedisDep,
    db: DbSession,
    user: OptionalUser,
    crosses: bool = True,
) -> OffersOut:
    """Шаг 2: предложения по бренду и артикулу. Цены видят только подписчики."""
    try:
        found = await service.search_offers(redis, get_supplier(), brand, code, crosses)
    except SupplierError as e:
        raise _supplier_error(e) from e
    visible = await can_see_prices(db, user)
    stats = await reliability.cached(redis)
    found = sorted(found, key=lambda o: (o.is_cross, o.delivery_days_min or 0, o.price))
    return OffersOut(
        prices_visible=visible,
        suppliers=[TITLES.get(n, n) for n in supplier_names()],
        offers=[
            OfferOut(
                offer_key=o.offer_key,
                supplier=o.supplier,
                supplier_title=TITLES.get(o.supplier, o.supplier),
                brand=o.brand,
                code=o.code,
                name=o.name,
                price=service.sell_price(o.price) if visible else None,
                retail_price=service.retail_price(o.price),
                amount=o.amount,
                packing=o.packing,
                delivery_days_min=o.delivery_days_min,
                delivery_days_max=o.delivery_days_max,
                returnable=o.returnable,
                rejects_percent=o.rejects_percent,
                is_cross=o.is_cross,
                warehouse=o.warehouse,
                eta_date=await reliability.eta_date(
                    redis, o.supplier, o.warehouse, o.delivery_days_max, stats=stats
                ),
                reliability=reliability.rating(stats, o.supplier, o.warehouse),
            )
            for o in found
        ],
    )
