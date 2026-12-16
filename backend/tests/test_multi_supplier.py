import pytest

from app.core.config import get_settings
from app.suppliers import registry
from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import CHECKOUT, admin, reset_mock  # noqa: F401


@pytest.fixture
def two_suppliers(monkeypatch):
    monkeypatch.setattr(get_settings(), "suppliers", ["mock", "mock2"])
    registry.reset()
    yield
    registry.reset()


async def test_search_merges_suppliers(client, two_suppliers):
    r = (await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})).json()
    assert r["suppliers"] == ["Поставщик А", "Поставщик Б"]
    by = {o["supplier"] for o in r["offers"]}
    assert by == {"mock", "mock2"}
    assert any(o["warehouse"] == "Пермь" for o in r["offers"])


async def test_order_split_between_suppliers(client, admin, two_suppliers):  # noqa: F811
    await login(client, "multi@example.ru")
    await buy(client, "1m")
    await client.post(
        "/api/cart", json={"brand": "KNECHT", "code": "OC90", "offer_key": "mock-KNECHT-OC90-0"}
    )
    r = await client.post(
        "/api/cart", json={"brand": "KNECHT", "code": "OC90", "offer_key": "mock2-KNECHT-OC90-0"}
    )
    assert len(r.json()["items"]) == 2
    r = await client.post("/api/orders/checkout", json=CHECKOUT)
    await client.post(r.json()["confirmation_url"])
    order = (await client.get("/api/orders")).json()[0]
    assert order["status"] == "review"  # первый заказ
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    o = next(x for x in (await admin.get("/api/admin/orders", params={"status": "ordered"})).json())
    assert (
        o["supplier_order_id"].startswith("mock:MOCK-") and "mock2:MOCK2-" in o["supplier_order_id"]
    )


async def test_one_supplier_down_others_still_shown(client, two_suppliers, monkeypatch):
    from app.suppliers.base import SupplierError

    async def boom(*a, **k):
        raise SupplierError("down")

    monkeypatch.setattr(registry.get_supplier_by_name("mock2"), "search_offers", boom)
    r = await client.get("/api/catalog/offers", params={"brand": "BOSCH", "code": "0986452041"})
    assert r.status_code == 200 and {o["supplier"] for o in r.json()["offers"]} == {"mock"}
