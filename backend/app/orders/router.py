import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.billing.models import Payment
from app.billing.providers import get_provider
from app.billing.service import create_payment
from app.catalog.access import can_see_prices
from app.core.deps import DbSession, RedisDep
from app.installments.provider import get_installments
from app.orders import service
from app.orders.models import Order
from app.orders.schemas import (
    CartAddIn,
    CartItemOut,
    CartOut,
    CartQtyIn,
    CheckoutIn,
    CheckoutOut,
    OrderOut,
    SavingsOut,
    order_out,
)
from app.suppliers.base import SupplierError

router = APIRouter(tags=["orders"])


def http_error(e: service.OrderError) -> HTTPException:
    code = 409 if e.code in ("cart_changed", "not_enough", "offer_gone") else 400
    if e.code == "not_found":
        code = 404
    return HTTPException(code, {"code": e.code, "message": e.message, "details": e.details})


async def _cart_out(db, user, redis=None) -> CartOut:
    from app.core.redis import redis_client
    from app.reliability.service import cached, eta_date

    redis = redis or redis_client
    stats = await cached(redis)
    items = await service.cart(db, user)
    out = [
        CartItemOut(
            id=i.id,
            brand=i.brand,
            code=i.code,
            name=i.name,
            qty=i.qty,
            packing=i.packing,
            price=i.price,
            retail_price=i.retail_price,
            sum=i.price * i.qty,
            returnable=i.returnable,
            delivery_days_max=i.delivery_days_max,
            eta_date=await eta_date(
                redis, i.supplier, i.warehouse, i.delivery_days_max, stats=stats
            ),
        )
        for i in items
    ]
    return CartOut(
        items=out,
        subtotal=sum(i.sum for i in out),
        savings=service.savings_of(items),
    )


@router.get("/savings")
async def savings(user: CurrentUser, db: DbSession) -> SavingsOut:
    """Сколько клиент сэкономил за всё время против розничных цен."""
    return SavingsOut(**await service.total_savings(db, user))


@router.get("/cart")
async def get_cart(user: CurrentUser, db: DbSession) -> CartOut:
    return await _cart_out(db, user)


@router.post("/cart")
async def add_to_cart(
    body: CartAddIn, user: CurrentUser, db: DbSession, redis: RedisDep
) -> CartOut:
    if not await can_see_prices(db, user):
        raise HTTPException(403, "Заказывать по оптовым ценам можно с подпиской")
    try:
        await service.add_to_cart(db, redis, user, body.brand, body.code, body.offer_key, body.qty)
    except service.OrderError as e:
        raise http_error(e) from e
    except SupplierError as e:
        raise HTTPException(503, str(e)) from e
    return await _cart_out(db, user)


@router.patch("/cart/{item_id}")
async def set_qty(item_id: uuid.UUID, body: CartQtyIn, user: CurrentUser, db: DbSession) -> CartOut:
    try:
        await service.set_cart_qty(db, user, item_id, body.qty)
    except service.OrderError as e:
        raise http_error(e) from e
    return await _cart_out(db, user)


@router.delete("/cart", status_code=204)
async def clear(user: CurrentUser, db: DbSession) -> None:
    await service.clear_cart(db, user)


@router.post("/orders/checkout")
async def checkout(
    body: CheckoutIn, user: CurrentUser, db: DbSession, redis: RedisDep
) -> CheckoutOut:
    """Оформить заказ из корзины и получить ссылку на оплату."""
    if not await can_see_prices(db, user):
        raise HTTPException(403, "Заказывать по оптовым ценам можно с подпиской")
    inst = get_installments() if body.installment else None
    if body.installment:
        subtotal = sum(i.price * i.qty for i in await service.cart(db, user))
        if inst is None or not inst.plans(subtotal):
            raise HTTPException(422, "Оплата частями недоступна для этой суммы")
    data = service.CheckoutData(
        point_id=body.point_id,
        method=body.method,
        city=body.city,
        address=body.address,
        recipient_name=body.recipient_name,
        recipient_phone=body.recipient_phone,
        comment=body.comment,
        vehicle_id=body.vehicle_id,
    )
    try:
        order = await service.checkout(db, redis, user, data)
    except service.OrderError as e:
        raise http_error(e) from e
    except SupplierError as e:
        raise HTTPException(503, str(e)) from e
    # доставка и сбор могли вывести сумму за лимит банка: тогда обычная оплата
    provider = inst if inst and inst.plans(order.total) else get_provider()
    payment = await create_payment(
        db,
        provider,
        user_id=user.id,
        purpose="order",
        amount=order.total,
        description=f"Заказ Sourex №{order.number}",
        return_url=body.return_url,
        order_id=order.id,
    )
    return CheckoutOut(
        order_id=order.id,
        number=order.number,
        total=order.total,
        confirmation_url=payment.confirmation_url,
        installment=provider is inst,
    )


async def _own(db, user, order_id: uuid.UUID) -> Order:
    order = await db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "Заказ не найден")
    return order


async def _payment_url(db, order: Order) -> str | None:
    if order.status != "awaiting_payment":
        return None
    return await db.scalar(
        select(Payment.confirmation_url)
        .where(Payment.order_id == order.id, Payment.status == "pending")
        .order_by(Payment.created_at.desc())
        .limit(1)
    )


@router.get("/orders")
async def my_orders(user: CurrentUser, db: DbSession) -> list[OrderOut]:
    rows = await db.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())
    )
    return [order_out(o, payment_url=await _payment_url(db, o)) for o in rows]


@router.get("/orders/{order_id}")
async def my_order(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderOut:
    order = await _own(db, user, order_id)
    return order_out(order, payment_url=await _payment_url(db, order))


@router.get("/orders/{order_id}/handover")
async def handover(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> dict:
    """Код получения и QR: клиент показывает их при выдаче. Сотрудник сканирует QR
    телефоном и подтверждает выдачу в один шаг."""
    import segno

    from app.core.config import get_settings

    order = await _own(db, user, order_id)
    if order.status not in ("in_transit", "ready") or not order.handover_code:
        raise HTTPException(404, "Код появится, когда заказ передадут в доставку")
    url = f"{get_settings().site_url}/handover?o={order.id}&c={order.handover_code}"
    svg = segno.make(url, error="m").svg_inline(scale=5, border=2, dark="#15181b", light="#ffffff")
    return {"code": order.handover_code, "qr_svg": svg}


@router.post("/orders/{order_id}/reorder")
async def reorder(
    order_id: uuid.UUID, user: CurrentUser, db: DbSession, redis: RedisDep
) -> list[dict]:
    """Заказать снова то же самое: всё из заказа в корзину по сегодняшним ценам."""
    if not await can_see_prices(db, user):
        raise HTTPException(403, "Заказывать по оптовым ценам можно с подпиской")
    order = await _own(db, user, order_id)
    return [r.__dict__ for r in await service.reorder(db, redis, user, order)]


@router.post("/orders/{order_id}/cancel")
async def cancel(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderOut:
    order = await _own(db, user, order_id)
    try:
        await service.cancel_by_user(db, order)
    except service.OrderError as e:
        raise http_error(e) from e
    return order_out(order)
