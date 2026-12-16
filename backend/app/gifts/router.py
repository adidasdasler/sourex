"""Подарочная подписка: сертификат с кодом на 1–12 месяцев."""

import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser
from app.billing.models import Tariff
from app.billing.providers import get_provider
from app.billing.service import create_payment, grant
from app.core.deps import DbSession
from app.gifts.models import GiftCertificate
from app.notifications.mailer import get_mailer

router = APIRouter(prefix="/gifts", tags=["gifts"])

GIFT_TARIFFS = ("1m", "3m", "6m", "12m")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без похожих 0/O, 1/I


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


class GiftIn(BaseModel):
    tariff: str
    recipient_name: str | None = Field(default=None, max_length=120)
    recipient_email: EmailStr | None = None  # пришлём письмо с кодом
    message: str | None = Field(default=None, max_length=500)
    return_url: str = "/gift?paid=1"


class GiftOut(BaseModel):
    id: str
    code: str | None  # видно после оплаты
    tariff: str
    tariff_title: str
    price: int
    status: str
    recipient_name: str | None
    recipient_email: str | None
    message: str | None
    created_at: datetime
    redeemed_at: datetime | None
    payment_url: str | None = None


async def _out(db, g: GiftCertificate, url: str | None = None) -> GiftOut:
    t = await db.get(Tariff, g.tariff_code)
    return GiftOut(
        id=str(g.id),
        code=g.code if g.status != "pending" else None,
        tariff=t.code,
        tariff_title=t.title,
        price=t.price,
        status=g.status,
        recipient_name=g.recipient_name,
        recipient_email=g.recipient_email,
        message=g.message,
        created_at=g.created_at,
        redeemed_at=g.redeemed_at,
        payment_url=url,
    )


@router.get("/tariffs")
async def gift_tariffs(db: DbSession) -> list[dict]:
    rows = await db.scalars(
        select(Tariff).where(Tariff.code.in_(GIFT_TARIFFS)).order_by(Tariff.sort)
    )
    return [{"code": t.code, "title": t.title, "price": t.price} for t in rows]


@router.post("", status_code=201)
async def buy(body: GiftIn, user: CurrentUser, db: DbSession) -> GiftOut:
    if body.tariff not in GIFT_TARIFFS:
        raise HTTPException(422, "Такой сертификат не продаём")
    t = await db.get(Tariff, body.tariff)
    g = GiftCertificate(
        code=new_code(),
        tariff_code=t.code,
        buyer_id=user.id,
        recipient_name=body.recipient_name,
        recipient_email=str(body.recipient_email).lower() if body.recipient_email else None,
        message=body.message,
    )
    db.add(g)
    await db.commit()
    p = await create_payment(
        db,
        get_provider(),
        user_id=user.id,
        purpose="gift",
        amount=t.price,
        description=f"Подарочный сертификат Sourex: {t.title}",
        return_url=body.return_url,
        tariff_code=None,
    )
    g.payment_id = p.id
    await db.commit()
    return await _out(db, g, p.confirmation_url)


async def on_paid(db: AsyncSession, payment_id) -> None:
    g = await db.scalar(select(GiftCertificate).where(GiftCertificate.payment_id == payment_id))
    if g is None or g.status != "pending":
        return
    g.status = "paid"
    await db.commit()
    t = await db.get(Tariff, g.tariff_code)
    if g.recipient_email:
        hello = f"{g.recipient_name}, в" if g.recipient_name else "В"
        note = f"\n\n«{g.message}»" if g.message else ""
        await get_mailer().send(
            g.recipient_email,
            "Вам подарили подписку Sourex",
            f"{hello}ам подарили подписку Sourex «{t.title}»: оптовые цены на автозапчасти."
            f"{note}\n\nКод: {g.code}\nАктивировать: https://sourex.ru/gift?code={g.code}",
        )


@router.get("/mine")
async def mine(user: CurrentUser, db: DbSession) -> list[GiftOut]:
    rows = await db.scalars(
        select(GiftCertificate)
        .where(GiftCertificate.buyer_id == user.id, GiftCertificate.status != "pending")
        .order_by(GiftCertificate.created_at.desc())
    )
    return [await _out(db, g) for g in rows]


class RedeemIn(BaseModel):
    code: str = Field(min_length=8, max_length=20)


@router.post("/redeem")
async def redeem(body: RedeemIn, user: CurrentUser, db: DbSession) -> dict:
    code = body.code.strip().upper().replace(" ", "")
    if "-" not in code and len(code) == 12:
        code = f"{code[:4]}-{code[4:8]}-{code[8:]}"
    g = await db.scalar(
        select(GiftCertificate).where(GiftCertificate.code == code).with_for_update()
    )
    if g is None or g.status == "pending":
        raise HTTPException(404, "Сертификат не найден. Проверьте код")
    if g.status == "redeemed":
        raise HTTPException(409, "Этот сертификат уже активирован")
    t = await db.get(Tariff, g.tariff_code)
    g.status = "redeemed"
    g.redeemed_by = user.id
    g.redeemed_at = datetime.now(UTC)
    sub = await grant(db, user.id, t)  # коммитит
    return {"tariff": t.title, "ends_at": sub.ends_at.isoformat()}
