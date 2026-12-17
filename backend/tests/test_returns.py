from app.core.config import get_settings
from tests.test_orders import admin, as_subscriber, order_and_pay, reset_mock  # noqa: F401


async def received(client, admin):  # noqa: F811
    order = await order_and_pay(client)
    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready", "completed"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    return order


def policies(monkeypatch, **mock):
    base = {"days": 14, "fee_percent": 10, "defect_days": 365, "text": "Тест", "confirmed": True}
    monkeypatch.setattr(get_settings(), "return_policies", {"mock": {**base, **mock}})


async def test_not_before_received(client):
    await as_subscriber(client, "ret1@example.ru")
    order = await order_and_pay(client)
    opts = (await client.get(f"/api/orders/{order['id']}/returns/options")).json()
    assert not opts[0]["allowed"] and "после получения" in opts[0]["why"]


async def test_return_by_supplier_rules(client, admin, monkeypatch):  # noqa: F811
    policies(monkeypatch)
    await as_subscriber(client, "ret2@example.ru")
    order = await received(client, admin)
    item = order["items"][0]
    opts = (await client.get(f"/api/orders/{order['id']}/returns/options")).json()
    o = opts[0]
    assert o["fee_percent"] == 10 and o["policy_text"] == "Тест"
    if not item["returnable"]:
        assert not o["allowed"] and o["defect_only"]
        return
    r = await client.post(
        "/api/returns",
        json={"order_id": order["id"], "item_id": item["id"], "qty": 1, "reason": "not_fit"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["amount"] == item["price"] and body["fee"] == -(-item["price"] // 10)
    assert body["refund"] == body["amount"] - body["fee"] and body["status"] == "new"
    # дважды ту же штуку не вернуть
    left = (await client.get(f"/api/orders/{order['id']}/returns/options")).json()[0]
    assert left["available_qty"] == item["qty"] - 1

    rid = body["id"]
    bad = await admin.post(f"/api/admin/returns/{rid}", json={"status": "rejected"})
    assert bad.status_code == 400
    ok = await admin.post(f"/api/admin/returns/{rid}", json={"status": "approved"})
    assert ok.json()["status"] == "approved"
    done = await admin.post(f"/api/admin/returns/{rid}", json={"status": "refunded"})
    assert done.json()["status"] == "refunded"
    mine = (await client.get("/api/returns")).json()
    assert mine[0]["status_title"] == "Деньги возвращены"


async def test_expired_only_defect(client, admin, monkeypatch):  # noqa: F811
    policies(monkeypatch, days=0)
    await as_subscriber(client, "ret3@example.ru")
    order = await received(client, admin)
    item = order["items"][0]
    o = (await client.get(f"/api/orders/{order['id']}/returns/options")).json()[0]
    assert not o["allowed"] and o["defect_only"]
    body = {"order_id": order["id"], "item_id": item["id"], "qty": 1}
    r = await client.post("/api/returns", json={**body, "reason": "changed_mind"})
    assert r.status_code == 400
    r = await client.post("/api/returns", json={**body, "reason": "defect"})
    assert r.status_code == 400 and "брак" in r.json()["detail"]
    r = await client.post(
        "/api/returns", json={**body, "reason": "defect", "comment": "Течёт корпус"}
    )
    assert r.status_code == 200 and r.json()["fee"] == 0


async def test_default_policy_for_unknown_supplier(monkeypatch):
    from app.returns.service import policy_for

    monkeypatch.setattr(get_settings(), "return_policies", {"*": {"days": 3}})
    assert policy_for("shate")["days"] == 3 and policy_for("shate")["confirmed"] is False
