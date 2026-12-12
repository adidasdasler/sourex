from app.garage.vin import manufacturer, model_year
from tests.conftest import login

VIN = "XTA219170K0123456"  # LADA, K -> 2019


def test_vin_basics():
    assert manufacturer(VIN) == "LADA"
    assert model_year(VIN, now_year=2026) == 2019
    assert model_year("WVWZZZ1KZAW000001", now_year=2026) == 2010


async def test_decode_vin(client):
    r = await client.get(f"/api/vin/{VIN.lower()}")
    assert r.status_code == 200
    assert r.json()["manufacturer"] == "LADA"
    assert (await client.get("/api/vin/XTA21917OK0123456")).status_code == 422  # буква O


async def test_garage_crud(client):
    await login(client)
    r = await client.post("/api/garage", json={"vin": VIN, "title": "Гранта"})
    assert r.status_code == 201
    v = r.json()
    assert v["make"] == "LADA" and v["year"] == 2019
    r = await client.patch(f"/api/garage/{v['id']}", json={"model": "Granta"})
    assert r.json()["model"] == "Granta"
    assert len((await client.get("/api/garage")).json()) == 1
    assert (await client.delete(f"/api/garage/{v['id']}")).status_code == 204
    assert (await client.get("/api/garage")).json() == []


async def test_garage_is_private(client):
    await login(client, "a@example.ru")
    vid = (await client.post("/api/garage", json={"title": "Моя"})).json()["id"]
    await client.post("/api/auth/logout")
    await login(client, "b@example.ru")
    assert (await client.get("/api/garage")).json() == []
    assert (await client.delete(f"/api/garage/{vid}")).status_code == 404


async def test_bad_vin_rejected(client):
    await login(client)
    assert (await client.post("/api/garage", json={"vin": "123"})).status_code == 422
