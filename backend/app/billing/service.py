import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.models import Payment, Subscription, SubscriptionFreeze, Tariff
from app.billing.providers import PaymentProvider
from app.core.config import get_settings


def now() -> datetime:
    return datetime.now(UTC)


class FreezeError(Exception):
    pass


async def paid_until(db: AsyncSession, user_id: uuid.UUID) -> datetime | None:
    """Конец последней оплаченной подписки (без учёта того, заморожена ли она)."""
    await settle_freezes(db, user_id)
    return await db.scalar(
        select(func.max(Subscription.ends_at)).where(Subscription.user_id == user_id)
    )


async def current_freeze(db: AsyncSession, user_id: uuid.UUID) -> SubscriptionFreeze | None:
    t = now()
    return await db.scalar(
        select(SubscriptionFreeze).where(
            SubscriptionFreeze.user_id == user_id,
            SubscriptionFreeze.applied.is_(False),
            SubscriptionFreeze.starts_at <= t,
            SubscriptionFreeze.planned_end > t,
        )
    )


async def active_until(db: AsyncSession, user_id: uuid.UUID) -> datetime | None:
    """До какого момента у пользователя открыт доступ (None — не оплачен или заморожен)."""
    ends = await paid_until(db, user_id)
    if not ends or ends <= now():
        return None
    if await current_freeze(db, user_id):
        return None
    return ends


async def access_until(db: AsyncSession, user: User) -> datetime | None:
    """Доступ к ценам: своя подписка или место в корпоративной."""
    from app.corporate.service import seat_until

    own = await active_until(db, user.id)
    corp = await seat_until(db, user)
    return max((d for d in (own, corp) if d), default=None)


async def settle_freezes(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Закрыть закончившиеся заморозки: сдвинуть подписки на их длительность."""
    t = now()
    rows = list(
        await db.scalars(
            select(SubscriptionFreeze).where(
                SubscriptionFreeze.user_id == user_id,
                SubscriptionFreeze.applied.is_(False),
                (SubscriptionFreeze.planned_end <= t) | SubscriptionFreeze.ended_at.is_not(None),
            )
        )
    )
    for f in rows:
        end = min(f.ended_at or f.planned_end, f.planned_end)
        shift = max(end - f.starts_at, timedelta(0))
        await db.execute(
            update(Subscription)
            .where(Subscription.user_id == user_id, Subscription.ends_at > f.starts_at)
            .values(ends_at=Subscription.ends_at + shift)
        )
        f.applied = True
        f.ended_at = end
    if rows:
        await db.commit()


async def freeze(db: AsyncSession, user: User, days: int) -> SubscriptionFreeze:
    s = get_settings()
    if not s.freeze_min_days <= days <= s.freeze_max_days:
        raise FreezeError(
            f"Заморозить можно на срок от {s.freeze_min_days} до {s.freeze_max_days} дней"
        )
    if await current_freeze(db, user.id):
        raise FreezeError("Подписка уже заморожена")
    until = await active_until(db, user.id)
    if until is None:
        raise FreezeError("Нет активной подписки")
    last = await db.scalar(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.ends_at.desc())
        .limit(1)
    )
    tariff = await db.get(Tariff, last.tariff_code)
    if tariff and tariff.hours < 720:
        raise FreezeError("Заморозка доступна на подписке от месяца")
    year_ago = now() - timedelta(days=365)
    used = timedelta(0)
    for f in await db.scalars(
        select(SubscriptionFreeze).where(
            SubscriptionFreeze.user_id == user.id, SubscriptionFreeze.starts_at > year_ago
        )
    ):
        used += (f.ended_at or f.planned_end) - f.starts_at
    left = s.freeze_days_per_year - used.days
    if days > left:
        raise FreezeError(
            f"За год можно заморозить не больше {s.freeze_days_per_year} дней, "
            f"осталось {max(left, 0)}"
        )
    f = SubscriptionFreeze(
        user_id=user.id, starts_at=now(), planned_end=now() + timedelta(days=days)
    )
    db.add(f)
    await db.commit()
    return f


async def unfreeze(db: AsyncSession, user: User) -> None:
    f = await current_freeze(db, user.id)
    if f is None:
        raise FreezeError("Подписка не заморожена")
    f.ended_at = now()
    await db.flush()
    await settle_freezes(db, user.id)


async def create_payment(
    db: AsyncSession,
    provider: PaymentProvider,
    *,
    user_id: uuid.UUID,
    purpose: str,
    amount: int,
    description: str,
    return_url: str,
    tariff_code: str | None = None,
    order_id: uuid.UUID | None = None,
) -> Payment:
    payment = Payment(
        id=uuid.uuid4(),
        user_id=user_id,
        purpose=purpose,
        tariff_code=tariff_code,
        order_id=order_id,
        amount=amount,
        provider=provider.name,
    )
    db.add(payment)
    await db.flush()
    created = await provider.create(payment, description, return_url)
    payment.provider_payment_id = created.provider_payment_id
    payment.confirmation_url = created.confirmation_url
    await db.commit()
    return payment


async def start_checkout(
    db: AsyncSession,
    provider: PaymentProvider,
    user: User,
    tariff: Tariff,
    return_url: str,
    amount: int | None = None,
) -> Payment:
    return await create_payment(
        db,
        provider,
        user_id=user.id,
        purpose="subscription",
        amount=tariff.price if amount is None else amount,
        description=f"Подписка Sourex: {tariff.title}",
        return_url=return_url,
        tariff_code=tariff.code,
    )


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
        start = max(await paid_until(db, payment.user_id) or now(), now())
        sub = Subscription(
            user_id=payment.user_id,
            tariff_code=tariff.code,
            payment_id=payment.id,
            starts_at=start,
            ends_at=start + timedelta(hours=tariff.hours),
        )
        db.add(sub)
        from app.affiliates.service import on_subscription_paid

        await on_subscription_paid(db, payment)
    await db.commit()
    from app.fiscal.service import on_payment as fiscal_on_payment

    await fiscal_on_payment(db, payment)
    if payment.purpose == "order" and payment.order_id:
        from app.orders.service import on_paid  # избегаем циклического импорта

        await on_paid(db, payment.order_id)
    if payment.purpose == "gift":
        from app.gifts.router import on_paid as gift_paid

        await gift_paid(db, payment.id)
    if payment.purpose == "corporate":
        from app.corporate.service import on_paid as corporate_paid

        await corporate_paid(db, payment.id)
    if payment.purpose == "selection":
        from app.selection.router import on_paid as selection_paid

        await selection_paid(db, payment.id)
    return sub


async def grant(db: AsyncSession, user_id: uuid.UUID, tariff: Tariff) -> Subscription:
    """Выдать подписку без оплаты (из админки: подарок, компенсация)."""
    start = max(await paid_until(db, user_id) or now(), now())
    sub = Subscription(
        user_id=user_id,
        tariff_code=tariff.code,
        starts_at=start,
        ends_at=start + timedelta(hours=tariff.hours),
    )
    db.add(sub)
    await db.commit()
    return sub
