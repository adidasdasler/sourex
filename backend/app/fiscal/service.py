import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.models import Payment
from app.fiscal.builder import Draft, order_receipt, service_receipt
from app.fiscal.models import Receipt
from app.fiscal.providers import get_fiscal

log = logging.getLogger("sourex.fiscal")

TITLES = {
    "subscription": "Доступ к сервису Sourex",
    "selection": "Подбор запчастей под ключ",
    "gift": "Подарочный сертификат на доступ к сервису Sourex",
    "corporate": "Доступ к сервису Sourex для сотрудников",
}


async def _issue(db: AsyncSession, payment: Payment, draft: Draft, order_id=None) -> Receipt:
    user = await db.get(User, payment.user_id)
    fiscal = get_fiscal()
    r = Receipt(
        payment_id=payment.id,
        order_id=order_id,
        stage=draft.stage,
        email=user.email,
        total=draft.total,
        items=draft.items_json(),
        warnings=draft.warnings,
        provider=fiscal.name,
    )
    db.add(r)
    await db.flush()
    try:
        r.external_id = await fiscal.send(r)
        r.status = "sent"
    except Exception as e:  # касса недоступна: чек останется в очереди на повтор
        log.exception("receipt failed")
        r.status, r.error = "failed", str(e)[:500]
    await db.commit()
    return r


async def on_payment(db: AsyncSession, payment: Payment) -> Receipt | None:
    """Чек при оплате. Один на платёж."""
    if await db.scalar(select(Receipt.id).where(Receipt.payment_id == payment.id).limit(1)):
        return None
    if payment.purpose == "order" and payment.order_id:
        from app.orders.models import Order

        order = await db.get(Order, payment.order_id)
        return await _issue(db, payment, order_receipt(order, "prepayment"), order.id)
    title = TITLES.get(payment.purpose, "Услуги сервиса Sourex")
    if payment.purpose == "subscription" and payment.tariff_code:
        title = f"{title}, тариф {payment.tariff_code}"
    return await _issue(db, payment, service_receipt(title, payment.amount))


async def on_order_completed(db: AsyncSession, order) -> Receipt | None:
    """Второй чек «полный расчёт» при выдаче заказа, зачёт предоплаты."""
    pre = await db.scalar(
        select(Receipt).where(Receipt.order_id == order.id, Receipt.stage == "prepayment")
    )
    if pre is None:
        return None
    if await db.scalar(
        select(Receipt.id).where(Receipt.order_id == order.id, Receipt.stage == "settlement")
    ):
        return None
    payment = await db.get(Payment, pre.payment_id)
    return await _issue(db, payment, order_receipt(order, "settlement"), order.id)
