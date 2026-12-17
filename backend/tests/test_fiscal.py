from app.core.config import get_settings
from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import admin, as_subscriber, order_and_pay, reset_mock  # noqa: F401


async def receipts(admin):  # noqa: F811
    return (await admin.get("/api/admin/receipts")).json()


async def test_subscription_receipt_is_service(client, admin):  # noqa: F811
    await login(client, "r1@example.ru")
    await buy(client, "1m")
    r = [x for x in await receipts(admin) if x["email"] == "r1@example.ru"]
    assert len(r) == 1 and r[0]["stage"] == "full" and r[0]["status"] == "sent"
    item = r[0]["items"][0]
    assert item["payment_object"] == "service" and not item["agent"] and r[0]["total"] == 490


async def test_order_agent_receipts(client, admin, monkeypatch):  # noqa: F811
    s = get_settings()
    monkeypatch.setattr(s, "supplier_info", {"mock": {"name": "ООО Тест", "inn": "5900000000"}})
    monkeypatch.setattr(s, "seller_inn", "590000000000")
    await as_subscriber(client, "r2@example.ru")
    order = await order_and_pay(client)
    mine = [x for x in await receipts(admin) if x["email"] == "r2@example.ru"]
    pre = next(x for x in mine if x["stage"] == "prepayment")
    part = pre["items"][0]
    assert part["agent"] and part["supplier"]["inn"] == "5900000000"
    assert part["payment_method"] == "full_prepayment" and part["payment_object"] == "commodity"
    assert pre["total"] == order["total"] and pre["warnings"] == []
    assert not any(i["name"] == "Агентское вознаграждение" for i in pre["items"])

    await admin.post(f"/api/admin/orders/{order['id']}/approve")
    for st in ["in_transit", "ready", "completed"]:
        await admin.post(f"/api/admin/orders/{order['id']}/status", json={"status": st})
    mine = [x for x in await receipts(admin) if x["email"] == "r2@example.ru"]
    st = next(x for x in mine if x["stage"] == "settlement")
    assert st["items"][0]["payment_method"] == "full_payment" and st["total"] == pre["total"]


async def test_agent_fee_setting(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "agent_fee_percent", 2.5)
    await as_subscriber(client, "r3@example.ru")
    order = await order_and_pay(client)
    assert order["service_fee"] == -(-order["subtotal"] * 25 // 1000)


async def test_missing_inn_warns(client, admin, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "supplier_info", {})
    await as_subscriber(client, "r4@example.ru")
    await order_and_pay(client)
    pre = next(
        x
        for x in await receipts(admin)
        if x["email"] == "r4@example.ru" and x["stage"] == "prepayment"
    )
    assert any("ИНН" in w for w in pre["warnings"])
