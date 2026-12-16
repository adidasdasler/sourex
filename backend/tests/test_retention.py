from datetime import date, timedelta

import pytest

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.redis import redis_client
from app.garage.models import ServiceTask
from app.garage.service_book import add_months, send_reminders, task_state
from app.notifications.mailer import get_mailer
from app.suppliers.mock import MockSupplier
from app.watches.service import check_watches
from tests.test_orders import CHECKOUT, GOOD, as_subscriber


@pytest.fixture(autouse=True)
def reset_mock():
    yield
    MockSupplier.price_factor = 1.0
    MockSupplier.out_of_stock = False


# ---------- экономия ----------


async def test_retail_price_visible_to_guest(client):
    r = await client.get("/api/catalog/offers", params={"brand": "KNECHT", "code": "OC90"})
    o = r.json()["offers"][0]
    assert o["price"] is None and float(o["retail_price"]) > 0


async def test_cart_and_total_savings(client):
    await as_subscriber(client)
    cart = (await client.post("/api/cart", json={**GOOD, "qty": 2})).json()
    item = cart["items"][0]
    assert item["retail_price"] > item["price"]
    assert cart["savings"] == (item["retail_price"] - item["price"]) * 2

    s0 = (await client.get("/api/savings")).json()
    assert s0["saved"] == 0 and s0["subscription_spent"] == 490

    r = (await client.post("/api/orders/checkout", json=CHECKOUT)).json()
    await client.post(r["confirmation_url"])
    s1 = (await client.get("/api/savings")).json()
    assert s1["saved"] == cart["savings"] and s1["orders"] == 1
    assert s1["net"] == s1["saved"] - 490
    order = (await client.get(f"/api/orders/{r['order_id']}")).json()
    assert order["savings"] == cart["savings"]


async def test_unpaid_orders_do_not_count(client):
    await as_subscriber(client)
    await client.post("/api/cart", json=GOOD)
    await client.post("/api/orders/checkout", json=CHECKOUT)
    assert (await client.get("/api/savings")).json()["saved"] == 0


# ---------- сервисная книжка ----------


def test_add_months():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 14) == date(2028, 1, 15)


def test_task_state():
    t = ServiceTask(interval_km=10000, interval_months=12, last_done_km=50000)
    assert task_state(t, 55000).status == "ok"
    assert task_state(t, 59500).status == "soon"
    assert task_state(t, 61000).status == "overdue"
    assert task_state(ServiceTask(interval_km=10000), 1000).status == "unknown"
    today = date(2026, 12, 16)
    t2 = ServiceTask(interval_months=12, last_done_at=date(2025, 12, 1))
    st = task_state(t2, None, today)
    assert st.status == "overdue" and st.days_left == -15


async def new_car(client, **extra):
    r = await client.post("/api/garage", json={"title": "Гранта", "mileage_km": 60000, **extra})
    return r.json()["id"]


async def test_vehicle_gets_default_service_book(client):
    await as_subscriber(client)
    vid = await new_car(client)
    book = (await client.get(f"/api/garage/{vid}/service")).json()
    titles = [t["title"] for t in book["tasks"]]
    assert titles[0] == "Масло двигателя и масляный фильтр" and len(titles) == 6
    assert all(t["status"] == "unknown" for t in book["tasks"])


async def test_done_and_status(client):
    await as_subscriber(client)
    vid = await new_car(client)
    oil = (await client.get(f"/api/garage/{vid}/service")).json()["tasks"][0]
    book = (
        await client.post(f"/api/garage/{vid}/service/{oil['id']}/done", json={"km": 52000})
    ).json()
    oil = book["tasks"][0]
    assert oil["last_done_km"] == 52000 and oil["status"] == "ok" and oil["km_left"] == 2000
    await client.patch(f"/api/garage/{vid}", json={"mileage_km": 61500})
    oil = (await client.get(f"/api/garage/{vid}/service")).json()["tasks"][0]
    assert oil["status"] == "soon" and oil["km_left"] == 500


async def test_custom_task_and_validation(client):
    await as_subscriber(client)
    vid = await new_car(client)
    r = await client.post(f"/api/garage/{vid}/service", json={"title": "Антифриз"})
    assert r.status_code == 422
    r = await client.post(
        f"/api/garage/{vid}/service", json={"title": "Антифриз", "interval_months": 36}
    )
    assert r.status_code == 201 and r.json()["tasks"][-1]["title"] == "Антифриз"


async def test_collect_to_cart(client):
    await as_subscriber(client)
    vid = await new_car(client)
    oil = (await client.get(f"/api/garage/{vid}/service")).json()["tasks"][0]
    await client.patch(
        f"/api/garage/{vid}/service/{oil['id']}",
        json={
            "last_done_km": 49000,
            "parts": [
                {"brand": "knecht", "code": "oc-90", "qty": 1},
                {"brand": "X", "code": "NOPE1"},
            ],
        },
    )
    r = await client.post(f"/api/garage/{vid}/service/to-cart", json={})
    res = r.json()
    assert res[0]["ok"] is True
    cart = (await client.get("/api/cart")).json()
    assert cart["items"][0]["code"] == "OC90"


async def test_collect_to_cart_needs_parts(client):
    await as_subscriber(client)
    vid = await new_car(client)
    r = await client.post(f"/api/garage/{vid}/service/to-cart", json={})
    assert r.status_code == 400


async def test_reminders_sent_once(client):
    await as_subscriber(client)
    vid = await new_car(client)
    tasks = (await client.get(f"/api/garage/{vid}/service")).json()["tasks"]
    old = (date.today() - timedelta(days=400)).isoformat()
    await client.patch(f"/api/garage/{vid}/service/{tasks[0]['id']}", json={"last_done_at": old})
    get_mailer().sent.clear()
    async with SessionLocal() as db:
        assert await send_reminders(db) == 1
    async with SessionLocal() as db:
        assert await send_reminders(db) == 0
    assert any("Пора на ТО" in subj for _, subj, _ in get_mailer().sent)
    n = (await client.get("/api/notifications")).json()
    assert n["unread"] == 1 and n["items"][0]["kind"] == "service_due"
    await client.post("/api/notifications/read")
    assert (await client.get("/api/notifications")).json()["unread"] == 0


# ---------- слежение за ценой ----------


async def test_watch_requires_subscription(client):
    from tests.conftest import login

    await login(client)
    r = await client.post("/api/watches", json={"brand": "KNECHT", "code": "OC90"})
    assert r.status_code == 403


async def test_price_drop_notification(client):
    await as_subscriber(client)
    w = (await client.post("/api/watches", json={"brand": "knecht", "code": "oc90"})).json()
    assert w["in_stock"] and w["last_price"] > 0
    # повторно добавить ту же деталь нельзя: вернётся та же запись
    again = (await client.post("/api/watches", json={"brand": "KNECHT", "code": "OC90"})).json()
    assert again["id"] == w["id"]

    async with SessionLocal() as db:  # проверено только что: рано
        assert (await check_watches(db, redis_client))["checked"] == 0

    get_settings().watch_interval_hours = 0
    try:
        MockSupplier.price_factor = 0.8
        async with SessionLocal() as db:
            res = await check_watches(db, redis_client)
        assert res == {"checked": 1, "notified": 1}
        n = (await client.get("/api/notifications")).json()["items"][0]
        assert n["kind"] == "price_drop" and "стало" in n["body"]

        MockSupplier.price_factor = 0.79  # меньше 3% — не пишем
        async with SessionLocal() as db:
            assert (await check_watches(db, redis_client))["notified"] == 0
    finally:
        get_settings().watch_interval_hours = 12


async def test_back_in_stock(client):
    await as_subscriber(client)
    MockSupplier.out_of_stock = True
    w = (await client.post("/api/watches", json={"brand": "MAHLE", "code": "OX1"})).json()
    assert w["in_stock"] is False and w["last_price"] is None
    MockSupplier.out_of_stock = False
    get_settings().watch_interval_hours = 0
    try:
        async with SessionLocal() as db:
            assert (await check_watches(db, redis_client))["notified"] == 1
    finally:
        get_settings().watch_interval_hours = 12
    kinds = [i["kind"] for i in (await client.get("/api/notifications")).json()["items"]]
    assert kinds == ["back_in_stock"]


async def test_watch_budget_respected(client, monkeypatch):
    await as_subscriber(client)
    await client.post("/api/watches", json={"brand": "KNECHT", "code": "OC90"})
    monkeypatch.setattr(get_settings(), "watch_interval_hours", 0)
    monkeypatch.setattr(get_settings(), "watch_daily_budget", 0)
    async with SessionLocal() as db:
        assert (await check_watches(db, redis_client))["skipped"] == "budget"


async def test_watch_list_and_delete(client):
    await as_subscriber(client)
    w = (await client.post("/api/watches", json={"brand": "KNECHT", "code": "OC90"})).json()
    assert len((await client.get("/api/watches")).json()) == 1
    assert (await client.delete(f"/api/watches/{w['id']}")).status_code == 204
    assert (await client.get("/api/watches")).json() == []
