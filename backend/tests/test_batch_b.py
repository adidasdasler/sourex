from datetime import UTC, date, datetime, timedelta

from sqlalchemy import update

from app.core.db import SessionLocal
from app.core.redis import redis_client
from app.orders.models import OrderEvent, OrderItem
from app.reliability import service as rel
from tests.conftest import login
from tests.test_orders import GOOD, admin, as_subscriber, order_and_pay  # noqa: F401
from tests.test_retention import reset_mock  # noqa: F401

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


# ---------- честная дата ----------


async def test_eta_in_offers_cart_and_order(client):
    await as_subscriber(client)
    offers = (await client.get(OFFERS[0], params=OFFERS[1])).json()["offers"]
    first = offers[0]
    expected = date.today() + timedelta(days=first["delivery_days_max"] + 3)
    assert date.fromisoformat(first["eta_date"]) == expected
    assert first["reliability"] is None  # заказов ещё нет
    cart = (await client.post("/api/cart", json=GOOD)).json()
    assert cart["items"][0]["eta_date"]
    order = await order_and_pay(client)
    assert order["items"][0]["eta_date"]


async def test_eta_adds_average_delay():
    stats = {"mock|Москва": {"orders": 10, "on_time_percent": 70, "avg_delay_days": 1.2}}
    today = date(2026, 12, 16)
    d = await rel.eta_date(redis_client, "mock", "Москва", 1, today=today, stats=stats)
    assert d == today + timedelta(days=1 + 3 + 2)
    few = {"mock|Москва": {"orders": 2, "on_time_percent": 0, "avg_delay_days": 5}}
    d = await rel.eta_date(redis_client, "mock", "Москва", 1, today=today, stats=few)
    assert d == today + timedelta(days=4)


# ---------- надёжность ----------


async def test_reliability_from_our_orders(client, admin):  # noqa: F811
    await as_subscriber(client)
    ids = []
    for _ in range(5):
        o = await order_and_pay(client)
        await admin.post(f"/api/admin/orders/{o['id']}/approve")
        for st in ["in_transit", "ready"]:
            await admin.post(f"/api/admin/orders/{o['id']}/status", json={"status": st})
        ids.append(o["id"])
    # одна позиция пришла на 4 дня позже обещанного
    async with SessionLocal() as db:
        await db.execute(
            update(OrderItem)
            .where(OrderItem.order_id == ids[0])
            .values(eta_date=datetime.now(UTC).date() - timedelta(days=4))
        )
        await db.commit()
        stats = await rel.refresh(db, redis_client)
    s = stats["mock|Москва"]
    assert s == {"orders": 5, "on_time_percent": 80, "avg_delay_days": 0.8}
    offers = (await client.get(OFFERS[0], params=OFFERS[1])).json()["offers"]
    moscow = next(o for o in offers if o["warehouse"] == "Москва")
    assert moscow["reliability"]["on_time_percent"] == 80
    assert OrderEvent  # импорт для ясности: «ready» берём из истории заказа


# ---------- список «на потом» ----------


async def test_wish_list(client):
    await as_subscriber(client)
    wl = (await client.post("/api/lists", json={"title": "Ремонт подвески"})).json()
    r = await client.post(
        f"/api/lists/{wl['id']}/items", json={"brand": "knecht", "code": "oc 90", "qty": 2}
    )
    lst = r.json()
    item = lst["items"][0]
    assert item["code"] == "OC90" and item["qty"] == 2 and item["price"] > 0
    assert lst["total"] == item["price"] * 2
    # деталь автоматически на слежении
    assert [w["code"] for w in (await client.get("/api/watches")).json()] == ["OC90"]
    # повторное добавление увеличивает количество
    lst = (
        await client.post(f"/api/lists/{wl['id']}/items", json={"brand": "KNECHT", "code": "OC90"})
    ).json()
    assert len(lst["items"]) == 1 and lst["items"][0]["qty"] == 3
    res = (await client.post(f"/api/lists/{wl['id']}/to-cart")).json()
    assert res[0]["ok"]
    assert (await client.get("/api/cart")).json()["items"][0]["qty"] == 3
    lst = (await client.delete(f"/api/lists/{wl['id']}/items/{item['id']}")).json()
    assert lst["items"] == []


async def test_wish_list_requires_subscription(client):
    await login(client)
    assert (await client.post("/api/lists", json={"title": "x"})).status_code == 403


# ---------- смета по ссылке ----------


async def test_estimate_share_flow(client):
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    await as_subscriber(client, "master@example.ru")
    await client.patch("/api/me", json={"name": "Мастер Сергей"})
    await client.post("/api/cart", json={**GOOD, "qty": 2})
    est = (
        await client.post("/api/estimates", json={"title": "ТО Kia Rio", "note": "Масло 5W-30"})
    ).json()
    token = est["token"]
    assert est["total"] > 0 and est["is_mine"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as guest:
        view = (await guest.get(f"/api/estimates/{token}")).json()
        assert view["author"] == "Мастер Сергей" and view["prices_visible"] is False
        assert view["total"] is None and view["items"][0]["price"] is None
        assert view["retail_total"] > 0
        assert (await guest.post(f"/api/estimates/{token}/to-cart")).status_code == 401

        await as_subscriber(guest, "client@example.ru")
        view = (await guest.get(f"/api/estimates/{token}")).json()
        assert view["prices_visible"] and view["total"] == est["total"] and not view["is_mine"]
        res = (await guest.post(f"/api/estimates/{token}/to-cart")).json()
        assert res[0]["ok"]
        assert (await guest.get("/api/cart")).json()["items"][0]["qty"] == 2

    assert len((await client.get("/api/estimates")).json()) == 1
    assert (await client.delete(f"/api/estimates/{token}")).status_code == 204
    assert (await client.get(f"/api/estimates/{token}")).status_code == 404


async def test_estimate_empty_cart(client):
    await as_subscriber(client)
    assert (await client.post("/api/estimates", json={})).status_code == 400
