"""Поиск сразу у нескольких поставщиков: параллельно, с единым списком предложений.
Если один поставщик не ответил, показываем остальных."""

import asyncio
import logging

from app.suppliers.base import (
    BrandMatch,
    SupplierClient,
    SupplierError,
    SupplierOffer,
    SupplierOrderLine,
    SupplierOrderResult,
)

log = logging.getLogger("sourex.suppliers")


class MultiSupplier:
    def __init__(self, clients: list[SupplierClient]) -> None:
        self.clients = clients
        self.name = "+".join(c.name for c in clients)

    async def _all(self, call):
        results = await asyncio.gather(*(call(c) for c in self.clients), return_exceptions=True)
        ok = []
        for c, r in zip(self.clients, results, strict=True):
            if isinstance(r, Exception):
                log.warning("supplier %s failed: %s", c.name, r)
            else:
                ok.append(r)
        if not ok:
            raise SupplierError("Поставщики сейчас не отвечают, попробуйте позже")
        return ok

    async def search_brands(self, code: str) -> list[BrandMatch]:
        seen: dict[str, BrandMatch] = {}
        for found in await self._all(lambda c: c.search_brands(code)):
            for b in found:
                seen.setdefault(b.brand.upper(), b)
        return list(seen.values())

    async def search_offers(
        self, brand: str, code: str, with_crosses: bool = True
    ) -> list[SupplierOffer]:
        parts = await self._all(lambda c: c.search_offers(brand, code, with_crosses))
        return [o for part in parts for o in part]

    async def create_order(
        self, lines: list[SupplierOrderLine], comment: str
    ) -> SupplierOrderResult:
        raise SupplierError("Заказ оформляется у каждого поставщика отдельно")
