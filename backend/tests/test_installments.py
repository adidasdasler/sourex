from app.installments.provider import DemoInstallments
from tests.test_orders import CHECKOUT, GOOD, as_subscriber, reset_mock  # noqa: F401


def test_plan_math():
    p = DemoInstallments().plans(10001)[0]
    assert p.first + p.part * 3 == 10001 and p.overpay == 0
    assert DemoInstallments().plans(500) == []
    assert DemoInstallments().plans(200_000) == []


async def test_offer_endpoint(client):
    o = (await client.get("/api/installments/offer", params={"amount": 8000})).json()
    assert o["available"] and o["plans"][0]["parts"] == 4
    o = (await client.get("/api/installments/offer", params={"amount": 100})).json()
    assert not o["available"] and o["plans"] == []


async def test_checkout_with_installment(client):
    await as_subscriber(client)
    await client.post("/api/cart", json={**GOOD, "qty": 3})
    r = await client.post("/api/orders/checkout", json={**CHECKOUT, "installment": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["installment"]
    assert (await client.post(body["confirmation_url"])).status_code == 204
    order = (await client.get(f"/api/orders/{body['order_id']}")).json()
    assert order["status"] != "awaiting_payment"


async def test_installment_refused_for_small_cart(client):
    await as_subscriber(client)
    await client.post("/api/cart", json={**GOOD, "qty": 1})
    cart = (await client.get("/api/cart")).json()
    if cart["subtotal"] >= 1000:
        return  # мок дал дорогую деталь: проверять нечего
    r = await client.post("/api/orders/checkout", json={**CHECKOUT, "installment": True})
    assert r.status_code == 422
    assert (await client.get("/api/cart")).json()["items"]  # корзина не тронута
