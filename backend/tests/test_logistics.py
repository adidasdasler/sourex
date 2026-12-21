import json

import httpx

from app.core.config import get_settings
from app.delivery import logistics
from app.delivery.yandex import Contact, YandexDelivery
from tests.test_orders import CHECKOUT, GOOD, admin, as_subscriber, reset_mock  # noqa: F401

PERM = {
    **{k: v for k, v in CHECKOUT.items() if k != "point_id"},
    "city": "Пермь",
    "method": "courier",
    "address": "ул. Ленина, 10",
}


def fake_yandex(seen: list):
    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.url.path, json.loads(req.content), req.headers.get("authorization")))
        if req.url.path.endswith("/check-price"):
            return httpx.Response(200, json={"price": "312.40", "currency_rules": {}})
        return httpx.Response(200, json={"id": "claim-42", "status": "new"})

    return httpx.MockTransport(handler)


async def test_options_by_city(client):
    perm = (await client.get("/api/delivery/options", params={"city": "Пермь"})).json()
    assert [m["code"] for m in perm["methods"]] == ["courier"]
    msk = (await client.get("/api/delivery/options", params={"city": "москва"})).json()
    assert [m["code"] for m in msk["methods"]] == ["courier", "pickup"]
    assert msk["methods"][1]["points"]
    r = await client.get("/api/delivery/options", params={"city": "Казань"})
    assert r.status_code == 422


async def test_quote_without_key_is_estimate(client):
    q = (
        await client.post(
            "/api/delivery/quote",
            json={"city": "Пермь", "method": "courier", "address": "ул. Ленина, 10"},
        )
    ).json()
    assert q["estimated"] and q["price"] == 400 and q["point"]["address"].startswith("Пермь")
    bad = await client.post("/api/delivery/quote", json={"city": "Пермь", "method": "pickup"})
    assert bad.status_code == 422


async def test_yandex_client_price_and_claim():
    seen: list = []
    y = YandexDelivery("tkn", transport=fake_yandex(seen))
    assert await y.check_price("Пермь, склад", "Пермь, ул. Ленина, 10") == 313
    path, body, auth = seen[0]
    assert auth == "Bearer tkn" and body["route_points"][1]["fullname"].endswith("10")
    cid = await y.create_claim(
        "A", "B", Contact("Склад", "+70000000000"), Contact("Иван", "+79990000000"), "x", "c"
    )
    assert cid == "claim-42" and seen[1][1]["route_points"][1]["type"] == "destination"


async def test_courier_order_and_call(client, admin, monkeypatch):  # noqa: F811
    seen: list = []
    s = get_settings()
    monkeypatch.setattr(s, "yandex_delivery_token", "tkn")
    monkeypatch.setattr(s, "delivery_origins", {"Пермь": "Пермь, склад AutoEuro"})
    monkeypatch.setattr(s, "courier_buffer", 50)
    real = YandexDelivery
    monkeypatch.setattr(logistics, "YandexDelivery", lambda t: real(t, fake_yandex(seen)))

    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    r = await client.post("/api/orders/checkout", json=PERM)
    assert r.status_code == 200, r.text
    body = r.json()
    await client.post(body["confirmation_url"])
    order = (await client.get(f"/api/orders/{body['order_id']}")).json()
    assert order["delivery_price"] == 363  # 313 + запас 50
    assert order["delivery_point"]["method"] == "courier"

    oid = body["order_id"]
    await admin.post(f"/api/admin/orders/{oid}/approve")
    r = await admin.post(f"/api/admin/orders/{oid}/courier")
    assert r.status_code == 200 and r.json()["claim_id"] == "claim-42"
    assert (await admin.post(f"/api/admin/orders/{oid}/courier")).status_code == 409


async def test_pickup_order_cannot_call_courier(client, admin):  # noqa: F811
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    body = (await client.post("/api/orders/checkout", json=CHECKOUT)).json()
    await client.post(body["confirmation_url"])
    r = await admin.post(f"/api/admin/orders/{body['order_id']}/courier")
    assert r.status_code == 409
