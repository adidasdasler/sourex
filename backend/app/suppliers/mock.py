"""Тестовый поставщик: детерминированные данные без обращения к сети.
Используется в разработке, пока нет ключа API, и в тестах."""

import hashlib
import itertools
from decimal import Decimal

from app.suppliers.base import BrandMatch, SupplierOffer, SupplierOrderLine, SupplierOrderResult

_BRANDS = ["KNECHT", "MANN-FILTER", "BOSCH", "MAHLE"]


def _seed(*parts: str) -> int:
    return int(hashlib.md5(":".join(parts).encode()).hexdigest()[:8], 16)


class MockSupplier:
    name = "mock"
    warehouses = ("Москва", "Партнёр")
    _order_ids = itertools.count(100001)
    # для тестов: следующая попытка заказа завершится отказом
    fail_next_order = False
    # для тестов: множитель цены, чтобы имитировать подорожание
    price_factor = 1.0
    # для тестов: всё «закончилось»
    out_of_stock = False

    async def search_brands(self, code: str) -> list[BrandMatch]:
        n = 1 + _seed(code) % 3
        return [BrandMatch(brand=b, code=code, name=f"Деталь {code}") for b in _BRANDS[:n]]

    async def search_offers(
        self, brand: str, code: str, with_crosses: bool = True
    ) -> list[SupplierOffer]:
        targets = [(brand, code, False)]
        if with_crosses:
            targets += [(b, f"{code}X", True) for b in _BRANDS if b != brand][:2]
        offers = []
        for b, c, cross in targets:
            for i in range(2):
                s = _seed(self.name, b, c, str(i)) if self.name != "mock" else _seed(b, c, str(i))
                offers.append(
                    SupplierOffer(
                        supplier=self.name,
                        offer_key=f"{self.name}-{b}-{c}-{i}",
                        brand=b,
                        code=c,
                        name=f"Фильтр масляный {b} {c}",
                        price=(Decimal(300 + s % 2700) * Decimal(str(self.price_factor))).quantize(
                            Decimal("0.01")
                        ),
                        amount=0 if self.out_of_stock else 1 + s % 20,
                        packing=1,
                        delivery_days_min=i * 2,
                        delivery_days_max=i * 2 + 1,
                        returnable=i == 0,
                        rejects_percent=float(s % 15),
                        is_cross=cross,
                        is_own_stock=i == 0,
                        warehouse=self.warehouses[i],
                    )
                )
        return offers

    async def create_order(
        self, lines: list[SupplierOrderLine], comment: str
    ) -> SupplierOrderResult:
        if MockSupplier.fail_next_order:
            MockSupplier.fail_next_order = False
            return SupplierOrderResult(False, None, "Тестовый отказ поставщика")
        return SupplierOrderResult(True, f"{self.name.upper()}-{next(self._order_ids)}", "Принят")


class MockSupplierB(MockSupplier):
    """Второй тестовый поставщик: проверяем поиск сразу у нескольких."""

    name = "mock2"
    warehouses = ("Пермь", "Екатеринбург")
