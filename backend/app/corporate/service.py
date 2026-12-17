from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.corporate.models import CorporateAccount, CorporateOrder, CorporateSeat


def price(seats: int, months: int, seat_price: int) -> int:
    """Скидка за срок: 6 мес. −10 %, 12 мес. −20 %."""
    k = 0.8 if months >= 12 else 0.9 if months >= 6 else 1.0
    return round(seats * months * seat_price * k)


async def seat_until(db: AsyncSession, user: User) -> datetime | None:
    """Доступ по месту в компании: до какого момента."""
    ends = await db.scalar(
        select(CorporateAccount.ends_at)
        .join(CorporateSeat, CorporateSeat.account_id == CorporateAccount.id)
        .where(
            CorporateSeat.email == user.email.lower(),
            CorporateAccount.ends_at > datetime.now(UTC),
        )
        .order_by(CorporateAccount.ends_at.desc())
        .limit(1)
    )
    return ends


async def on_paid(db: AsyncSession, payment_id) -> None:
    co = await db.get(CorporateOrder, payment_id)
    if co is None:
        return
    acc = await db.get(CorporateAccount, co.account_id)
    now = datetime.now(UTC)
    if acc.ends_at and acc.ends_at > now:
        # продление: места можно только добавить, срок продолжается
        acc.seats = max(acc.seats, co.seats)
        acc.ends_at = acc.ends_at + timedelta(days=round(co.months * 30.4))
    else:
        acc.seats = co.seats
        acc.ends_at = now + timedelta(days=round(co.months * 30.4))
    await db.commit()
