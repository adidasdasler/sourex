from app.core.db import SessionLocal
from app.recalls.service import check_all
from tests.conftest import login

VIN = "KNADN412BK6123456"  # Kia, 2019


async def test_pre_purchase_check(client):
    await login(client)
    r = await client.post("/api/check", json={"vin": VIN, "model": "Rio", "mileage_km": 87000})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["make"] == "Kia" and c["year"] == 2019 and c["model"] == "Rio"
    assert c["general"] and c["make_tips"]
    assert [x["id"] for x in c["recalls"]] == ["demo-1"] and c["recalls"][0]["demo"]
    titles = [u["title"] for u in c["first_year"]]
    assert len(titles) == len(set(titles)) > 0
    assert c["first_year_total"] == sum(u["cost"] or 0 for u in c["first_year"])
    assert (await client.post("/api/check", json={"vin": "123"})).status_code == 422


async def test_check_needs_login(client):
    assert (await client.post("/api/check", json={"vin": VIN})).status_code == 401


async def test_recall_notify_once(client):
    await login(client)
    car = (
        await client.post("/api/garage", json={"make": "Kia", "model": "Rio", "year": 2018})
    ).json()
    await client.post("/api/garage", json={"make": "Kia", "model": "Rio", "year": 2022})
    recalls = (await client.get(f"/api/garage/{car['id']}/recalls")).json()
    assert [x["id"] for x in recalls] == ["demo-1"]
    async with SessionLocal() as db:
        assert await check_all(db) == 1
    async with SessionLocal() as db:
        assert await check_all(db) == 0
    n = (await client.get("/api/notifications")).json()
    items = n["items"] if isinstance(n, dict) else n
    assert any("отзывная кампания" in x["title"] for x in items)
