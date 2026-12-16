from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import CHECKOUT, GOOD, admin, reset_mock  # noqa: F401


async def test_business_requires_business_tariff(client):
    await login(client, "master@example.ru")
    await buy(client, "1m")
    assert (await client.get("/api/business/profile")).json()["active"] is False
    assert (await client.get("/api/business/clients")).status_code == 403


async def test_clients_fleet_and_expenses(client, admin):  # noqa: F811
    await login(client, "park@example.ru")
    await buy(client, "biz1m")
    r = await client.put(
        "/api/business/profile",
        json={"kind": "fleet", "company_name": "Такси Пермь", "markup_percent": 0},
    )
    assert r.json()["active"] is True and r.json()["kind"] == "fleet"
    c = (await client.post("/api/business/clients", json={"name": "Водитель Петров"})).json()
    v = (
        await client.post(
            "/api/garage", json={"title": "Солярис 017", "mileage_km": 120000, "client_id": c["id"]}
        )
    ).json()
    assert v["client_id"] == c["id"]
    # чужой клиент не подходит
    bad = await client.post("/api/garage", json={"title": "x", "client_id": v["id"]})
    assert bad.status_code == 404

    await client.post("/api/cart", json={**GOOD, "qty": 2})
    r = await client.post("/api/orders/checkout", json={**CHECKOUT, "vehicle_id": v["id"]})
    assert r.status_code == 200, r.text
    await client.post(r.json()["confirmation_url"])

    fleet = (await client.get("/api/business/fleet")).json()
    car = fleet["vehicles"][0]
    assert car["label"] == "Солярис 017" and car["client"] == "Водитель Петров"
    assert car["orders"] == 1 and car["spent"] > 0 and fleet["total"] == car["spent"]
    assert car["by_month"][fleet["months"][-1]] == car["spent"]
    clients = (await client.get("/api/business/clients")).json()
    assert clients[0]["vehicles"] == 1


async def test_client_estimate_with_markup(client):
    await login(client, "service@example.ru")
    await buy(client, "biz1m")
    await client.put(
        "/api/business/profile",
        json={"kind": "service", "company_name": "Гараж на Ленина", "markup_percent": 25},
    )
    cl = (await client.post("/api/business/clients", json={"name": "Анна"})).json()
    cart = (await client.post("/api/cart", json=GOOD)).json()
    wholesale = cart["items"][0]["price"]
    est = (
        await client.post(
            "/api/estimates",
            json={"title": "ТО Kia Rio", "for_client": True, "client_id": cl["id"]},
        )
    ).json()
    assert est["business"] and est["is_mine"] and est["client_name"] == "Анна"
    item = est["items"][0]
    assert item["price"] == wholesale and item["client_price"] >= wholesale * 1.25
    assert item["client_price"] % 10 == 0

    await client.post("/api/auth/logout")
    seen = (await client.get(f"/api/estimates/{est['token']}")).json()
    assert seen["author"] == "Гараж на Ленина"
    assert seen["items"][0]["price"] is None and seen["total"] is None
    assert seen["items"][0]["retail_price"] == item["client_price"]
    assert seen["client_name"] is None  # имя клиента видит только сервис


async def test_client_estimate_needs_business(client):
    await login(client, "solo@example.ru")
    await buy(client, "1m")
    await client.post("/api/cart", json=GOOD)
    r = await client.post("/api/estimates", json={"for_client": True})
    assert r.status_code == 403
