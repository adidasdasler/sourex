"""Кто видит цены. Подписка добавится в этап с тарифами."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User


async def can_see_prices(db: AsyncSession, user: User | None) -> bool:
    if user is None:
        return False
    return user.is_admin
