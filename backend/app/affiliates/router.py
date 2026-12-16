"""Партнёрская программа для блогеров и автоклубов."""

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.affiliates.models import Affiliate, AffiliateEarning, Referral
from app.affiliates.service import find
from app.auth.deps import AdminUser, CurrentUser
from app.auth.models import User
from app.core.deps import DbSession

router = APIRouter(tags=["affiliates"])


@router.get("/promo/{code}")
async def promo(code: str, db: DbSession) -> dict:
    a = await find(db, code)
    if a is None:
        raise HTTPException(404, "Промокод не найден")
    return {"code": a.code, "name": a.name, "discount_percent": a.discount_percent}


class Stats(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    link: str
    percent: int
    discount_percent: int
    is_active: bool
    referrals: int
    paying: int
    earned: int
    unpaid: int
    email: str | None = None


async def _stats(db, a: Affiliate) -> Stats:
    refs = await db.scalar(
        select(func.count()).select_from(Referral).where(Referral.affiliate_id == a.id)
    )
    rows = list(
        await db.scalars(select(AffiliateEarning).where(AffiliateEarning.affiliate_id == a.id))
    )
    from app.billing.models import Payment

    paying = (
        await db.scalar(
            select(func.count(func.distinct(Payment.user_id))).where(
                Payment.id.in_([r.payment_id for r in rows])
            )
        )
        if rows
        else 0
    )
    u = await db.get(User, a.user_id)
    return Stats(
        id=a.id,
        name=a.name,
        code=a.code,
        link=f"https://sourex.ru/?ref={a.code}",
        percent=a.percent,
        discount_percent=a.discount_percent,
        is_active=a.is_active,
        referrals=refs,
        paying=paying,
        earned=sum(r.amount for r in rows),
        unpaid=sum(r.amount for r in rows if not r.paid_out),
        email=u.email if u else None,
    )


@router.get("/affiliate/me")
async def me(user: CurrentUser, db: DbSession) -> Stats | None:
    a = await db.scalar(select(Affiliate).where(Affiliate.user_id == user.id))
    return await _stats(db, a) if a else None


class AffiliateIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    percent: int = Field(default=20, ge=0, le=90)
    discount_percent: int = Field(default=10, ge=0, le=50)


@router.get("/admin/affiliates")
async def admin_list(_: AdminUser, db: DbSession) -> list[Stats]:
    rows = await db.scalars(select(Affiliate).order_by(Affiliate.created_at))
    return [await _stats(db, a) for a in rows]


@router.post("/admin/affiliates", status_code=201)
async def admin_add(body: AffiliateIn, _: AdminUser, db: DbSession) -> Stats:
    email = str(body.email).lower()
    user = await db.scalar(select(User).where(User.email == email))
    if user is None:  # партнёр ещё не заходил: заводим аккаунт, войдёт по коду на почту
        user = User(email=email, name=body.name)
        db.add(user)
        await db.flush()
    code = body.code.upper()
    if await db.scalar(select(Affiliate.id).where(Affiliate.code == code)):
        raise HTTPException(409, "Такой промокод уже есть")
    if await db.scalar(select(Affiliate.id).where(Affiliate.user_id == user.id)):
        raise HTTPException(409, "Этот человек уже партнёр")
    a = Affiliate(
        user_id=user.id,
        name=body.name,
        code=code,
        percent=body.percent,
        discount_percent=body.discount_percent,
    )
    db.add(a)
    await db.commit()
    return await _stats(db, a)


@router.post("/admin/affiliates/{affiliate_id}/payout")
async def payout(affiliate_id: uuid.UUID, _: AdminUser, db: DbSession) -> Stats:
    """Отметить, что начисленное выплачено."""
    a = await db.get(Affiliate, affiliate_id)
    if a is None:
        raise HTTPException(404, "Партнёр не найден")
    for e in await db.scalars(
        select(AffiliateEarning).where(
            AffiliateEarning.affiliate_id == a.id, AffiliateEarning.paid_out.is_(False)
        )
    ):
        e.paid_out = True
    await db.commit()
    return await _stats(db, a)
