from datetime import UTC, datetime

from app.core.config import get_settings
from app.returns.rules import AUTOEURO
from app.returns.service import _has, add_days, policy_for
from tests.test_orders import admin, as_subscriber, complete, order_and_pay, reset_mock  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


async def received(client, admin):  # noqa: F811
    order = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    await complete(admin, order["id"])
    return (await client.get(f"/api/orders/{order['id']}")).json()


async def opts(client, order):
    o = (await client.get(f"/api/orders/{order['id']}/returns/options")).json()[0]
    return o, {k["kind"]: k for k in o["kinds"]}


async def test_not_before_received(client):
    await as_subscriber(client, "ret1@example.ru")
    order = await order_and_pay(client)
    _, kinds = await opts(client, order)
    assert not kinds["good"]["allowed"] and "после получения" in kinds["good"]["why"]


async def test_good_quality_return(client, admin):  # noqa: F811
    await as_subscriber(client, "ret2@example.ru")
    order = await received(client, admin)
    item = order["items"][0]
    o, kinds = await opts(client, order)
    assert "21 дня" in o["policy_text"] and set(kinds) == set(AUTOEURO["kinds"])
    good = kinds["good"]
    body = {"order_id": order["id"], "item_id": item["id"], "qty": 1, "kind": "good"}
    if not good["allowed"]:
        assert item["returnable"] is False
        return
    days = (datetime.fromisoformat(good["deadline"]) - datetime.now(UTC)).days
    assert days in ((20, 21) if item["from_stock"] else (9, 10))
    r = await client.post("/api/returns", json=body)
    assert r.status_code == 400 and "упаковка" in r.json()["detail"]
    r = await client.post("/api/returns", json={**body, "confirmed": True})
    assert r.status_code == 200, r.text
    ret = r.json()
    assert ret["status"] == "new" and ret["refund"] == item["price"] and ret["fee"] == 0
    rid = ret["id"]
    ok = (await admin.post(f"/api/admin/returns/{rid}", json={"status": "approved"})).json()
    assert ok["status"] == "approved"
    mine = (await client.get("/api/returns")).json()[0]
    assert "7 дней" in mine["deadline_note"]
    done = await admin.post(f"/api/admin/returns/{rid}", json={"status": "refunded"})
    assert done.json()["status"] == "refunded"

    rep = await admin.get("/api/admin/reports/orders?fmt=csv")
    text = rep.content.decode("cp1251")
    line = next(x for x in text.splitlines() if f";{order['number']};" in x)
    assert "Выполнен" in line and f";{item['price']};{order['total'] - item['price']}" in line


async def test_visible_defect_needs_photos(client, admin):  # noqa: F811
    await as_subscriber(client, "ret3@example.ru")
    order = await received(client, admin)
    item = order["items"][0]
    body = {"order_id": order["id"], "item_id": item["id"], "qty": 1, "kind": "visible_defect"}
    r = await client.post("/api/returns", json=body)
    assert r.status_code == 400  # нужно описание
    r = await client.post("/api/returns", json={**body, "comment": "Трещина на корпусе"})
    ret = r.json()
    assert ret["status"] == "docs" and {d["kind"] for d in ret["missing_docs"]} == {
        "photo_part",
        "photo_pack",
    }
    rid = ret["id"]
    for kind in ("photo_part", "photo_pack"):
        r = await client.post(
            f"/api/returns/{rid}/files?kind={kind}",
            files={"file": ("p.png", PNG, "image/png")},
        )
        assert r.status_code == 200, r.text
    ret = r.json()
    assert ret["status"] == "new" and not ret["missing_docs"]
    f = await client.get(ret["files"][0]["url"])
    assert f.status_code == 200 and f.content == PNG
    seen = (await admin.get("/api/admin/returns?status=new")).json()
    assert any(x["id"] == rid for x in seen)


async def test_hidden_defect_needs_car_and_sto_docs(client, admin):  # noqa: F811
    await as_subscriber(client, "ret4@example.ru")
    order = await received(client, admin)
    item = order["items"][0]
    body = {
        "order_id": order["id"],
        "item_id": item["id"],
        "qty": 1,
        "kind": "hidden_defect",
        "comment": "Течёт после 2 недель",
    }
    r = await client.post("/api/returns", json=body)
    assert r.status_code == 400 and "машину" in r.json()["detail"]
    car = {
        "make": "Kia",
        "model": "Rio",
        "vin": "Z94CB41AAER123456",
        "year": 2019,
        "mileage": 80000,
    }
    ret = (await client.post("/api/returns", json={**body, "car": car})).json()
    assert ret["status"] == "docs" and len(ret["missing_docs"]) == 5
    assert ret["car"]["vin"] == "Z94CB41AAER123456"


async def test_handover_qr(client, admin):  # noqa: F811
    await as_subscriber(client, "ret5@example.ru")
    order = await order_and_pay(client)
    assert (await client.get(f"/api/orders/{order['id']}/handover")).status_code == 404
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": "in_transit"})
    o = (await client.get(f"/api/orders/{order['id']}")).json()
    assert o["handover_ready"]
    h = (await client.get(f"/api/orders/{order['id']}/handover")).json()
    assert len(h["code"]) == 6 and h["qr_svg"].startswith("<svg")


def test_rules_helpers(monkeypatch):
    pol = policy_for("autoeuro")
    assert _has("Масло моторное 5W-30", pol["nonreturnable"])
    assert _has("Фара передняя левая", pol["fragile"])
    assert _has("Форсунка топливная", pol["sealed"])
    assert not _has("Фильтр масляный", pol["fragile"])
    fri = datetime(2026, 12, 18, 12, tzinfo=UTC)  # пятница
    assert add_days(fri, 2, working=True).weekday() == 1  # вторник
    monkeypatch.setattr(get_settings(), "return_policies", {"shate": {"handover_days": 3}})
    assert policy_for("shate")["handover_days"] == 3 and policy_for("x")["handover_days"] == 7
