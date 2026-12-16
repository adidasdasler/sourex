from tests.conftest import last_code, login


async def test_login_flow_creates_user_and_session(client):
    user = await login(client, "Ivan@Example.ru")
    assert user["email"] == "ivan@example.ru"
    assert user["is_admin"] is False
    r = await client.get("/api/me")
    assert r.status_code == 200
    assert r.json()["email"] == "ivan@example.ru"


async def test_me_requires_login(client):
    assert (await client.get("/api/me")).status_code == 401


async def test_wrong_code_and_attempt_limit(client):
    await client.post("/api/auth/request-code", json={"email": "a@b.ru"})
    real = last_code("a@b.ru")
    wrong = "000000" if real != "000000" else "111111"
    for _ in range(5):
        r = await client.post("/api/auth/verify-code", json={"email": "a@b.ru", "code": wrong})
        assert r.status_code == 400
    r = await client.post("/api/auth/verify-code", json={"email": "a@b.ru", "code": real})
    assert r.status_code == 429


async def test_resend_is_rate_limited(client):
    assert (
        await client.post("/api/auth/request-code", json={"email": "a@b.ru"})
    ).status_code == 204
    r = await client.post("/api/auth/request-code", json={"email": "a@b.ru"})
    assert r.status_code == 429


async def test_code_is_single_use(client):
    await client.post("/api/auth/request-code", json={"email": "a@b.ru"})
    code = last_code("a@b.ru")
    assert (
        await client.post("/api/auth/verify-code", json={"email": "a@b.ru", "code": code})
    ).status_code == 200
    r = await client.post("/api/auth/verify-code", json={"email": "a@b.ru", "code": code})
    assert r.status_code == 400


async def test_logout(client):
    await login(client)
    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get("/api/me")).status_code == 401


async def test_update_profile(client):
    await login(client)
    r = await client.patch("/api/me", json={"name": "Денис", "phone": "+79991234567"})
    assert r.status_code == 200
    assert r.json()["name"] == "Денис"
    assert (await client.patch("/api/me", json={"phone": "123"})).status_code == 422


async def test_admin_by_email(client):
    user = await login(client, "admin@sourex.ru")
    assert user["is_admin"] is True
