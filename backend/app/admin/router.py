"""API админки. Интерфейс админки будет во фронтенде (/admin)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.auth.deps import AdminUser
from app.auth.models import Session, User
from app.billing import service as billing
from app.billing.models import Payment, Subscription, Tariff
from app.core.deps import DbSession, RedisDep
from app.suppliers.registry import get_supplier

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    phone: str | None
    name: str | None
    is_admin: bool
    is_blocked: bool
    created_at: datetime
    active_until: datetime | None = None


class UserPatch(BaseModel):
    is_blocked: bool | None = None
    is_admin: bool | None = None


class GrantIn(BaseModel):
    tariff: str


class TariffPatch(BaseModel):
    price: int | None = Field(default=None, gt=0)
    is_active: bool | None = None
    badge: str | None = None


class PaymentOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    purpose: str
    tariff_code: str | None
    amount: int
    status: str
    provider: str
    created_at: datetime
    paid_at: datetime | None

    model_config = {"from_attributes": True}


async def _user_out(db, u: User) -> AdminUserOut:
    out = AdminUserOut.model_validate(u, from_attributes=True)
    out.active_until = await billing.active_until(db, u.id)
    return out


@router.get("/stats")
async def stats(_: AdminUser, db: DbSession, redis: RedisDep) -> dict:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    active_subs = await db.scalar(
        select(func.count(func.distinct(Subscription.user_id))).where(
            Subscription.starts_at <= now, Subscription.ends_at > now
        )
    )
    revenue_month = await db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "succeeded", Payment.paid_at >= month_start
        )
    )
    supplier = get_supplier().name
    requests_today = await redis.get(f"supplier:{supplier}:requests:{now:%Y%m%d}")
    return {
        "users": await db.scalar(select(func.count()).select_from(User)),
        "active_subscribers": active_subs,
        "revenue_month": int(revenue_month),
        "supplier": supplier,
        "supplier_requests_today": int(requests_today or 0),
    }


@router.get("/users")
async def users(
    _: AdminUser,
    db: DbSession,
    q: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
) -> list[AdminUserOut]:
    stmt = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(User.email.like(like), User.phone.like(like), User.name.ilike(like)))
    return [await _user_out(db, u) for u in await db.scalars(stmt)]


@router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID, body: UserPatch, admin: AdminUser, db: DbSession
) -> AdminUserOut:
    u = await db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Пользователь не найден")
    if u.id == admin.id and (body.is_blocked or body.is_admin is False):
        raise HTTPException(400, "Нельзя заблокировать себя или снять с себя права")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(u, k, v)
    if body.is_blocked:
        await db.execute(Session.__table__.delete().where(Session.user_id == u.id))
    await db.commit()
    return await _user_out(db, u)


@router.post("/users/{user_id}/grant")
async def grant(user_id: uuid.UUID, body: GrantIn, _: AdminUser, db: DbSession) -> AdminUserOut:
    """Выдать подписку бесплатно (подарок, компенсация)."""
    u = await db.get(User, user_id)
    tariff = await db.get(Tariff, body.tariff)
    if u is None or tariff is None:
        raise HTTPException(404, "Пользователь или тариф не найден")
    await billing.grant(db, u.id, tariff)
    return await _user_out(db, u)


@router.get("/payments")
async def payments(
    _: AdminUser,
    db: DbSession,
    status: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
) -> list[PaymentOut]:
    stmt = select(Payment).order_by(Payment.created_at.desc()).limit(limit).offset(offset)
    if status:
        stmt = stmt.where(Payment.status == status)
    return [PaymentOut.model_validate(p) for p in await db.scalars(stmt)]


@router.patch("/tariffs/{code}")
async def update_tariff(code: str, body: TariffPatch, _: AdminUser, db: DbSession) -> dict:
    t = await db.get(Tariff, code)
    if t is None:
        raise HTTPException(404, "Тариф не найден")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    await db.commit()
    return {"code": t.code, "price": t.price, "is_active": t.is_active, "badge": t.badge}
