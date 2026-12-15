import json
from decimal import Decimal

import httpx
import pytest

from app.catalog.normalize import normalize_code
from app.core.config import get_settings
from app.suppliers.autoeuro import AutoEuroClient
from tests.conftest import login


def test_normalize_code():
    assert normalize_code(" oc 90-1.") == "OC901"


async def test_brands(client):
    r = await client.get("/api/catalog/brands", params={"code": "oc-90"})
    assert r.status_code == 200
    assert r.json()[0]["code"] == "OC90"


async def test_guest_sees_offers_without_prices(client):
    r = await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})
    assert r.status_code == 200
    body = r.json()
    assert body["prices_visible"] is False
    assert body["offers"] and all(o["price"] is None for o in body["offers"])


async def test_user_without_subscription_sees_no_prices(client):
    await login(client)
    r = await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})
    assert r.json()["prices_visible"] is False


async def test_admin_sees_prices(client):
    await login(client, "admin@sourex.ru")
    r = await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})
    body = r.json()
    assert body["prices_visible"] is True
    assert all(o["price"] is not None for o in body["offers"])
    # сначала оригинал, потом аналоги
    flags = [o["is_cross"] for o in body["offers"]]
    assert flags == sorted(flags)


async def test_offers_are_cached(client, monkeypatch):
    from app.suppliers.mock import MockSupplier

    calls = 0
    orig = MockSupplier.search_offers

    async def counting(self, *a, **kw):
        nonlocal calls
        calls += 1
        return await orig(self, *a, **kw)

    monkeypatch.setattr(MockSupplier, "search_offers", counting)
    for _ in range(3):
        await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})
    assert calls == 1


async def test_daily_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "autoeuro_daily_search_limit", 1)
    assert (await client.get("/api/catalog/brands", params={"code": "AA1"})).status_code == 200
    assert (await client.get("/api/catalog/brands", params={"code": "BB2"})).status_code == 503


@pytest.fixture
def autoeuro():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("key")
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        data = [
            {
                "offer_key": "abc",
                "stock": 1,
                "cross": 0,
                "brand": "KNECHT",
                "code": "OC90",
                "name": "Фильтр",
                "packing": 1,
                "price": "512.40",
                "amount": "7",
                "return": 1,
                "delivery_time": "2026-01-01 10:00:00",
                "delivery_time_max": "2026-01-02 10:00:00",
                "rejects": 3.5,
                "warehouse_name": "Москва",
            },
            {"offer_key": "bad", "price": None},
        ]
        return httpx.Response(200, json={"META": {}, "DATA": data})

    c = AutoEuroClient("KEY", "DLV")
    c._http = httpx.AsyncClient(
        base_url="https://api.autoeuro.ru/api/v2/json",
        headers={"key": "KEY"},
        transport=httpx.MockTransport(handler),
    )
    return c, seen


async def test_autoeuro_client_parses_offers(autoeuro):
    c, seen = autoeuro
    offers = await c.search_offers("KNECHT", "OC90")
    assert seen["key"] == "KEY"
    assert seen["path"].endswith("/search_items/")
    assert seen["body"]["delivery_key"] == "DLV"
    assert len(offers) == 1
    o = offers[0]
    assert o.price == Decimal("512.40") and o.amount == 7 and o.returnable and not o.is_cross


async def test_autoeuro_error():
    def handler(request):
        return httpx.Response(400, json={"META": {}, "ERROR": "bad key"})

    from app.suppliers.base import SupplierError

    c = AutoEuroClient("KEY", "DLV")
    c._http = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(handler))
    with pytest.raises(SupplierError):
        await c.search_brands("OC90")


async def test_autoeuro_create_order():
    from app.suppliers.base import SupplierOrderLine

    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"META": {}, "DATA": {"order_id": 777, "result": True, "result_description": ""}},
        )

    c = AutoEuroClient("KEY", "DLV", "PAYER")
    c._http = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(handler))
    res = await c.create_order([SupplierOrderLine("abc", 2)], "Sourex заказ №1001")
    assert res.ok and res.order_id == "777"
    assert seen["body"]["payer_key"] == "PAYER"
    assert seen["body"]["stock_items"] == [{"offer_key": "abc", "quantity": 2}]
