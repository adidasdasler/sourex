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
from app.orders import service as orders_service
from app.orders.models import Order
from app.orders.schemas import AdminOrderOut, order_out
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

    async def paid_sum(purpose: str) -> int:
        total = await db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == "succeeded",
                Payment.paid_at >= month_start,
                Payment.purpose == purpose,
            )
        )
        return int(total)

    revenue_month = await paid_sum("subscription")
    orders_month = await paid_sum("order")
    supplier = get_supplier().name
    requests_today = await redis.get(f"supplier:{supplier}:requests:{now:%Y%m%d}")
    to_review = await db.scalar(
        select(func.count())
        .select_from(Order)
        .where(Order.status.in_(["review", "supplier_error", "refund_pending"]))
    )
    return {
        "users": await db.scalar(select(func.count()).select_from(User)),
        "orders_need_attention": to_review,
        "active_subscribers": active_subs,
        "revenue_month": revenue_month,  # подписки
        "orders_turnover_month": orders_month,  # оплаченные заказы (оборот, не доход)
        "supplier": supplier,
        "supplier_requests_today": int(requests_today or 0),
    }


@router.get("/analytics")
async def analytics_view(_: AdminUser, db: DbSession, months: int = Query(6, ge=1, le=24)) -> dict:
    """Выручка, приток и отток подписчиков, заказы, топ деталей, экономия клиентов."""
    from app.admin.analytics import analytics

    return await analytics(db, months)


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


# ---------- заказы ----------


class RejectIn(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class StatusIn(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=500)


async def _admin_order(db, order_id: uuid.UUID) -> Order:
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Заказ не найден")
    return order


async def _admin_order_out(db, order: Order) -> AdminOrderOut:
    email = await db.scalar(select(User.email).where(User.id == order.user_id))
    return order_out(order, AdminOrderOut, user_email=email)


@router.get("/orders")
async def orders(
    _: AdminUser,
    db: DbSession,
    status: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
) -> list[AdminOrderOut]:
    stmt = select(Order).order_by(Order.created_at.desc()).limit(limit).offset(offset)
    if status:
        stmt = stmt.where(Order.status.in_(status.split(",")))
    return [await _admin_order_out(db, o) for o in await db.scalars(stmt)]


@router.get("/orders/{order_id}")
async def order(order_id: uuid.UUID, _: AdminUser, db: DbSession) -> AdminOrderOut:
    return await _admin_order_out(db, await _admin_order(db, order_id))


async def _order_action(db, order_id, fn) -> AdminOrderOut:
    order = await _admin_order(db, order_id)
    try:
        await fn(order)
    except orders_service.OrderError as e:
        raise HTTPException(400, e.message) from e
    return await _admin_order_out(db, order)


@router.post("/orders/{order_id}/approve")
async def approve_order(order_id: uuid.UUID, _: AdminUser, db: DbSession) -> AdminOrderOut:
    """Одобрить заказ с проверки (или повторить после ошибки) и отправить поставщику."""
    return await _order_action(db, order_id, lambda o: orders_service.approve(db, o))


@router.post("/orders/{order_id}/reject")
async def reject_order(
    order_id: uuid.UUID, body: RejectIn, _: AdminUser, db: DbSession
) -> AdminOrderOut:
    """Отклонить заказ: деньги нужно вернуть клиенту (пока вручную)."""
    return await _order_action(db, order_id, lambda o: orders_service.reject(db, o, body.reason))


class HandoverIn(BaseModel):
    code: str = Field(min_length=4, max_length=8)


@router.post("/orders/{order_id}/handover")
async def order_handover(
    order_id: uuid.UUID, body: HandoverIn, _: AdminUser, db: DbSession
) -> AdminOrderOut:
    """Подтвердить получение кодом клиента или по QR: заказ становится «Выполнен»."""
    return await _order_action(
        db, order_id, lambda o: orders_service.confirm_handover(db, o, body.code, "сотрудник")
    )


@router.post("/orders/{order_id}/status")
async def order_status(
    order_id: uuid.UUID, body: StatusIn, _: AdminUser, db: DbSession
) -> AdminOrderOut:
    return await _order_action(
        db, order_id, lambda o: orders_service.set_status(db, o, body.status, body.note)
    )
