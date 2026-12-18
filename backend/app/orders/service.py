"""Корзина и заказы.

Путь заказа:
awaiting_payment → (оплата) → review | ordered | supplier_error
review / supplier_error → (админ одобрил) → ordered, или (отклонил) → refund_pending
ordered → in_transit → ready → completed
awaiting_payment → canceled (клиент передумал до оплаты)
"""

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from redis.asyncio import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.catalog import service as catalog
from app.core.config import get_settings
from app.core.redis import redis_client
from app.delivery import logistics
from app.delivery.providers import get_delivery
from app.garage.models import Vehicle
from app.orders.models import CartItem, Order, OrderEvent, OrderItem
from app.orders.money import get_money_scheme
from app.reliability.service import eta_date
from app.suppliers.base import SupplierError, SupplierOffer, SupplierOrderLine
from app.suppliers.registry import get_supplier, get_supplier_by_name

log = logging.getLogger("sourex.orders")

STATUSES = {
    "awaiting_payment": "Ждёт оплаты",
    "paid": "Оплачен",
    "review": "На проверке",
    "ordered": "Заказан у поставщика",
    "supplier_error": "Ошибка у поставщика",
    "in_transit": "В пути",
    "ready": "Ждёт в пункте выдачи",
    "completed": "Выполнен",
    "canceled": "Отменён",
    "refund_pending": "Возврат денег",
}

# Какие статусы администратор может выставить вручную из какого
ADMIN_TRANSITIONS = {
    "ordered": {"in_transit", "canceled"},
    "in_transit": {"ready"},
    "refund_pending": {"canceled"},
}

PAID_STATUSES = {"review", "ordered", "supplier_error", "in_transit", "ready", "completed"}


class OrderError(Exception):
    def __init__(self, message: str, code: str = "error", details: list | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or []


def _round_qty(qty: int, packing: int) -> int:
    packing = max(packing, 1)
    return max(packing, -(-qty // packing) * packing)


def _find(offers: list[SupplierOffer], offer_key: str) -> SupplierOffer | None:
    return next((o for o in offers if o.offer_key == offer_key), None)


# ---------- корзина ----------


async def cart(db: AsyncSession, user: User) -> list[CartItem]:
    rows = await db.scalars(
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.added_at)
    )
    return list(rows)


async def add_to_cart(
    db: AsyncSession, redis: Redis, user: User, brand: str, code: str, offer_key: str, qty: int
) -> CartItem:
    supplier = get_supplier()
    offers = await catalog.search_offers(redis, supplier, brand, code)
    offer = _find(offers, offer_key)
    if offer is None:
        raise OrderError("Предложение устарело, обновите поиск", "offer_gone")
    item = await db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id,
            CartItem.supplier == offer.supplier,
            CartItem.offer_key == offer_key,
        )
    )
    new_qty = _round_qty((item.qty if item else 0) + qty, offer.packing)
    if new_qty > offer.amount:
        raise OrderError(f"У поставщика только {offer.amount} шт.", "not_enough")
    if item is None:
        item = CartItem(
            user_id=user.id,
            supplier=offer.supplier,
            offer_key=offer.offer_key,
            search_brand=catalog.normalize_brand(brand),
            search_code=catalog.normalize_code(code),
            qty=0,
        )
        db.add(item)
    _fill(item, offer)
    item.qty = new_qty
    await db.commit()
    return item


def _fill(item: CartItem, offer: SupplierOffer) -> None:
    item.brand = offer.brand
    item.code = offer.code
    item.name = offer.name
    item.packing = offer.packing
    item.price = int(catalog.sell_price(offer.price))
    item.retail_price = max(int(catalog.retail_price(offer.price)), item.price)
    item.purchase_price = offer.price
    item.returnable = offer.returnable
    item.rejects_percent = offer.rejects_percent
    item.delivery_days_max = offer.delivery_days_max
    item.warehouse = offer.warehouse
    item.from_stock = offer.is_own_stock


@dataclass
class AddResult:
    brand: str
    code: str
    ok: bool
    message: str


async def add_best_offer(
    db: AsyncSession,
    redis: Redis,
    user: User,
    brand: str,
    code: str,
    qty: int,
    prefer_offer_key: str | None = None,
) -> AddResult:
    """Положить в корзину деталь по артикулу: то же предложение, если оно ещё есть,
    иначе самое дешёвое оригинальное, которого хватает по количеству
    (при равной цене — с возвратом и быстрее)."""
    try:
        offers = await catalog.search_offers(redis, get_supplier(), brand, code)
    except SupplierError as e:
        return AddResult(brand, code, False, str(e))
    best = _find(offers, prefer_offer_key) if prefer_offer_key else None
    if best is None or best.amount < qty:
        fits = [
            o
            for o in offers
            if not o.is_cross and o.amount >= qty and o.brand.upper() == brand.upper()
        ] or [o for o in offers if not o.is_cross and o.amount >= qty]
        if not fits:
            return AddResult(brand, code, False, "Нет в наличии")
        best = min(fits, key=lambda o: (o.price, not o.returnable, o.delivery_days_max or 99))
    try:
        await add_to_cart(db, redis, user, brand, code, best.offer_key, qty)
    except OrderError as e:
        return AddResult(brand, code, False, e.message)
    return AddResult(brand, code, True, "Добавлено в корзину")


async def reorder(db: AsyncSession, redis: Redis, user: User, order: Order) -> list[AddResult]:
    """Положить в корзину всё из прошлого заказа по сегодняшним ценам."""
    return [
        await add_best_offer(
            db, redis, user, i.search_brand, i.search_code, i.qty, prefer_offer_key=i.offer_key
        )
        for i in order.items
    ]


async def set_cart_qty(db: AsyncSession, user: User, item_id: uuid.UUID, qty: int) -> None:
    item = await db.get(CartItem, item_id)
    if item is None or item.user_id != user.id:
        raise OrderError("Позиция не найдена", "not_found")
    if qty <= 0:
        await db.delete(item)
    else:
        item.qty = _round_qty(qty, item.packing)
    await db.commit()


async def clear_cart(db: AsyncSession, user: User) -> None:
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()


async def _fresh_offers(redis: Redis, keys: set[tuple[str, str]]) -> dict:
    supplier = get_supplier()
    result = {}
    for brand, code in keys:
        result[(brand, code)] = await catalog.search_offers(
            redis, supplier, brand, code, fresh=True
        )
    return result


# ---------- экономия ----------


def savings_of(items) -> int:
    return sum(max(i.retail_price - i.price, 0) * i.qty for i in items)


async def total_savings(db: AsyncSession, user: User) -> dict:
    from app.billing.models import Payment

    orders = list(
        await db.scalars(
            select(Order).where(Order.user_id == user.id, Order.status.in_(PAID_STATUSES))
        )
    )
    spent = await db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.user_id == user.id,
            Payment.purpose == "subscription",
            Payment.status == "succeeded",
        )
    )
    saved = sum(savings_of(o.items) for o in orders)
    return {
        "saved": saved,
        "subscription_spent": int(spent),
        "net": saved - int(spent),
        "orders": len(orders),
        "retail_markup_percent": get_settings().retail_markup_percent,
    }


# ---------- оформление ----------


@dataclass
class CheckoutData:
    point_id: str | None
    recipient_name: str
    recipient_phone: str
    comment: str | None = None
    vehicle_id: uuid.UUID | None = None
    method: str = "pickup"
    city: str | None = None
    address: str | None = None


async def checkout(db: AsyncSession, redis: Redis, user: User, data: CheckoutData) -> Order:
    """Создать заказ из корзины. Перед этим цены и наличие проверяются у поставщика заново:
    если что-то изменилось, корзина обновляется и заказ не создаётся."""
    items = await cart(db, user)
    if not items:
        raise OrderError("Корзина пуста", "empty")
    if data.vehicle_id is not None:
        v = await db.get(Vehicle, data.vehicle_id)
        if v is None or v.user_id != user.id:
            raise OrderError("Машина не найдена", "bad_vehicle")
    city = data.city
    if city is None and data.point_id:
        p = get_delivery().point(data.point_id)
        city = p.city if p else ""
    try:
        quote = await logistics.quote(city or "", data.method, data.point_id, data.address)
    except ValueError as e:
        raise OrderError(str(e), "bad_point") from e

    fresh = await _fresh_offers(redis, {(i.search_brand, i.search_code) for i in items})
    changes = []
    for item in items:
        offer = _find(fresh[(item.search_brand, item.search_code)], item.offer_key)
        if offer is None or offer.amount < item.qty:
            changes.append({"item_id": str(item.id), "name": item.name, "change": "unavailable"})
            continue
        old = item.price
        _fill(item, offer)
        if item.price != old:
            changes.append(
                {
                    "item_id": str(item.id),
                    "name": item.name,
                    "change": "price",
                    "old": old,
                    "new": item.price,
                }
            )
    if changes:
        await db.commit()
        raise OrderError("Цены или наличие изменились, проверьте корзину", "cart_changed", changes)

    subtotal = sum(i.price * i.qty for i in items)
    scheme = get_money_scheme()
    fee = scheme.service_fee(subtotal)
    order = Order(
        user_id=user.id,
        status="awaiting_payment",
        subtotal=subtotal,
        service_fee=fee,
        delivery_price=quote.price,
        total=subtotal + fee + quote.price,
        money_scheme=scheme.code,
        delivery_provider=quote.provider,
        delivery_point=quote.point,
        recipient_name=data.recipient_name,
        recipient_phone=data.recipient_phone,
        comment=data.comment,
        vehicle_id=data.vehicle_id,
        review_reasons=[],
        items=[
            OrderItem(
                supplier=i.supplier,
                offer_key=i.offer_key,
                brand=i.brand,
                code=i.code,
                search_brand=i.search_brand,
                search_code=i.search_code,
                name=i.name,
                qty=i.qty,
                price=i.price,
                retail_price=i.retail_price,
                purchase_price=i.purchase_price,
                returnable=i.returnable,
                rejects_percent=i.rejects_percent,
                delivery_days_max=i.delivery_days_max,
                warehouse=i.warehouse,
                from_stock=i.from_stock,
                eta_date=await eta_date(redis, i.supplier, i.warehouse, i.delivery_days_max),
            )
            for i in items
        ],
        events=[OrderEvent(status="awaiting_payment")],
    )
    db.add(order)
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    return order


# ---------- после оплаты ----------


async def review_reasons(db: AsyncSession, order: Order, fresh: dict | None) -> list[str]:
    s = get_settings()
    reasons = []
    if s.review_first_order:
        earlier = await db.scalar(
            select(func.count())
            .select_from(Order)
            .where(
                Order.user_id == order.user_id,
                Order.id != order.id,
                Order.status.in_(PAID_STATUSES - {"review"}),
            )
        )
        if not earlier:
            reasons.append("Первый заказ клиента")
    if order.total > s.review_total_over:
        reasons.append(f"Сумма больше {s.review_total_over:,} ₽".replace(",", " "))
    for item in order.items:
        if s.review_non_returnable and not item.returnable:
            reasons.append(f"{item.brand} {item.code}: без возврата")
        if item.rejects_percent is not None and item.rejects_percent > s.review_rejects_over:
            reasons.append(f"{item.brand} {item.code}: отказов {item.rejects_percent:g}%")
        if fresh is None:
            continue
        offer = _find(fresh.get((item.search_brand, item.search_code), []), item.offer_key)
        if offer is None or offer.amount < item.qty:
            reasons.append(f"{item.brand} {item.code}: закончился у поставщика")
        elif offer.price > item.purchase_price * (
            1 + Decimal(str(s.review_price_up_percent)) / 100
        ):
            reasons.append(
                f"{item.brand} {item.code}: подорожал у поставщика "
                f"{item.purchase_price} → {offer.price} ₽"
            )
    if fresh is None:
        reasons.append("Не удалось перепроверить цены у поставщика")
    return reasons


def _event(order: Order, status: str, note: str | None = None, by_admin: bool = False) -> None:
    order.status = status
    order.events.append(OrderEvent(status=status, note=note, by_admin=by_admin))


async def on_paid(db: AsyncSession, order_id: uuid.UUID) -> Order | None:
    """Заказ оплачен: проверяем правила и либо отдаём на ручную проверку,
    либо сразу заказываем у поставщика."""
    order = await db.get(Order, order_id, with_for_update=True)
    if order is None or order.status != "awaiting_payment":
        await db.rollback()
        return order
    order.paid_at = datetime.now(UTC)
    try:
        fresh = await _fresh_offers(
            redis_client, {(i.search_brand, i.search_code) for i in order.items}
        )
    except SupplierError:
        log.warning("order %s: supplier recheck failed", order.number)
        fresh = None
    reasons = await review_reasons(db, order, fresh)
    order.review_reasons = reasons
    if reasons:
        order.events.append(OrderEvent(status="paid", note="Оплачен"))
        _event(order, "review", "; ".join(reasons))
        await db.commit()
        return order
    order.events.append(OrderEvent(status="paid", note="Оплачен"))
    return await place_with_supplier(db, order)


async def place_with_supplier(db: AsyncSession, order: Order, by_admin: bool = False) -> Order:
    """Заказать у поставщиков. Если позиции от разных поставщиков, у каждого свой заказ.
    При повторе после ошибки уже принятые части не заказываем второй раз."""
    lines_by_supplier: dict[str, list[SupplierOrderLine]] = defaultdict(list)
    for item in order.items:
        lines_by_supplier[item.supplier].append(SupplierOrderLine(item.offer_key, item.qty))
    single = len(lines_by_supplier) == 1
    done = _placed(order.supplier_order_id, single, next(iter(lines_by_supplier)))
    errors = []
    for name, lines in lines_by_supplier.items():
        if name in done:
            continue
        try:
            res = await get_supplier_by_name(name).create_order(
                lines, f"Sourex заказ №{order.number}"
            )
        except (SupplierError, ValueError) as e:
            errors.append(f"{name}: {e}" if not single else str(e))
            continue
        if res.ok:
            done[name] = res.order_id or ""
        else:
            msg = res.message or "Поставщик не принял заказ"
            errors.append(f"{name}: {msg}" if not single else msg)
    if single:
        order.supplier_order_id = next(iter(done.values()), None)
    else:
        order.supplier_order_id = ", ".join(f"{k}:{v}" for k, v in done.items()) or None
    if errors:
        _event(order, "supplier_error", "; ".join(errors), by_admin)
    else:
        _event(order, "ordered", f"Заказ у поставщика №{order.supplier_order_id}", by_admin)
    await db.commit()
    return order


def _placed(stored: str | None, single: bool, only: str) -> dict[str, str]:
    """Какие части заказа уже приняты поставщиками: {поставщик: номер}."""
    if not stored:
        return {}
    if single:
        return {only: stored}
    return dict(p.split(":", 1) for p in stored.split(", ") if ":" in p)


# ---------- действия ----------


async def approve(db: AsyncSession, order: Order) -> Order:
    if order.status not in ("review", "supplier_error"):
        raise OrderError("Одобрить можно только заказ на проверке или с ошибкой поставщика")
    return await place_with_supplier(db, order, by_admin=True)


async def reject(db: AsyncSession, order: Order, reason: str) -> Order:
    if order.status not in ("review", "supplier_error"):
        raise OrderError("Отклонить можно только заказ на проверке или с ошибкой поставщика")
    _event(order, "refund_pending", reason, by_admin=True)
    await db.commit()
    return order


async def set_status(db: AsyncSession, order: Order, status: str, note: str | None) -> Order:
    if status not in ADMIN_TRANSITIONS.get(order.status, set()):
        raise OrderError(
            f"Нельзя перевести из «{STATUSES[order.status]}» в «{STATUSES.get(status, status)}»"
        )
    _event(order, status, note, by_admin=True)
    if status in ("in_transit", "ready") and not order.handover_code:
        await _send_handover_code(db, order)
    await db.commit()
    return order


async def _send_handover_code(db: AsyncSession, order: Order) -> None:
    import secrets

    from app.auth.models import User
    from app.notifications.service import notify

    order.handover_code = f"{secrets.randbelow(10**6):06d}"
    user = await db.get(User, order.user_id)
    await notify(
        db,
        user,
        "order",
        f"Код получения заказа №{order.number}",
        f"Назовите код {order.handover_code} или покажите QR из кабинета при получении. "
        "Не сообщайте код, пока не проверили детали.",
        "/cabinet?tab=orders",
    )


async def confirm_handover(db: AsyncSession, order: Order, code: str, by: str) -> Order:
    """Получение подтверждено кодом из SMS/письма или QR: заказ «Выполнен», уходит чек расчёта."""
    if order.status not in ("in_transit", "ready"):
        raise OrderError("Заказ ещё не передан в доставку или уже выполнен")
    if not order.handover_code or code.strip() != order.handover_code:
        raise OrderError("Код не совпадает")
    _event(order, "completed", f"Получение подтверждено кодом ({by})", by_admin=True)
    await db.commit()
    from app.fiscal.service import on_order_completed

    await on_order_completed(db, order)
    return order


async def cancel_by_user(db: AsyncSession, order: Order) -> Order:
    if order.status == "awaiting_payment":
        _event(order, "canceled", "Отменён клиентом")
    elif order.status == "review":
        _event(order, "refund_pending", "Клиент отменил заказ до отправки поставщику")
    else:
        raise OrderError("Этот заказ уже нельзя отменить, напишите в поддержку")
    await db.commit()
    return order
