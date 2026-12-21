import uuid
from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.auth.deps import AdminUser
from app.core.config import get_settings
from app.core.deps import DbSession
from app.delivery import logistics
from app.delivery.providers import get_delivery
from app.delivery.yandex import Contact, YandexError

router = APIRouter(prefix="/delivery", tags=["delivery"])


@router.get("/points")
async def points(city: str = "") -> dict:
    d = get_delivery()
    quote_price = None
    pts = await d.points(city)
    if pts:
        quote_price = (await d.quote(pts[0].id)).price
    return {
        "provider": d.name,
        "title": d.title,
        "price": quote_price,
        "points": [asdict(p) for p in pts],
    }


@router.get("/options")
async def options(city: str) -> dict:
    """Способы доставки для города: курьер (цена после адреса) и пункты выдачи."""
    try:
        ms = logistics.methods(city)
    except logistics.DeliveryError as e:
        raise HTTPException(422, str(e)) from e
    return {"cities": list(logistics.CITIES), "methods": [asdict(m) for m in ms]}


class QuoteIn(BaseModel):
    city: str
    method: str
    point_id: str | None = None
    address: str | None = Field(default=None, max_length=300)


@router.post("/quote")
async def quote(body: QuoteIn) -> dict:
    """Цена доставки до оплаты."""
    try:
        q = await logistics.quote(body.city, body.method, body.point_id, body.address)
    except logistics.DeliveryError as e:
        raise HTTPException(422, str(e)) from e
    return asdict(q)


admin_router = APIRouter(prefix="/admin/orders", tags=["delivery"])


@admin_router.post("/{order_id}/courier")
async def call_courier(order_id: uuid.UUID, _: AdminUser, db: DbSession) -> dict:
    """Вызвать курьера Яндекса: со склада AutoEuro (Пермь) или от нас (Москва) до клиента."""
    from app.orders.models import Order
    from app.orders.service import _event

    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Заказ не найден")
    point = dict(order.delivery_point or {})
    if point.get("method") != "courier":
        raise HTTPException(409, "Этот заказ без курьерской доставки")
    if order.status not in ("ordered", "in_transit", "ready"):
        raise HTTPException(409, "Курьера вызывают, когда заказ оформлен у поставщика")
    if point.get("claim_id"):
        raise HTTPException(409, "Курьер уже вызван")
    y = logistics.yandex()
    s = get_settings()
    if y is None or not point.get("from"):
        claim, note = None, "Яндекс Доставка не подключена: вызовите курьера вручную"
    else:
        sender = s.courier_sender
        names = ", ".join(f"{i.brand} {i.code}" for i in order.items)[:180]
        try:
            claim = await y.create_claim(
                point["from"],
                point["address"],
                Contact(sender.get("name", "Sourex"), sender.get("phone", "")),
                Contact(order.recipient_name, order.recipient_phone),
                f"Заказ №{order.number}: {names}",
                f"Заказ Sourex №{order.number}",
            )
        except YandexError as e:
            raise HTTPException(502, str(e)) from e
        note = f"Вызван курьер Яндекса, заявка {claim}"
    point["claim_id"] = claim or "manual"
    order.delivery_point = point
    _event(order, order.status, note, by_admin=True)
    await db.commit()
    return {"claim_id": claim, "note": note}
