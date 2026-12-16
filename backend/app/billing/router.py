import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.billing import service
from app.billing.models import Payment, Tariff
from app.billing.providers import get_provider
from app.core.config import get_settings
from app.core.deps import DbSession

router = APIRouter(tags=["billing"])


class TariffOut(BaseModel):
    code: str
    title: str
    hours: int
    price: int
    badge: str | None
    kind: str = "personal"

    model_config = {"from_attributes": True}


class CheckoutIn(BaseModel):
    tariff: str
    promo_code: str | None = None  # промокод партнёра: скидка на первую оплату
    return_url: str = "/cabinet/subscription"


class CheckoutOut(BaseModel):
    payment_id: uuid.UUID
    amount: int
    confirmation_url: str


class SubscriptionStatus(BaseModel):
    active: bool
    active_until: datetime | None
    frozen_until: datetime | None = None
    paid_until: datetime | None = None


class FreezeIn(BaseModel):
    days: int


@router.get("/tariffs")
async def tariffs(db: DbSession) -> list[TariffOut]:
    rows = await db.scalars(select(Tariff).where(Tariff.is_active).order_by(Tariff.sort))
    return [TariffOut.model_validate(t) for t in rows]


@router.post("/subscriptions/checkout")
async def checkout(body: CheckoutIn, user: CurrentUser, db: DbSession) -> CheckoutOut:
    tariff = await db.get(Tariff, body.tariff)
    if tariff is None or not tariff.is_active:
        raise HTTPException(404, "Тариф не найден")
    from app.affiliates.service import apply_promo

    price = await apply_promo(db, user, body.promo_code, tariff.price)
    p = await service.start_checkout(
        db, get_provider(), user, tariff, body.return_url, amount=price
    )
    return CheckoutOut(payment_id=p.id, amount=p.amount, confirmation_url=p.confirmation_url)


@router.get("/subscriptions/me")
async def my_subscription(user: CurrentUser, db: DbSession) -> SubscriptionStatus:
    return await _status(db, user)


async def _status(db, user) -> SubscriptionStatus:
    until = await service.active_until(db, user.id)
    f = await service.current_freeze(db, user.id)
    return SubscriptionStatus(
        active=until is not None,
        active_until=until,
        frozen_until=f.planned_end if f else None,
        paid_until=await service.paid_until(db, user.id),
    )


@router.post("/subscriptions/freeze")
async def freeze(body: FreezeIn, user: CurrentUser, db: DbSession) -> SubscriptionStatus:
    """Поставить подписку на паузу: оплаченные дни сохраняются."""
    try:
        await service.freeze(db, user, body.days)
    except service.FreezeError as e:
        raise HTTPException(400, str(e)) from e
    return await _status(db, user)


@router.post("/subscriptions/unfreeze")
async def unfreeze(user: CurrentUser, db: DbSession) -> SubscriptionStatus:
    try:
        await service.unfreeze(db, user)
    except service.FreezeError as e:
        raise HTTPException(400, str(e)) from e
    return await _status(db, user)


@router.post("/payments/fake/{payment_id}/succeed", status_code=204)
async def fake_succeed(payment_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Только для разработки: имитирует успешную оплату."""
    if get_settings().env not in ("dev", "test"):
        raise HTTPException(404)
    payment = await db.get(Payment, payment_id)
    if payment is None or payment.user_id != user.id or payment.provider != "fake":
        raise HTTPException(404)
    await service.mark_succeeded(db, payment_id)
