import csv
import io

from openpyxl import load_workbook

from tests.conftest import login
from tests.test_billing import buy
from tests.test_orders import CHECKOUT, GOOD, reset_mock  # noqa: F401


async def test_export_needs_business(client):
    await login(client, "solo@example.ru")
    await buy(client, "1m")
    assert (await client.get("/api/business/export")).status_code == 403


async def test_export_orders_and_estimates(client):
    await login(client, "garage@example.ru")
    await buy(client, "biz1m")
    await client.put(
        "/api/business/profile",
        json={"kind": "service", "company_name": "Гараж", "markup_percent": 20},
    )
    cl = (await client.post("/api/business/clients", json={"name": "Анна"})).json()
    await client.post("/api/cart", json={**GOOD, "qty": 2})
    await client.post(
        "/api/estimates", json={"title": "ТО Анне", "for_client": True, "client_id": cl["id"]}
    )
    r = await client.post("/api/orders/checkout", json=CHECKOUT)
    await client.post(r.json()["confirmation_url"])

    x = await client.get("/api/business/export", params={"kind": "orders"})
    assert x.status_code == 200 and "attachment" in x.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(x.content)).active
    rows = list(ws.values)
    assert rows[0][0] == "Дата" and len(rows) == 2
    assert rows[1][5] == "OC90" and rows[1][7] == 2 and rows[1][9] == rows[1][8] * 2

    c = await client.get("/api/business/export", params={"kind": "estimates", "fmt": "csv"})
    text = c.content.decode("cp1251")
    lines = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert lines[0][2] == "Клиент" and lines[1][2] == "Анна" and lines[1][10] == "20"
    assert int(lines[1][8]) >= int(lines[1][7])

    bad = await client.get("/api/business/export", params={"kind": "x"})
    assert bad.status_code == 422
