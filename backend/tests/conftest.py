import os

os.environ.setdefault("SOUREX_ENV", "test")
os.environ.setdefault("SOUREX_REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("SOUREX_ADMIN_EMAILS", '["admin@sourex.ru"]')

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import Base, engine  # noqa: E402
from app.core.redis import redis_client  # noqa: E402
from app.main import app  # noqa: E402
from app.notifications.mailer import get_mailer  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_state():
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "tariffs")
    if tables:
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    await redis_client.flushdb()
    get_mailer().sent.clear()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def last_code(email: str) -> str:
    for to, subject, _ in reversed(get_mailer().sent):
        if to == email:
            return subject.rsplit(" ", 1)[-1]
    raise AssertionError(f"no mail to {email}")


async def login(client: AsyncClient, email: str = "user@sourex.ru") -> dict:
    r = await client.post("/api/auth/request-code", json={"email": email})
    assert r.status_code == 204, r.text
    code = last_code(email.lower())
    r = await client.post("/api/auth/verify-code", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return r.json()
