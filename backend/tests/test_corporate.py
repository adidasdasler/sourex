from tests.conftest import login

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


def visible(r) -> bool:
    return any(o.get("price") is not None for o in r.json()["offers"])


async def test_corporate_flow(client):
    q = (await client.get("/api/corporate/quote", params={"seats": 5, "months": 12})).json()
    assert q["amount"] == round(5 * 12 * 390 * 0.8)
    assert (
        await client.get("/api/corporate/quote", params={"seats": 1, "months": 1})
    ).status_code == 422

    await login(client, "boss@firma.ru")
    r = await client.post(
        "/api/corporate", json={"company": "ООО Ромашка", "seats": 2, "months": 1}
    )
    assert r.status_code == 201 and r.json()["amount"] == 780
    await client.post(r.json()["payment_url"])
    me = (await client.get("/api/corporate/me")).json()
    assert me["active"] and me["seats"] == 2

    too_many = ["a@firma.ru", "b@firma.ru", "c@firma.ru"]
    assert (await client.put("/api/corporate/seats", json={"emails": too_many})).status_code == 409
    r = await client.put(
        "/api/corporate/seats", json={"emails": ["Worker@Firma.ru", "worker@firma.ru"]}
    )
    assert r.json()["emails"] == ["worker@firma.ru"]

    await client.post("/api/auth/logout")
    await login(client, "worker@firma.ru")
    assert (await client.get("/api/subscriptions/me")).json()["active"]
    assert visible(await client.get(OFFERS[0], params=OFFERS[1]))

    await client.post("/api/auth/logout")
    await login(client, "stranger@firma.ru")
    assert not (await client.get("/api/subscriptions/me")).json()["active"]
    assert (await client.get("/api/corporate/me")).status_code == 404
