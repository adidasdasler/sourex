import json

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.recognition import ocr as ocr_mod
from app.recognition.articles import extract_articles
from tests.conftest import login
from tests.test_orders import GOOD, admin, as_subscriber, order_and_pay  # noqa: F401
from tests.test_retention import reset_mock  # noqa: F401

OFFERS = ("/api/catalog/offers", {"brand": "KNECHT", "code": "OC90"})


# ---------- отзывы ----------


async def received_order(client, admin):  # noqa: F811
    order = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    return order


async def test_review_flow(client, admin):  # noqa: F811
    await as_subscriber(client)
    await client.patch("/api/me", json={"name": "Иван Петров"})
    car = (
        await client.post("/api/garage", json={"make": "Kia", "model": "Rio", "year": 2019})
    ).json()
    order = await order_and_pay(client)
    item_id = order["items"][0]["id"]
    body = {
        "order_item_id": item_id,
        "rating": 5,
        "text": "Встал идеально, не течёт",
        "vehicle_id": car["id"],
    }
    assert (await client.post("/api/reviews", json=body)).status_code == 400  # ещё не получен

    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    todo = (await client.get("/api/reviews/mine/reviewable")).json()
    assert [t["order_item_id"] for t in todo] == [item_id]

    r = await client.post("/api/reviews", json=body)
    assert r.status_code == 201, r.text
    rv = r.json()
    assert rv["vehicle_label"] == "Kia Rio 2019" and rv["author_name"] == "Иван"
    assert (await client.post("/api/reviews", json=body)).status_code == 409
    assert (await client.get("/api/reviews/mine/reviewable")).json() == []

    s = (await client.get("/api/reviews/summary", params={"brands": "KNECHT,BOSCH"})).json()
    assert s == {"KNECHT": {"avg": 5.0, "count": 1}}
    br = (await client.get("/api/reviews/brand/knecht")).json()
    assert br["count"] == 1 and br["items"][0]["text"].startswith("Встал")

    await admin.post(f"/api/admin/reviews/{rv['id']}/hide")
    assert (await client.get("/api/reviews/brand/KNECHT")).json()["count"] == 0


async def test_cannot_review_foreign_item(client, admin):  # noqa: F811
    await as_subscriber(client)
    order = await received_order(client, admin)
    await client.post("/api/auth/logout")
    await login(client, "other@example.ru")
    body = {"order_item_id": order["items"][0]["id"], "rating": 1, "text": "Плохая деталь вообще"}
    assert (await client.post("/api/reviews", json=body)).status_code == 404


# ---------- семейная подписка ----------


async def buy(client, tariff):
    r = await client.post("/api/subscriptions/checkout", json={"tariff": tariff})
    await client.post(r.json()["confirmation_url"])


async def test_family_subscription(client):
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    await login(client, "papa@example.ru")
    await buy(client, "1m")
    r = await client.post("/api/family/members", json={"email": "son@example.ru"})
    assert r.status_code == 403  # обычный тариф

    await buy(client, "f12m")
    fam = (await client.get("/api/family")).json()
    assert fam["slots"] == 2
    assert (
        await client.post("/api/family/members", json={"email": "Son@example.ru"})
    ).status_code == 201
    await client.post("/api/family/members", json={"email": "mama@example.ru"})
    r = await client.post("/api/family/members", json={"email": "aunt@example.ru"})
    assert r.status_code == 409
    from app.notifications.mailer import get_mailer

    assert any(to == "son@example.ru" for to, _, _ in get_mailer().sent)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as son:
        await login(son, "son@example.ru")
        assert (await son.get(OFFERS[0], params=OFFERS[1])).json()["prices_visible"] is True
        assert (await son.get("/api/family")).json()["owner"] == "papa@example.ru"

        member_id = next(
            m["id"]
            for m in fam["members"] or (await client.get("/api/family")).json()["members"]
            if m["email"] == "son@example.ru"
        )
        await client.delete(f"/api/family/members/{member_id}")
        assert (await son.get(OFFERS[0], params=OFFERS[1])).json()["prices_visible"] is False


async def test_family_tariffs_listed(client):
    t = {x["code"]: x for x in (await client.get("/api/tariffs")).json()}
    assert t["f12m"]["family_slots"] == 2 and t["1m"]["family_slots"] == 0


# ---------- фото и голос ----------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("KNECHT\nOC 90\nMade in Germany", "OC90"),
        ("Фильтр масляный ОС90 оригинал", "OC90"),  # кириллица на шильдике
        ("BOSCH 0 986 452 041", "0986452041"),
        ("артикул GDB3332 колодки", "GDB3332"),
        ("о эс девять ноль", None),
    ],
)
def test_extract_articles(text, expected):
    got = extract_articles(text)
    if expected is None:
        assert "OC90" not in got
    else:
        assert expected in got


async def test_text_endpoint(client):
    r = await client.post("/api/recognize/text", json={"text": "нужен фильтр OC 90"})
    assert "OC90" in r.json()["candidates"]


async def test_photo_disabled_by_default(client):
    await login(client)
    files = {"file": ("p.jpg", b"\xff\xd8\xff fake", "image/jpeg")}
    r = await client.post("/api/recognize/photo", files=files)
    assert r.status_code == 503 and "не подключён" in r.json()["detail"]
    r = await client.post("/api/recognize/photo", files={"file": ("a.txt", b"x", "text/plain")})
    assert r.status_code == 415
    assert (await client.get("/api/recognize/status")).json() == {"photo": False}


async def test_yandex_ocr_client():
    seen = {}

    def handler(request):
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200, json={"result": {"textAnnotation": {"fullText": "KNECHT OC 90"}}}
        )

    c = ocr_mod.YandexVisionOcr("KEY", "FOLDER")
    c._http = httpx.AsyncClient(
        headers={"Authorization": "Api-Key KEY", "x-folder-id": "FOLDER"},
        transport=httpx.MockTransport(handler),
    )
    text = await c.recognize(b"img", "image/jpeg")
    assert text == "KNECHT OC 90"
    assert seen["headers"]["authorization"] == "Api-Key KEY"
    assert seen["body"]["mimeType"] == "image/jpeg" and seen["body"]["languageCodes"] == [
        "ru",
        "en",
    ]


async def test_photo_with_provider(client, monkeypatch):
    class Fake:
        async def recognize(self, image, mime):
            return "MANN-FILTER\nW 712/75"

    monkeypatch.setattr(ocr_mod, "_ocr", Fake())
    from app.recognition import router as rr

    monkeypatch.setattr(rr, "get_ocr", lambda: Fake())
    await login(client)
    r = await client.post("/api/recognize/photo", files={"file": ("p.png", b"png", "image/png")})
    assert r.status_code == 200 and "W71275" in r.json()["candidates"]
    assert get_settings().ocr_daily_limit_per_user == 30
    assert select  # noqa
