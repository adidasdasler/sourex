from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import admin, reset_mock  # noqa: F401


async def test_calculator_public(client):
    r = await client.get(
        "/api/calculator", params={"car_class": "middle", "mileage_per_year": 20000}
    )
    d = r.json()
    assert r.status_code == 200 and d["total"] > 0
    assert d["retail_total"] > d["total"] and d["savings"] == d["retail_total"] - d["total"]
    assert d["net_savings"] == d["savings"] - d["subscription"] and d["subscription"] == 4990
    oil = next(x for x in d["lines"] if x["title"].startswith("Масло"))
    assert oil["per_year"] == 2.0  # 20 000 км / 10 000
    more = (await client.get("/api/calculator", params={"car_class": "premium"})).json()
    assert more["total"] > d["total"] / 2
    bad = await client.get("/api/calculator", params={"car_class": "space"})
    assert bad.status_code == 422


async def test_selection_paid_for_monthly(client, admin):  # noqa: F811
    await login(client, "ask@example.ru")
    await buy(client, "1m")
    assert (await client.get("/api/selection/price")).json() == {"price": 290, "free": False}
    r = await client.post(
        "/api/selection",
        json={
            "vin": "XTA219170K0123456",
            "car": "Гранта",
            "description": "Стучит спереди справа на кочках",
        },
    )
    d = r.json()
    assert r.status_code == 201 and d["status"] == "awaiting_payment" and d["payment_url"]
    assert "VIN XTA219170K0123456" in d["car"]
    assert not (await admin.get("/api/admin/selection")).json()  # не оплачена
    await client.post(d["payment_url"])
    queue = (await admin.get("/api/admin/selection")).json()
    assert [q["status"] for q in queue] == ["new"] and queue[0]["user_email"] == "ask@example.ru"

    await admin.post(f"/api/admin/selection/{d['id']}/take")
    r = await admin.post(
        f"/api/admin/selection/{d['id']}/done",
        json={
            "items": [{"brand": "KNECHT", "code": "OC 90", "qty": 2}],
            "comment": "Берите с возвратом",
        },
    )
    assert r.status_code == 200, r.text
    token = r.json()["estimate_token"]
    mine = (await client.get("/api/selection")).json()[0]
    assert mine["status"] == "done" and mine["estimate_token"] == token
    est = (await client.get(f"/api/estimates/{token}")).json()
    assert est["is_mine"] and est["items"][0]["qty"] == 2 and est["note"] == "Берите с возвратом"
    notes = (await client.get("/api/notifications")).json()
    assert "готов" in str(notes)
    res = (await client.post(f"/api/estimates/{token}/to-cart")).json()
    assert res[0]["ok"]


async def test_selection_free_on_year(client, admin):  # noqa: F811
    await login(client, "year@example.ru")
    await buy(client, "12m")
    car = (await client.post("/api/garage", json={"title": "Октавия", "make": "Skoda"})).json()
    r = await client.post(
        "/api/selection", json={"vehicle_id": car["id"], "description": "Нужно всё на ТО-60"}
    )
    assert r.json()["status"] == "new" and r.json()["price"] == 0
    rid = r.json()["id"]
    bad = await admin.post(
        f"/api/admin/selection/{rid}/done",
        json={"items": [{"brand": "KNECHT", "code": "OC90", "qty": 99}]},
    )
    assert bad.status_code == 409
    r = await admin.post(f"/api/admin/selection/{rid}/cancel", json={"reason": "Нужен VIN"})
    assert r.json()["status"] == "canceled"
