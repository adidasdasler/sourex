from app.notifications.mailer import get_mailer
from tests.conftest import login
from tests.test_billing import active_until, buy
from tests.test_orders import admin, reset_mock  # noqa: F401


async def test_gift_buy_and_redeem(client):
    await login(client, "giver@example.ru")
    r = await client.post(
        "/api/gifts",
        json={
            "tariff": "3m",
            "recipient_name": "Папа",
            "recipient_email": "papa@example.ru",
            "message": "С Новым годом!",
        },
    )
    g = r.json()
    assert r.status_code == 201 and g["code"] is None and g["price"] == 1390
    assert (await client.get("/api/gifts/mine")).json() == []  # не оплачен
    await client.post(g["payment_url"])
    mine = (await client.get("/api/gifts/mine")).json()
    code = mine[0]["code"]
    assert mine[0]["status"] == "paid" and len(code) == 14
    sent = [m for m in get_mailer().sent if m[0] == "papa@example.ru"]
    assert code in sent[-1][2] and "С Новым годом!" in sent[-1][2]

    await client.post("/api/auth/logout")
    await login(client, "papa@example.ru")
    r = await client.post("/api/gifts/redeem", json={"code": code.replace("-", "").lower()})
    assert r.status_code == 200 and r.json()["tariff"] == "3 месяца"
    assert (await client.get("/api/subscriptions/me")).json()["active"]
    again = await client.post("/api/gifts/redeem", json={"code": code})
    assert again.status_code == 409
    bad = await client.post("/api/gifts/redeem", json={"code": "AAAA-BBBB-CCCC"})
    assert bad.status_code == 404


async def test_gift_only_for_listed_tariffs(client):
    await login(client)
    assert (await client.post("/api/gifts", json={"tariff": "1d"})).status_code == 422
    codes = [t["code"] for t in (await client.get("/api/gifts/tariffs")).json()]
    assert codes == ["1m", "3m", "6m", "12m"]


async def test_affiliate_promo_discount_and_commission(client, admin):  # noqa: F811
    r = await admin.post(
        "/api/admin/affiliates",
        json={"email": "blogger@example.ru", "name": "Автоблог Пермь", "code": "avtoperm"},
    )
    assert r.status_code == 201 and r.json()["code"] == "AVTOPERM"
    assert (await client.get("/api/promo/avtoperm")).json()["discount_percent"] == 10

    await login(client, "fan@example.ru")
    r = await client.post(
        "/api/subscriptions/checkout", json={"tariff": "12m", "promo_code": "AVTOPERM"}
    )
    assert r.json()["amount"] == 4491  # 4990 − 10%
    await client.post(r.json()["confirmation_url"])
    # вторая оплата без скидки, но с процентом партнёру
    r = await client.post(
        "/api/subscriptions/checkout", json={"tariff": "1m", "promo_code": "AVTOPERM"}
    )
    assert r.json()["amount"] == 490
    await client.post(r.json()["confirmation_url"])
    assert await active_until(client)

    stats = (await admin.get("/api/admin/affiliates")).json()[0]
    assert stats["referrals"] == 1 and stats["paying"] == 1
    assert stats["earned"] == round(4491 * 0.2) + round(490 * 0.2) == stats["unpaid"]
    stats = (await admin.post(f"/api/admin/affiliates/{stats['id']}/payout")).json()
    assert stats["unpaid"] == 0

    await client.post("/api/auth/logout")
    await login(client, "blogger@example.ru")
    me = (await client.get("/api/affiliate/me")).json()
    assert me["link"].endswith("?ref=AVTOPERM") and me["earned"] > 0


async def test_promo_not_for_returning_customer(client, admin):  # noqa: F811
    await admin.post(
        "/api/admin/affiliates", json={"email": "club@example.ru", "name": "Клуб", "code": "CLUB"}
    )
    await login(client, "old@example.ru")
    await buy(client, "1m")
    r = await client.post(
        "/api/subscriptions/checkout", json={"tariff": "1m", "promo_code": "CLUB"}
    )
    assert r.json()["amount"] == 490
