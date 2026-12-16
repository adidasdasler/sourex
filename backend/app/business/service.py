import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.models import Subscription, Tariff
from app.billing.service import current_freeze

MAX_VEHICLES_BUSINESS = 500


async def has_business(db: AsyncSession, user: User | None) -> bool:
    """Бизнес-возможности: действующая подписка на бизнес-тарифе (или администратор)."""
    if user is None:
        return False
    if user.is_admin:
        return True
    if await current_freeze(db, user.id):
        return False
    t = datetime.now(UTC)
    found = await db.scalar(
        select(Subscription.id)
        .join(Tariff, Tariff.code == Subscription.tariff_code)
        .where(
            Subscription.user_id == user.id,
            Subscription.starts_at <= t,
            Subscription.ends_at > t,
            Tariff.kind == "business",
        )
        .limit(1)
    )
    return found is not None


async def client_belongs(db: AsyncSession, owner_id: uuid.UUID, client_id: uuid.UUID) -> bool:
    from app.business.models import Client

    c = await db.get(Client, client_id)
    return c is not None and c.owner_id == owner_id


def with_markup(price: int, markup_percent: int) -> int:
    """Цена для клиента сервиса: округляем вверх до 10 ₽."""
    v = price * (100 + markup_percent) / 100
    return int(-(-v // 10) * 10)
