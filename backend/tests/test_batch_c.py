import pytest

from app.recognition.articles import extract_articles
from tests.conftest import login
from tests.test_orders import GOOD, admin, as_subscriber, order_and_pay  # noqa: F401
from tests.test_retention import reset_mock  # noqa: F401

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


# ---------- отзывы ----------


async def received_order(client, admin):  # noqa: F811
    order = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    return order


async def test_review_flow(client, admin):  # noqa: F811
    await as_subscriber(client)
    await client.patch("/api/me", json={"name": "Иван Петров"})
    car = (
        await client.post("/api/garage", json={"make": "Kia", "model": "Rio", "year": 2019})
    ).json()
    order = await order_and_pay(client)
    item_id = order["items"][0]["id"]
    body = {
        "order_item_id": item_id,
        "rating": 5,
        "text": "Встал идеально, не течёт",
        "vehicle_id": car["id"],
    }
    assert (await client.post("/api/reviews", json=body)).status_code == 400  # ещё не получен

    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    todo = (await client.get("/api/reviews/mine/reviewable")).json()
    assert [t["order_item_id"] for t in todo] == [item_id]

    r = await client.post("/api/reviews", json=body)
    assert r.status_code == 201, r.text
    rv = r.json()
    assert rv["vehicle_label"] == "Kia Rio 2019" and rv["author_name"] == "Иван"
    assert (await client.post("/api/reviews", json=body)).status_code == 409
    assert (await client.get("/api/reviews/mine/reviewable")).json() == []

    s = (await client.get("/api/reviews/summary", params={"brands": "KNECHT,BOSCH"})).json()
    assert s == {"KNECHT": {"avg": 5.0, "count": 1}}
    br = (await client.get("/api/reviews/brand/knecht")).json()
    assert br["count"] == 1 and br["items"][0]["text"].startswith("Встал")

    await admin.post(f"/api/admin/reviews/{rv['id']}/hide")
    assert (await client.get("/api/reviews/brand/KNECHT")).json()["count"] == 0


async def test_cannot_review_foreign_item(client, admin):  # noqa: F811
    await as_subscriber(client)
    order = await received_order(client, admin)
    await client.post("/api/auth/logout")
    await login(client, "other@example.ru")
    body = {"order_item_id": order["items"][0]["id"], "rating": 1, "text": "Плохая деталь вообще"}
    assert (await client.post("/api/reviews", json=body)).status_code == 404


# ---------- семейная подписка ----------


async def buy(client, tariff):
    r = await client.post("/api/subscriptions/checkout", json={"tariff": tariff})
    await client.post(r.json()["confirmation_url"])


# ---------- голосовой поиск ----------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("KNECHT\nOC 90\nMade in Germany", "OC90"),
        ("Фильтр масляный ОС90 оригинал", "OC90"),  # кириллица на шильдике
        ("BOSCH 0 986 452 041", "0986452041"),
        ("MANN-FILTER\nW 712/75", "W71275"),
        ("артикул GDB3332 колодки", "GDB3332"),
        ("о эс девять ноль", None),
    ],
)
def test_extract_articles(text, expected):
    got = extract_articles(text)
    if expected is None:
        assert "OC90" not in got
    else:
        assert expected in got


async def test_text_endpoint(client):
    r = await client.post("/api/recognize/text", json={"text": "нужен фильтр OC 90"})
    assert "OC90" in r.json()["candidates"]
