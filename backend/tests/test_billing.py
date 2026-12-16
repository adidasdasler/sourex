from datetime import UTC, datetime, timedelta

from tests.conftest import login

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


async def buy(client, tariff: str) -> None:
    r = await client.post("/api/subscriptions/checkout", json={"tariff": tariff})
    assert r.status_code == 200, r.text
    url = r.json()["confirmation_url"]
    assert (await client.post(url)).status_code == 204


async def active_until(client) -> datetime:
    me = (await client.get("/api/subscriptions/me")).json()
    return datetime.fromisoformat(me["active_until"])


async def test_tariffs_list(client):
    r = await client.get("/api/tariffs")
    assert [(t["code"], t["price"]) for t in r.json()] == [
        ("1d", 299),
        ("1m", 490),
        ("3m", 1390),
        ("6m", 2690),
        ("12m", 4990),
        ("biz1m", 1490),
        ("biz12m", 14900),
    ]


async def test_checkout_requires_login(client):
    assert (
        await client.post("/api/subscriptions/checkout", json={"tariff": "1m"})
    ).status_code == 401


async def test_unknown_tariff(client):
    await login(client)
    r = await client.post("/api/subscriptions/checkout", json={"tariff": "nope"})
    assert r.status_code == 404


async def test_pending_payment_gives_no_access(client):
    await login(client)
    await client.post("/api/subscriptions/checkout", json={"tariff": "1m"})
    assert (await client.get("/api/subscriptions/me")).json()["active"] is False
    assert (await client.get(OFFERS[0], params=OFFERS[1])).json()["prices_visible"] is False


async def test_paid_subscription_opens_prices(client):
    await login(client)
    await buy(client, "1m")
    me = (await client.get("/api/subscriptions/me")).json()
    assert me["active"] is True
    until = datetime.fromisoformat(me["active_until"])
    assert abs(until - (datetime.now(UTC) + timedelta(days=30))) < timedelta(minutes=1)
    body = (await client.get(OFFERS[0], params=OFFERS[1])).json()
    assert body["prices_visible"] is True
    assert all(o["price"] is not None for o in body["offers"])


async def test_renewal_extends_from_current_end(client):
    await login(client)
    await buy(client, "1d")
    await buy(client, "1m")
    until = datetime.fromisoformat(
        (await client.get("/api/subscriptions/me")).json()["active_until"]
    )
    assert abs(until - (datetime.now(UTC) + timedelta(days=31))) < timedelta(minutes=1)


async def test_payment_confirmation_is_idempotent(client):
    await login(client)
    r = await client.post("/api/subscriptions/checkout", json={"tariff": "1d"})
    url = r.json()["confirmation_url"]
    await client.post(url)
    await client.post(url)
    until = datetime.fromisoformat(
        (await client.get("/api/subscriptions/me")).json()["active_until"]
    )
    assert until - datetime.now(UTC) < timedelta(days=1, minutes=1)


async def test_cannot_confirm_someone_elses_payment(client):
    await login(client, "a@example.ru")
    url = (await client.post("/api/subscriptions/checkout", json={"tariff": "1d"})).json()[
        "confirmation_url"
    ]
    await client.post("/api/auth/logout")
    await login(client, "b@example.ru")
    assert (await client.post(url)).status_code == 404
