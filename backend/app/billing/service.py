import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.models import Payment, Subscription, Tariff
from app.billing.providers import PaymentProvider


def now() -> datetime:
    return datetime.now(UTC)


async def active_until(db: AsyncSession, user_id: uuid.UUID) -> datetime | None:
    """До какого момента у пользователя оплачен доступ (None, если не оплачен)."""
    ends = await db.scalar(
        select(func.max(Subscription.ends_at)).where(Subscription.user_id == user_id)
    )
    return ends if ends and ends > now() else None


async def start_checkout(
    db: AsyncSession, provider: PaymentProvider, user: User, tariff: Tariff, return_url: str
) -> Payment:
    payment = Payment(
        id=uuid.uuid4(),
        user_id=user.id,
        purpose="subscription",
        tariff_code=tariff.code,
        amount=tariff.price,
        provider=provider.name,
    )
    db.add(payment)
    created = await provider.create(payment, f"Подписка Sourex: {tariff.title}", return_url)
    payment.provider_payment_id = created.provider_payment_id
    payment.confirmation_url = created.confirmation_url
    await db.commit()
    return payment


async def mark_succeeded(db: AsyncSession, payment_id: uuid.UUID) -> Subscription | None:
    """Платёж прошёл: продлеваем подписку. Повторный вызов ничего не меняет."""
    payment = await db.get(Payment, payment_id, with_for_update=True)
    if payment is None or payment.status == "succeeded":
        await db.rollback()
        return None
    payment.status = "succeeded"
    payment.paid_at = now()
    sub = None
    if payment.purpose == "subscription" and payment.tariff_code:
        tariff = await db.get(Tariff, payment.tariff_code)
        start = await active_until(db, payment.user_id) or now()
        sub = Subscription(
            user_id=payment.user_id,
            tariff_code=tariff.code,
            payment_id=payment.id,
            starts_at=start,
            ends_at=start + timedelta(hours=tariff.hours),
        )
        db.add(sub)
    await db.commit()
    return sub


async def grant(db: AsyncSession, user_id: uuid.UUID, tariff: Tariff) -> Subscription:
    """Выдать подписку без оплаты (из админки: подарок, компенсация)."""
    start = await active_until(db, user_id) or now()
    sub = Subscription(
        user_id=user_id,
        tariff_code=tariff.code,
        starts_at=start,
        ends_at=start + timedelta(hours=tariff.hours),
    )
    db.add(sub)
    await db.commit()
    return sub
