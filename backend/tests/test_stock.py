from app.core.db import SessionLocal
from app.core.redis import get_redis
from app.stock.service import auto_reorder
from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import CHECKOUT, GOOD, admin, reset_mock  # noqa: F401

FILTER = {"brand": "knecht", "code": "oc90", "name": "Фильтр масляный", "qty": 5, "min_qty": 4}


async def biz(client, email="master@example.ru"):
    await login(client, email)
    await buy(client, "biz1m")


async def test_stock_requires_business(client):
    await login(client)
    await buy(client, "1m")
    assert (await client.get("/api/business/stock")).status_code == 403


async def test_stock_use_and_reorder(client):
    await biz(client)
    it = (await client.post("/api/business/stock", json=FILTER)).json()
    assert it["brand"] == "KNECHT" and not it["low"] and it["need"] == 0
    assert (await client.post("/api/business/stock", json=FILTER)).status_code == 409
    r = await client.post(f"/api/business/stock/{it['id']}/use", json={"qty": 9})
    assert r.status_code == 409
    it = (await client.post(f"/api/business/stock/{it['id']}/use", json={"qty": 3})).json()
    assert it["qty"] == 2 and it["low"] and it["need"] == 6
    res = (await client.post("/api/business/stock/reorder")).json()
    assert res[0]["ok"], res
    cart = (await client.get("/api/cart")).json()
    assert cart["items"][0]["qty"] >= 6


async def test_auto_reorder_once_a_day(client):
    await biz(client)
    await client.post(
        "/api/business/stock", json={**FILTER, "qty": 1, "auto_reorder": True, "reorder_qty": 3}
    )
    async with SessionLocal() as db:
        assert await auto_reorder(db, get_redis()) == 1
    async with SessionLocal() as db:
        assert await auto_reorder(db, get_redis()) == 0
    assert (await client.get("/api/cart")).json()["items"][0]["qty"] >= 3


async def test_receive_order_into_stock(client, admin):  # noqa: F811
    await biz(client)
    await client.post("/api/cart", json={**GOOD, "qty": 2})
    r = (await client.post("/api/orders/checkout", json=CHECKOUT)).json()
    await client.post(r["confirmation_url"])
    oid = r["order_id"]
    assert (await client.post(f"/api/business/stock/receive/{oid}")).status_code == 409
    await admin.post(f"/api/admin/orders/{oid}/approve")
    for st in ["in_transit", "ready", "completed"]:
        await admin.post(f"/api/admin/orders/{oid}/status", json={"status": st})
    got = (await client.post(f"/api/business/stock/receive/{oid}")).json()
    assert got[0]["code"] == "OC90" and got[0]["qty"] == 2
    assert (await client.post(f"/api/business/stock/receive/{oid}")).status_code == 409
