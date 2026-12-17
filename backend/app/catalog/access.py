"""Кто видит цены: администраторы и пользователи с активной подпиской."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.service import access_until


async def can_see_prices(db: AsyncSession, user: User | None) -> bool:
    if user is None:
        return False
    if user.is_admin:
        return True
    return await access_until(db, user) is not None
