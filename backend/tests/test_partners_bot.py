from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.push import sender as push_sender
from app.telegram import bot as tg_bot
from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import admin, reset_mock  # noqa: F401

PARTNER = {
    "name": "Шиномонтаж на Ленина",
    "kind": "tires",
    "city": "Пермь",
    "address": "ул. Ленина, 10",
    "phone": "+73420000000",
    "commission_percent": 15,
}


async def test_partners_and_booking(client, admin):  # noqa: F811
    p = (await admin.post("/api/admin/partners", json=PARTNER)).json()
    await admin.post("/api/admin/partners", json={**PARTNER, "name": "Закрыт", "is_active": False})
    lst = (await client.get("/api/partners", params={"kind": "tires"})).json()
    assert [x["name"] for x in lst["partners"]] == ["Шиномонтаж на Ленина"]
    assert "commission_percent" not in lst["partners"][0]

    await login(client, "tires@example.ru")
    day = (datetime.now(UTC) + timedelta(days=3)).date().isoformat()
    bad = await client.post(
        "/api/bookings",
        json={
            "partner_id": p["id"],
            "kind": "install",
            "desired_date": day,
            "phone": "+79990001122",
        },
    )
    assert bad.status_code == 422  # шиномонтаж не ставит детали
    r = await client.post(
        "/api/bookings",
        json={
            "partner_id": p["id"],
            "kind": "tire_storage",
            "desired_date": day,
            "phone": "+79990001122",
        },
    )
    assert r.status_code == 201 and r.json()["status"] == "new"
    bid = r.json()["id"]
    queue = (await admin.get("/api/admin/bookings")).json()
    assert queue[0]["user_email"] == "tires@example.ru"
    r = await admin.post(
        f"/api/admin/bookings/{bid}/status", json={"status": "confirmed", "note": "Ждём в 10:00"}
    )
    assert r.json()["status"] == "confirmed"
    mine = (await client.get("/api/bookings")).json()[0]
    assert mine["partner_note"] == "Ждём в 10:00" and mine["status_title"] == "Подтверждена"
    r = await admin.post(
        f"/api/admin/bookings/{bid}/status", json={"status": "done", "job_price": 4000}
    )
    assert r.json()["commission"] == 600


async def test_public_stats_hidden_until_enough(client):
    d = (await client.get("/api/public/stats")).json()
    assert d["ready"] is False and d["clients_year"] == 0


@pytest.fixture
def bot(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "T")
    monkeypatch.setattr(s, "telegram_bot_username", "sourex_bot")
    monkeypatch.setattr(s, "telegram_webhook_secret", "hook")
    fake = tg_bot.DisabledMessenger()
    monkeypatch.setattr(tg_bot, "_messenger", fake)
    return fake


def upd(chat, text):
    return {"message": {"chat": {"id": chat}, "text": text}}


async def test_telegram_link_and_notifications(client, bot):
    await login(client, "tg@example.ru")
    await buy(client, "1m")
    link = (await client.get("/api/telegram/link")).json()
    assert link["enabled"] and link["url"].startswith("https://t.me/sourex_bot?start=")
    token = link["url"].split("start=")[1]
    assert (
        await client.post("/api/telegram/webhook/wrong", json=upd(5, "/start x"))
    ).status_code == 404
    await client.post("/api/telegram/webhook/hook", json=upd(555, f"/start {token}"))
    assert bot.sent[-1][0] == "555" and "привязан" in bot.sent[-1][1]
    assert (await client.get("/api/telegram/link")).json()["linked"] is True

    await client.post("/api/telegram/webhook/hook", json=upd(555, "OC90"))
    assert " ₽ · " in bot.sent[-1][1]  # подписчик видит цены
    await client.post("/api/telegram/webhook/hook", json=upd(777, "OC90"))
    assert "с подпиской" in bot.sent[-1][1]  # незнакомый чат — без цен

    # уведомления дублируются в Telegram
    car = (await client.post("/api/garage", json={"title": "Тест", "year": 2015})).json()
    assert car
    from sqlalchemy import select

    from app.auth.models import User
    from app.core.db import SessionLocal
    from app.notifications.service import notify

    async with SessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "tg@example.ru"))
        await notify(db, u, "test", "Проверка", "Текст", "/cabinet", email=False)
        await db.commit()
    assert bot.sent[-1] == ("555", "Проверка\nТекст\nhttps://sourex.ru/cabinet")


async def test_push_subscribe(client, monkeypatch):
    fake = push_sender.DisabledPush()
    monkeypatch.setattr(push_sender, "_sender", fake)
    assert (await client.get("/api/push/key")).json() == {"enabled": False, "public_key": None}
    await login(client, "push@example.ru")
    sub = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k", "auth": "a"}}
    assert (await client.post("/api/push/subscribe", json=sub)).status_code == 204
    await client.post("/api/push/subscribe", json=sub)  # повторно — без дубля
    assert (await client.get("/api/push/status")).json() == {"devices": 1}
    from sqlalchemy import select

    from app.auth.models import User
    from app.core.db import SessionLocal
    from app.notifications.service import notify

    async with SessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "push@example.ru"))
        await notify(db, u, "test", "Пора на ТО", "Масло", "/garage", email=False)
        await db.commit()
    assert fake.sent == [
        ("https://push.example/abc", {"title": "Пора на ТО", "body": "Масло", "url": "/garage"})
    ]
    await client.post("/api/push/unsubscribe", json={"endpoint": sub["endpoint"]})
    assert (await client.get("/api/push/status")).json() == {"devices": 0}
