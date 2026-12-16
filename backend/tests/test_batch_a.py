from datetime import UTC, date, datetime, timedelta

from sqlalchemy import update

from app.billing.models import SubscriptionFreeze
from app.core.db import SessionLocal
from app.tips.service import send_tips, tips_for
from tests.conftest import login
from tests.test_orders import ADMIN, GOOD, admin, as_subscriber, order_and_pay  # noqa: F401
from tests.test_retention import reset_mock  # noqa: F401

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


async def status(client):
    return (await client.get("/api/subscriptions/me")).json()


# ---------- заморозка ----------


async def test_freeze_hides_prices_and_keeps_days(client):
    await as_subscriber(client)
    before = datetime.fromisoformat((await status(client))["paid_until"])
    r = await client.post("/api/subscriptions/freeze", json={"days": 10})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["active"] is False and st["frozen_until"]
    assert (await client.get(OFFERS[0], params=OFFERS[1])).json()["prices_visible"] is False

    # заморозка «прошла»: сдвигаем её в прошлое, как будто прошло 10 дней
    async with SessionLocal() as db:
        await db.execute(
            update(SubscriptionFreeze).values(
                starts_at=SubscriptionFreeze.starts_at - timedelta(days=10),
                planned_end=SubscriptionFreeze.planned_end - timedelta(days=10),
            )
        )
        await db.commit()
    st = await status(client)
    assert st["active"] is True and st["frozen_until"] is None
    after = datetime.fromisoformat(st["paid_until"])
    assert abs(after - before - timedelta(days=10)) < timedelta(minutes=1)


async def test_unfreeze_early_shifts_by_actual_time(client):
    await as_subscriber(client)
    before = datetime.fromisoformat((await status(client))["paid_until"])
    await client.post("/api/subscriptions/freeze", json={"days": 20})
    async with SessionLocal() as db:  # прошло 3 дня
        await db.execute(
            update(SubscriptionFreeze).values(
                starts_at=SubscriptionFreeze.starts_at - timedelta(days=3)
            )
        )
        await db.commit()
    st = (await client.post("/api/subscriptions/unfreeze")).json()
    assert st["active"] is True
    shift = datetime.fromisoformat(st["paid_until"]) - before
    assert abs(shift - timedelta(days=3)) < timedelta(minutes=1)


async def test_freeze_rules(client):
    await login(client)
    assert (await client.post("/api/subscriptions/freeze", json={"days": 10})).status_code == 400
    r = await client.post("/api/subscriptions/checkout", json={"tariff": "1d"})
    await client.post(r.json()["confirmation_url"])
    r = await client.post("/api/subscriptions/freeze", json={"days": 10})
    assert r.status_code == 400 and "от месяца" in r.json()["detail"]


async def test_freeze_limits(client):
    await as_subscriber(client)
    assert (await client.post("/api/subscriptions/freeze", json={"days": 3})).status_code == 400
    assert (await client.post("/api/subscriptions/freeze", json={"days": 31})).status_code == 400
    await client.post("/api/subscriptions/freeze", json={"days": 30})
    assert (await client.post("/api/subscriptions/freeze", json={"days": 7})).status_code == 400
    await client.post("/api/subscriptions/unfreeze")
    # 30 дней заморозки уже засчитаны в годовой лимит? нет: разморозили сразу, засчитано ~0
    r = await client.post("/api/subscriptions/freeze", json={"days": 30})
    assert r.status_code == 200


async def test_renewal_during_freeze_extends_paid_time(client):
    await as_subscriber(client)
    before = datetime.fromisoformat((await status(client))["paid_until"])
    await client.post("/api/subscriptions/freeze", json={"days": 10})
    r = await client.post("/api/subscriptions/checkout", json={"tariff": "1m"})
    await client.post(r.json()["confirmation_url"])
    after = datetime.fromisoformat((await status(client))["paid_until"])
    assert abs(after - before - timedelta(days=30)) < timedelta(minutes=1)


# ---------- повтор заказа ----------


async def test_reorder(client):
    await as_subscriber(client)
    order = await order_and_pay(client, GOOD, qty=2)
    r = await client.post(f"/api/orders/{order['id']}/reorder")
    assert r.status_code == 200 and r.json()[0]["ok"] is True
    cart = (await client.get("/api/cart")).json()
    assert cart["items"][0]["code"] == "OC90" and cart["items"][0]["qty"] == 2


async def test_reorder_foreign_order(client):
    await as_subscriber(client)
    order = await order_and_pay(client)
    await client.post("/api/auth/logout")
    await as_subscriber(client, "other@example.ru")
    assert (await client.post(f"/api/orders/{order['id']}/reorder")).status_code == 404


# ---------- сезонные подсказки ----------


async def test_tips_by_season_and_car(client):
    user = await login(client)
    await client.post("/api/garage", json={"title": "Старушка", "year": 2015})
    async with SessionLocal() as db:
        from app.auth.models import User

        u = await db.get(User, __import__("uuid").UUID(user["id"]))
        autumn = [t.id for t, _ in await tips_for(db, u, date(2026, 10, 20))]
        spring = [t.id for t, _ in await tips_for(db, u, date(2026, 4, 20))]
        summer = await tips_for(db, u, date(2026, 7, 20))
    assert {"winter_tires", "winter_washer", "battery_cold"} <= set(autumn)
    assert {"summer_tires", "summer_ac"} == set(spring)
    assert summer == []


async def test_tips_sent_once_per_season(client):
    await login(client)
    await client.post("/api/garage", json={"title": "Машина", "year": 2024})
    async with SessionLocal() as db:
        assert await send_tips(db, date(2026, 10, 20)) == 1
    async with SessionLocal() as db:
        assert await send_tips(db, date(2026, 10, 25)) == 0
    n = (await client.get("/api/notifications")).json()["items"][0]
    assert n["kind"] == "season_tip" and "зимнюю резину" in n["body"]
    assert "аккумулятор" not in n["body"].lower()  # машина новая


# ---------- аналитика ----------


async def test_analytics(client, admin):  # noqa: F811
    await as_subscriber(client)
    order = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    r = await admin.get("/api/admin/analytics", params={"months": 3})
    a = r.json()
    cur = a["months"][-1]
    assert len(a["months"]) == 3
    assert cur["subscription_revenue"] == 490 and cur["new_subscribers"] == 1
    assert cur["orders"] == 1 and cur["orders_turnover"] == order["total"]
    assert a["active_subscribers"] == 1 and a["mrr"] == 490
    assert a["top_parts"][0]["code"] == "OC90"
    assert a["customer_savings_total"] == order["savings"] > 0
    assert a["tariff_mix"][0]["tariff"] == "1m"


async def test_analytics_admin_only(client):
    await login(client)
    assert (await client.get("/api/admin/analytics")).status_code == 403


def test_churn_periods():
    from app.admin.analytics import _periods
    from app.billing.models import Subscription

    t = datetime(2026, 1, 1, tzinfo=UTC)
    subs = [
        Subscription(user_id=1, starts_at=t, ends_at=t + timedelta(days=30)),
        Subscription(user_id=1, starts_at=t + timedelta(days=33), ends_at=t + timedelta(days=63)),
        Subscription(user_id=1, starts_at=t + timedelta(days=90), ends_at=t + timedelta(days=120)),
    ]
    p = _periods(subs)[1]
    assert len(p) == 2 and p[0][1] == t + timedelta(days=63)
