from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.affiliates.models import Affiliate, AffiliateEarning, Referral
from app.auth.models import User
from app.billing.models import Payment

REFERRAL_MONTHS = 12


async def find(db: AsyncSession, code: str | None) -> Affiliate | None:
    if not code:
        return None
    a = await db.scalar(select(Affiliate).where(Affiliate.code == code.strip().upper()))
    return a if a and a.is_active else None


async def is_first_purchase(db: AsyncSession, user: User) -> bool:
    paid = await db.scalar(
        select(func.count())
        .select_from(Payment)
        .where(
            Payment.user_id == user.id,
            Payment.purpose == "subscription",
            Payment.status == "succeeded",
        )
    )
    return not paid


async def apply_promo(db: AsyncSession, user: User, code: str | None, price: int) -> int:
    """Промокод партнёра: запоминаем, кто привёл, и даём скидку на первую оплату."""
    a = await find(db, code)
    if a is None or a.user_id == user.id:
        return price
    if await db.get(Referral, user.id) is None and await is_first_purchase(db, user):
        db.add(Referral(user_id=user.id, affiliate_id=a.id))
        await db.flush()
    ref = await db.get(Referral, user.id)
    if ref and ref.affiliate_id == a.id and await is_first_purchase(db, user):
        return round(price * (100 - a.discount_percent) / 100)
    return price


async def on_subscription_paid(db: AsyncSession, payment: Payment) -> None:
    ref = await db.get(Referral, payment.user_id)
    if ref is None:
        return
    if ref.created_at < datetime.now(UTC) - timedelta(days=30 * REFERRAL_MONTHS):
        return
    a = await db.get(Affiliate, ref.affiliate_id)
    if a is None or not a.is_active:
        return
    if await db.scalar(
        select(AffiliateEarning.id).where(AffiliateEarning.payment_id == payment.id)
    ):
        return
    db.add(
        AffiliateEarning(
            affiliate_id=a.id, payment_id=payment.id, amount=round(payment.amount * a.percent / 100)
        )
    )
