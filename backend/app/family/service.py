import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.billing.models import Subscription, Tariff
from app.billing.service import active_until, now
from app.family.models import FamilyMember


async def family_slots(db: AsyncSession, owner_id: uuid.UUID) -> int:
    """Сколько мест для родственников даёт подписка владельца: текущая или уже
    оплаченная наперёд (купил семейный тариф, пока шёл обычный)."""
    if await active_until(db, owner_id) is None:
        return 0
    t = now()
    slots = await db.scalar(
        select(Tariff.family_slots)
        .join(Subscription, Subscription.tariff_code == Tariff.code)
        .where(Subscription.user_id == owner_id, Subscription.ends_at > t)
        .order_by(Tariff.family_slots.desc())
        .limit(1)
    )
    return slots or 0


async def access_via_family(db: AsyncSession, user: User) -> User | None:
    """Владелец семейной подписки, через которого у пользователя есть доступ."""
    owners = await db.scalars(
        select(FamilyMember.owner_id).where(FamilyMember.email == user.email.lower())
    )
    for owner_id in owners:
        if owner_id == user.id:
            continue
        if await family_slots(db, owner_id) > 0:
            return await db.get(User, owner_id)
    return None
