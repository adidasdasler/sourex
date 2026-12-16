from datetime import UTC, datetime, timedelta

from tests.conftest import login
from tests.test_orders import admin, as_subscriber, reset_mock  # noqa: F401


async def test_club_posts_and_listing(client):
    await login(client, "kia1@example.ru")
    await client.patch("/api/me", json={"name": "Олег Иванов"})
    assert (
        await client.post("/api/clubs/kia/posts", json={"text": "Привет всем"})
    ).status_code == 403
    await client.post("/api/garage", json={"make": "Kia", "model": "Rio", "year": 2019})
    r = await client.post("/api/clubs/KIA/posts", json={"text": "Какое масло льёте в Rio?"})
    assert r.status_code == 201 and r.json()["author"] == "Олег"
    clubs = (await client.get("/api/clubs")).json()
    assert clubs[0]["make"] == "kia" and clubs[0]["members"] == 1 and clubs[0]["mine"]
    c = (await client.get("/api/clubs/kia")).json()
    assert c["is_member"] and c["members"] == 1 and len(c["posts"]) == 1
    assert c["top_parts"] == []  # мало участников


async def test_group_buy_success(client, admin):  # noqa: F811
    deadline = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    gb = (
        await admin.post(
            "/api/admin/group-buys",
            json={
                "make": "Kia",
                "brand": "knecht",
                "code": "oc90",
                "title": "Масляные фильтры на сезон",
                "note": "Заказываем коробкой",
                "target_qty": 3,
                "deadline": deadline,
            },
        )
    ).json()
    await as_subscriber(client)
    r = await client.post(f"/api/group-buys/{gb['id']}/join", json={"qty": 2})
    assert r.json()["joined_qty"] == 2 and r.json()["my_qty"] == 2
    c = (await client.get("/api/clubs/kia")).json()
    assert c["group_buys"][0]["my_qty"] == 2

    early = (await admin.post(f"/api/admin/group-buys/{gb['id']}/close")).json()
    assert early["status"] == "failed"
    assert (
        await client.post(f"/api/group-buys/{gb['id']}/join", json={"qty": 1})
    ).status_code == 409


async def test_group_buy_done_puts_to_cart(client, admin):  # noqa: F811
    deadline = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    gb = (
        await admin.post(
            "/api/admin/group-buys",
            json={
                "make": "kia",
                "brand": "KNECHT",
                "code": "OC90",
                "title": "Фильтры",
                "target_qty": 2,
                "deadline": deadline,
            },
        )
    ).json()
    await as_subscriber(client)
    await client.post(f"/api/group-buys/{gb['id']}/join", json={"qty": 2})
    done = (await admin.post(f"/api/admin/group-buys/{gb['id']}/close")).json()
    assert done["status"] == "done"
    cart = (await client.get("/api/cart")).json()
    assert cart["items"] and cart["items"][0]["qty"] >= 2
