import io

from app.budget.service import send_alerts
from app.core.db import SessionLocal
from app.core.redis import get_redis
from tests.test_batch_c import received_order
from tests.test_orders import admin, as_subscriber  # noqa: F401
from tests.test_retention import reset_mock  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


async def test_forecast_and_budget(client):
    await as_subscriber(client)
    car = (
        await client.post(
            "/api/garage",
            json={"make": "BMW", "model": "X5", "year": 2015, "mileage_km": 118000},
        )
    ).json()
    r = await client.put(f"/api/garage/{car['id']}/budget", json={"monthly_budget": 3000})
    assert r.json() == {"monthly_budget": 3000}
    f = (await client.get(f"/api/garage/{car['id']}/forecast")).json()
    assert f["monthly_budget"] == 3000 and f["spent_this_month"] == 0
    assert f["items"] and f["total"] == sum(f["by_month"].values()) > 0
    assert all(m in f["by_month"] for m in f["over_budget"])
    # премиум дороже бюджетной машины
    kia = (await client.post("/api/garage", json={"make": "Lada", "year": 2015})).json()
    fk = (await client.get(f"/api/garage/{kia['id']}/forecast")).json()
    assert fk["total"] < f["total"]

    await client.post("/api/auth/logout")
    await as_subscriber(client, "stranger@example.ru")
    assert (await client.get(f"/api/garage/{car['id']}/forecast")).status_code == 404


async def test_budget_alerts_once(client):
    await as_subscriber(client)
    await client.post("/api/garage", json={"make": "Audi", "year": 2012, "mileage_km": 50000})
    async with SessionLocal() as db:
        first = await send_alerts(db, get_redis())
    async with SessionLocal() as db:
        again = await send_alerts(db, get_redis())
    assert again == 0 and first >= 0


async def test_points_for_review_photo_and_redeem(client, admin):  # noqa: F811
    await as_subscriber(client)
    order = await received_order(client, admin)
    body = {
        "order_item_id": order["items"][0]["id"],
        "rating": 4,
        "text": "Нормальная деталь, встала",
    }
    rv = (await client.post("/api/reviews", json=body)).json()
    p = (await client.get("/api/points")).json()
    assert p["balance"] == 50 and p["history"][0]["delta"] == 50

    bad = await client.post(
        f"/api/reviews/{rv['id']}/photo", files={"file": ("a.txt", b"hi", "text/plain")}
    )
    assert bad.status_code == 415
    r = await client.post(
        f"/api/reviews/{rv['id']}/photo", files={"file": ("a.png", io.BytesIO(PNG), "image/png")}
    )
    assert r.status_code == 200 and r.json()["photo_url"].startswith("/api/media/")
    assert (await client.get(r.json()["photo_url"])).content == PNG
    # повторное фото баллы не удваивает
    await client.post(
        f"/api/reviews/{rv['id']}/photo", files={"file": ("a.png", io.BytesIO(PNG), "image/png")}
    )
    assert (await client.get("/api/points")).json()["balance"] == 150

    assert (await client.post("/api/points/redeem", json={"tariff": "1m"})).status_code == 409
    assert (await client.post("/api/points/redeem", json={"tariff": "1d"})).status_code == 422

    await admin.post(f"/api/admin/reviews/{rv['id']}/hide")
    assert (await client.get("/api/points")).json()["balance"] == 0
