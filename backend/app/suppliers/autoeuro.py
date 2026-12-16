"""Клиент API АвтоЕвро v2: https://api.autoeuro.ru/doc/v2"""

import logging
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.suppliers.base import (
    BrandMatch,
    SupplierError,
    SupplierOffer,
    SupplierOrderLine,
    SupplierOrderResult,
)

log = logging.getLogger("sourex.autoeuro")

BASE_URL = "https://api.autoeuro.ru/api/v2/json"


def _int(v: Any) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _days_until(v: Any) -> int | None:
    """delivery_time приходит датой-временем; переводим в дни от сегодня."""
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace(" ", "T"))
    except ValueError:
        return _int(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return max(0, (dt.date() - datetime.now(UTC).date()).days)


class AutoEuroClient:
    name = "autoeuro"

    def __init__(
        self, api_key: str, delivery_key: str, payer_key: str = "", timeout: float = 15.0
    ) -> None:
        self._delivery_key = delivery_key
        self._payer_key = payer_key
        self._http = httpx.AsyncClient(base_url=BASE_URL, headers={"key": api_key}, timeout=timeout)

    async def _call(self, action: str, params: dict[str, Any] | None = None) -> Any:
        try:
            resp = await self._http.post(f"/{action}/", json=params or {})
        except httpx.HTTPError as e:
            raise SupplierError(f"АвтоЕвро недоступен: {e}") from e
        try:
            payload = resp.json()
        except ValueError as e:
            raise SupplierError(f"АвтоЕвро вернул не JSON ({resp.status_code})") from e
        if resp.status_code != 200 or payload.get("ERROR"):
            log.warning("autoeuro %s error %s: %s", action, resp.status_code, payload.get("ERROR"))
            raise SupplierError(f"Ошибка АвтоЕвро: {payload.get('ERROR')}")
        return payload.get("DATA") or []

    async def search_brands(self, code: str) -> list[BrandMatch]:
        rows = await self._call("search_brands", {"code": code})
        return [BrandMatch(brand=r["brand"], code=r["code"], name=r.get("name", "")) for r in rows]

    async def search_offers(
        self, brand: str, code: str, with_crosses: bool = True
    ) -> list[SupplierOffer]:
        rows = await self._call(
            "search_items",
            {
                "brand": brand,
                "code": code,
                "delivery_key": self._delivery_key,
                "with_crosses": int(with_crosses),
                "with_offers": 1,
            },
        )
        offers = []
        for r in rows:
            try:
                price = Decimal(str(r["price"]))
            except (KeyError, InvalidOperation):
                continue
            offers.append(
                SupplierOffer(
                    supplier=self.name,
                    offer_key=r["offer_key"],
                    brand=r.get("brand", ""),
                    code=r.get("code", ""),
                    name=r.get("name", ""),
                    price=price,
                    amount=_int(r.get("amount")) or 0,
                    packing=_int(r.get("packing")) or 1,
                    delivery_days_min=_days_until(r.get("delivery_time")),
                    delivery_days_max=_days_until(r.get("delivery_time_max")),
                    returnable=bool(_int(r.get("return"))),
                    rejects_percent=float(r["rejects"]) if r.get("rejects") is not None else None,
                    is_cross=bool(_int(r.get("cross"))),
                    is_own_stock=bool(_int(r.get("stock"))),
                    warehouse=r.get("warehouse_name", ""),
                )
            )
        return offers

    async def create_order(
        self, lines: list[SupplierOrderLine], comment: str
    ) -> SupplierOrderResult:
        params = {
            "delivery_key": self._delivery_key,
            "payer_key": self._payer_key,
            "stock_items": [{"offer_key": ln.offer_key, "quantity": ln.quantity} for ln in lines],
            "comment": comment[:250],
            "wait_all_goods": 1,
        }
        data = await self._call("create_order", params)
        row = data[0] if isinstance(data, list) and data else data
        if not isinstance(row, dict):
            return SupplierOrderResult(False, None, "Пустой ответ АвтоЕвро")
        ok = bool(row.get("result")) and row.get("order_id") is not None
        return SupplierOrderResult(
            ok=ok,
            order_id=str(row["order_id"]) if row.get("order_id") is not None else None,
            message=str(row.get("result_description") or ""),
        )
