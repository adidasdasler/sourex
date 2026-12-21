import io
from datetime import date

from openpyxl import load_workbook

from app.accounting import service
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.redis import redis_client
from tests.test_orders import admin, as_subscriber, order_and_pay, reset_mock  # noqa: F401


async def test_income_is_subscriptions_and_fee_not_parts(client, admin, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "agent_fee_percent", 2.5)
    before = (await admin.get("/api/admin/accounting")).json()["income"]
    await as_subscriber(client, "acc1@example.ru")  # подписка на месяц, 490 ₽
    order = await order_and_pay(client)
    sm = (await admin.get("/api/admin/accounting")).json()
    assert sm["income"] - before == 490 + order["service_fee"]  # детали не доход
    assert order["service_fee"] > 0
    q1 = sm["periods"][-1]
    assert q1["tax"] == round(sm["income"] * 0.06)
    kinds = {d["code"] for d in sm["deadlines"]}
    assert {"notice:q1", "pay:y", "declaration", "contrib_fixed", "contrib_1pct"} <= kinds

    r = await admin.get("/api/admin/accounting/kudir.xlsx")
    ws = load_workbook(io.BytesIO(r.content)).active
    texts = [str(c.value) for row in ws.iter_rows() for c in row if c.value]
    assert any("Агентское вознаграждение, заказ" in t for t in texts)
    assert any("Подписка" in t for t in texts)
    d = await admin.get("/api/admin/accounting/declaration.xlsx")
    assert d.status_code == 200


async def test_quarters_and_contributions(monkeypatch):
    year = 2027
    es = [
        service.Entry(date(year, 2, 1), "д", "подписки", 800_000),
        service.Entry(date(year, 5, 1), "д", "подписки", 700_000),
        service.Entry(date(year, 11, 1), "д", "подписки", 500_000),
    ]

    async def fake(db, y):
        return es

    monkeypatch.setattr(service, "entries", fake)
    async with SessionLocal() as db:
        sm = await service.summary(db, year)
    p = {x.code: x for x in sm["periods"]}
    assert p["q1"].tax == 48_000
    # I квартал: 48 000 − (61 154 + 1% от 500 000 = 5 000) → 0
    assert p["q1"].due == 0
    # полугодие: 90 000 − (61 154 + 12 000) = 16 846
    assert p["h1"].due == 16_846
    assert p["9m"].due == 0
    # год: 120 000 − (61 154 + 17 000) = 41 846, доплата 41 846 − 16 846
    assert p["y"].payable_total == 41_846 and p["y"].due == 25_000
    assert sm["contribs"][1]["amount"] == 17_000
    assert service.contrib_1pct(2027, 50_000_000) == 342_923  # потолок
    assert service.shift(date(2027, 4, 25)) == date(2027, 4, 26)  # воскресенье → понедельник


async def test_payments_and_reminders(admin):  # noqa: F811
    r = await admin.post(
        "/api/admin/accounting/payments",
        json={"year": 2027, "kind": "contrib_fixed", "amount": 61154, "paid_on": "2027-03-01"},
    )
    assert r.status_code == 200
    bad = await admin.post(
        "/api/admin/accounting/payments",
        json={"year": 2027, "kind": "usn", "amount": 1, "paid_on": "2027-03-01"},
    )
    assert bad.status_code == 422
    sm = (await admin.get("/api/admin/accounting?year=2027")).json()
    fixed = next(d for d in sm["deadlines"] if d["code"] == "contrib_fixed")
    assert fixed["done"]
    await redis_client.flushall()
    async with SessionLocal() as db:
        # 18.04.2027: через 7 дней срок уведомления за I квартал? Сумма 0 — напоминать не о чем
        n = await service.send_reminders(db, redis_client, today=date(2027, 12, 21))
    assert n == 0  # фиксированные взносы уже заплачены
    async with SessionLocal() as db:
        n1 = await service.send_reminders(db, redis_client, today=date(2027, 4, 19))
        n2 = await service.send_reminders(db, redis_client, today=date(2027, 4, 19))
    assert n1 >= 1 and n2 == 0  # декларация за 2026 до 26.04.2027, напомнили один раз
