"""Кто видит цены: администраторы и пользователи с активной подпиской."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.service import active_until


async def can_see_prices(db: AsyncSession, user: User | None) -> bool:
    if user is None:
        return False
    if user.is_admin:
        return True
    if await active_until(db, user.id) is not None:
        return True
    from app.family.service import access_via_family

    return await access_via_family(db, user) is not None
