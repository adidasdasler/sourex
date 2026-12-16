from tests.conftest import login

ADMIN = "admin@sourex.ru"


async def test_admin_only(client):
    assert (await client.get("/api/admin/stats")).status_code == 401
    await login(client)
    assert (await client.get("/api/admin/stats")).status_code == 403


async def test_grant_block_and_stats(client):
    user = await login(client, "client@example.ru")
    await client.post("/api/auth/logout")
    await login(client, ADMIN)

    found = (await client.get("/api/admin/users", params={"q": "client"})).json()
    assert [u["email"] for u in found] == ["client@example.ru"]

    r = await client.post(f"/api/admin/users/{user['id']}/grant", json={"tariff": "1m"})
    assert r.json()["active_until"] is not None

    stats = (await client.get("/api/admin/stats")).json()
    assert stats["users"] == 2 and stats["active_subscribers"] == 1

    r = await client.patch(f"/api/admin/users/{user['id']}", json={"is_blocked": True})
    assert r.json()["is_blocked"] is True


async def test_blocked_user_is_logged_out(client):
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        user = await login(other, "client@example.ru")
        await login(client, ADMIN)
        await client.patch(f"/api/admin/users/{user['id']}", json={"is_blocked": True})
        assert (await other.get("/api/me")).status_code == 401


async def test_cannot_block_self(client):
    me = await login(client, ADMIN)
    r = await client.patch(f"/api/admin/users/{me['id']}", json={"is_blocked": True})
    assert r.status_code == 400


async def test_edit_tariff(client):
    await login(client, ADMIN)
    r = await client.patch("/api/admin/tariffs/1d", json={"price": 349})
    assert r.json()["price"] == 349
    await client.patch("/api/admin/tariffs/1d", json={"price": 299})
