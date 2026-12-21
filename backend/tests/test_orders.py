import pytest

from app.orders.models import Order
from app.suppliers.mock import MockSupplier
from tests.conftest import login

ADMIN = "admin@sourex.ru"
GOOD = {"brand": "KNECHT", "code": "OC90", "offer_key": "mock-KNECHT-OC90-0"}  # с возвратом
NO_RETURN = {"brand": "KNECHT", "code": "OC90", "offer_key": "mock-KNECHT-OC90-1"}
CHECKOUT = {"point_id": "msk-1", "recipient_name": "Иван", "recipient_phone": "+79991234567"}


@pytest.fixture(autouse=True)
def reset_mock():
    yield
    MockSupplier.price_factor = 1.0
    MockSupplier.fail_next_order = False
    MockSupplier.out_of_stock = False


async def subscribe(client):
    r = await client.post("/api/subscriptions/checkout", json={"tariff": "1m"})
    await client.post(r.json()["confirmation_url"])


async def as_subscriber(client, email="buyer@example.ru"):
    user = await login(client, email)
    await subscribe(client)
    return user


async def order_and_pay(client, offer=GOOD, qty=1):
    r = await client.post("/api/cart", json={**offer, "qty": qty})
    assert r.status_code == 200, r.text
    r = await client.post("/api/orders/checkout", json=CHECKOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (await client.post(body["confirmation_url"])).status_code == 204
    return (await client.get(f"/api/orders/{body['order_id']}")).json()


async def handover_code(order_id) -> str:
    import uuid

    from app.core.db import SessionLocal

    async with SessionLocal() as s:
        return (await s.get(Order, uuid.UUID(str(order_id)))).handover_code


async def complete(admin, order_id):
    """Довести заказ до «Выполнен»: в пути, в пункте выдачи, подтверждение кодом получения."""
    for st in ["in_transit", "ready"]:
        await admin.post(f"/api/admin/orders/{order_id}/status", json={"status": st})
    code = await handover_code(order_id)
    r = await admin.post(f"/api/admin/orders/{order_id}/handover", json={"code": code})
    assert r.status_code == 200, r.text
    return r.json()


async def switch_to_admin(client):
    await client.post("/api/auth/logout")
    await login(client, ADMIN)


async def test_cart_requires_subscription(client):
    await login(client)
    r = await client.post("/api/cart", json=GOOD)
    assert r.status_code == 403


async def test_cart_add_and_change_qty(client):
    await as_subscriber(client)
    r = await client.post("/api/cart", json={**GOOD, "qty": 2})
    cart = r.json()
    assert cart["items"][0]["qty"] == 2
    assert cart["subtotal"] == cart["items"][0]["price"] * 2
    item_id = cart["items"][0]["id"]
    r = await client.patch(f"/api/cart/{item_id}", json={"qty": 0})
    assert r.json()["items"] == []
    r = await client.post("/api/cart", json={**GOOD, "qty": 999})
    assert r.status_code == 409


async def test_unknown_offer(client):
    await as_subscriber(client)
    r = await client.post("/api/cart", json={**GOOD, "offer_key": "nope"})
    assert r.status_code == 409


async def test_first_order_goes_to_review_then_admin_approves(client):
    await as_subscriber(client)
    order = await order_and_pay(client)
    assert order["status"] == "review"
    assert order["total"] == order["subtotal"] + 350
    assert (await client.get("/api/cart")).json()["items"] == []

    await switch_to_admin(client)
    adm = (await client.get(f"/api/admin/orders/{order['id']}")).json()
    assert "Первый заказ клиента" in adm["review_reasons"]
    assert adm["user_email"] == "buyer@example.ru"
    r = await client.post(f"/api/admin/orders/{order['id']}/approve")
    assert r.json()["status"] == "ordered"
    assert r.json()["supplier_order_id"].startswith("MOCK-")

    for st in ["in_transit", "ready"]:
        r = await client.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
        assert r.json()["status"] == st
    bad = await client.post(f"/api/admin/orders/{order['id']}/status", json={"status": "completed"})
    assert bad.status_code == 400  # выполнен только по коду получения
    wrong = await client.post(f"/api/admin/orders/{order['id']}/handover", json={"code": "0000000"})
    assert wrong.status_code == 400
    r = await client.post(
        f"/api/admin/orders/{order['id']}/handover",
        json={"code": await handover_code(order["id"])},
    )
    assert r.json()["status"] == "completed" and r.json()["status_title"] == "Выполнен"
    r = await client.post(f"/api/admin/orders/{order['id']}/status", json={"status": "ready"})
    assert r.status_code == 400


@pytest.fixture
async def admin():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await login(c, ADMIN)
        yield c


async def test_second_simple_order_goes_straight_to_supplier(client, admin):
    await as_subscriber(client)
    first = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{first['id']}/approve")
    second = await order_and_pay(client)
    assert second["status"] == "ordered"
    assert [e["status"] for e in second["events"]] == ["awaiting_payment", "paid", "ordered"]


async def test_non_returnable_goes_to_review(client, admin):
    await as_subscriber(client)
    first = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{first['id']}/approve")
    order = await order_and_pay(client, NO_RETURN)
    assert order["status"] == "review"


async def test_price_change_before_checkout_updates_cart(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    old = (await client.get("/api/cart")).json()["items"][0]["price"]
    MockSupplier.price_factor = 1.2
    r = await client.post("/api/orders/checkout", json=CHECKOUT)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "cart_changed"
    new = (await client.get("/api/cart")).json()["items"][0]["price"]
    assert new > old
    assert (await client.post("/api/orders/checkout", json=CHECKOUT)).status_code == 200


async def test_price_up_after_payment_goes_to_review(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    r = (await client.post("/api/orders/checkout", json=CHECKOUT)).json()
    MockSupplier.price_factor = 1.1
    await client.post(r["confirmation_url"])
    await switch_to_admin(client)
    adm = (await client.get(f"/api/admin/orders/{r['order_id']}")).json()
    assert adm["status"] == "review"
    assert any("подорожал" in x for x in adm["review_reasons"])


async def test_supplier_failure_and_retry(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "review_first_order", False)
    await as_subscriber(client)
    MockSupplier.fail_next_order = True
    order = await order_and_pay(client)
    assert order["status"] == "supplier_error"
    await switch_to_admin(client)
    r = await client.post(f"/api/admin/orders/{order['id']}/approve")
    assert r.json()["status"] == "ordered"
    stats = (await client.get("/api/admin/stats")).json()
    assert stats["orders_need_attention"] == 0


async def test_cancel_and_reject(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    r = (await client.post("/api/orders/checkout", json=CHECKOUT)).json()
    order = (await client.post(f"/api/orders/{r['order_id']}/cancel")).json()
    assert order["status"] == "canceled"

    paid = await order_and_pay(client)
    assert paid["status"] == "review"
    await switch_to_admin(client)
    r = await client.post(
        f"/api/admin/orders/{paid['id']}/reject", json={"reason": "Нет в наличии"}
    )
    assert r.json()["status"] == "refund_pending"


async def test_orders_are_private(client):
    await as_subscriber(client)
    order = await order_and_pay(client)
    await client.post("/api/auth/logout")
    await login(client, "other@example.ru")
    assert (await client.get(f"/api/orders/{order['id']}")).status_code == 404
    assert (await client.get("/api/orders")).json() == []


async def test_pending_order_has_payment_url(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    await client.post("/api/orders/checkout", json=CHECKOUT)
    orders = (await client.get("/api/orders")).json()
    assert orders[0]["status"] == "awaiting_payment" and orders[0]["payment_url"]


async def test_delivery_points(client):
    r = (await client.get("/api/delivery/points", params={"city": "Москва"})).json()
    assert [p["id"] for p in r["points"]] == ["msk-1", "msk-2"] and r["price"] == 350


async def test_bad_point(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    r = await client.post("/api/orders/checkout", json={**CHECKOUT, "point_id": "zzz"})
    assert r.status_code == 400
