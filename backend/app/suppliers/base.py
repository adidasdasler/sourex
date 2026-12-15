"""Общая модель поставщика. Каждый поставщик (АвтоЕвро, позже Шате-М, Армтек…)
реализует SupplierClient и отдаёт данные в едином виде."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


class SupplierError(Exception):
    """Поставщик недоступен или вернул ошибку."""


@dataclass(frozen=True, slots=True)
class BrandMatch:
    brand: str
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class SupplierOffer:
    supplier: str
    offer_key: str
    brand: str
    code: str
    name: str
    price: Decimal  # закупочная цена у поставщика, ₽
    amount: int  # сколько есть в наличии
    packing: int  # кратность заказа
    delivery_days_min: int | None
    delivery_days_max: int | None
    returnable: bool
    rejects_percent: float | None  # процент отказов поставщика
    is_cross: bool  # аналог, а не запрошенный артикул
    is_own_stock: bool  # собственный склад поставщика, а не партнёрское предложение
    warehouse: str


@dataclass(frozen=True, slots=True)
class SupplierOrderLine:
    offer_key: str
    quantity: int


@dataclass(frozen=True, slots=True)
class SupplierOrderResult:
    ok: bool
    order_id: str | None
    message: str


class SupplierClient(Protocol):
    name: str

    async def search_brands(self, code: str) -> list[BrandMatch]: ...

    async def search_offers(
        self, brand: str, code: str, with_crosses: bool = True
    ) -> list[SupplierOffer]: ...

    async def create_order(
        self, lines: list[SupplierOrderLine], comment: str
    ) -> SupplierOrderResult: ...
