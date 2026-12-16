"""Корпоративная подписка: компания платит за места, владелец вписывает почты
сотрудников, у них открываются оптовые цены."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select

from app.auth.deps import CurrentUser
from app.billing.providers import get_provider
from app.billing.service import create_payment
from app.core.config import get_settings
from app.core.deps import DbSession
from app.corporate import service
from app.corporate.models import CorporateAccount, CorporateOrder, CorporateSeat

router = APIRouter(prefix="/corporate", tags=["corporate"])

MONTHS = (1, 3, 6, 12)


class QuoteOut(BaseModel):
    seat_price: int
    seats: int
    months: int
    amount: int


@router.get("/quote")
async def quote(seats: int, months: int) -> QuoteOut:
    if months not in MONTHS or not 2 <= seats <= 500:
        raise HTTPException(422, "От 2 до 500 мест, срок 1, 3, 6 или 12 месяцев")
    p = get_settings().corporate_seat_price
    return QuoteOut(
        seat_price=p, seats=seats, months=months, amount=service.price(seats, months, p)
    )


class BuyIn(BaseModel):
    company: str = Field(min_length=2, max_length=200)
    inn: str | None = Field(default=None, pattern=r"^\d{10}(\d{2})?$")
    seats: int = Field(ge=2, le=500)
    months: int
    return_url: str = "/corporate"


@router.post("", status_code=201)
async def buy(body: BuyIn, user: CurrentUser, db: DbSession) -> dict:
    if body.months not in MONTHS:
        raise HTTPException(422, "Срок 1, 3, 6 или 12 месяцев")
    acc = await db.scalar(select(CorporateAccount).where(CorporateAccount.owner_id == user.id))
    if acc is None:
        acc = CorporateAccount(owner_id=user.id, company=body.company, inn=body.inn)
        db.add(acc)
    else:
        acc.company, acc.inn = body.company, body.inn
    await db.flush()
    amount = service.price(body.seats, body.months, get_settings().corporate_seat_price)
    payment = await create_payment(
        db,
        get_provider(),
        user_id=user.id,
        purpose="corporate",
        amount=amount,
        description=f"Sourex для компании: {body.seats} мест на {body.months} мес.",
        return_url=body.return_url,
    )
    db.add(
        CorporateOrder(
            payment_id=payment.id, account_id=acc.id, seats=body.seats, months=body.months
        )
    )
    await db.commit()
    return {"amount": amount, "payment_url": payment.confirmation_url}


class AccountOut(BaseModel):
    company: str
    inn: str | None
    seats: int
    ends_at: datetime | None
    active: bool
    emails: list[str]


async def _out(db, acc: CorporateAccount) -> AccountOut:
    emails = list(
        await db.scalars(
            select(CorporateSeat.email)
            .where(CorporateSeat.account_id == acc.id)
            .order_by(CorporateSeat.created_at)
        )
    )
    from app.billing.service import now

    return AccountOut(
        company=acc.company,
        inn=acc.inn,
        seats=acc.seats,
        ends_at=acc.ends_at,
        active=bool(acc.ends_at and acc.ends_at > now()),
        emails=emails,
    )


async def _mine(db, user) -> CorporateAccount:
    acc = await db.scalar(select(CorporateAccount).where(CorporateAccount.owner_id == user.id))
    if acc is None:
        raise HTTPException(404, "Корпоративного доступа нет")
    return acc


@router.get("/me")
async def me(user: CurrentUser, db: DbSession) -> AccountOut:
    return await _out(db, await _mine(db, user))


class SeatsIn(BaseModel):
    emails: list[EmailStr]


@router.put("/seats")
async def set_seats(body: SeatsIn, user: CurrentUser, db: DbSession) -> AccountOut:
    acc = await _mine(db, user)
    emails = list(dict.fromkeys(e.lower() for e in body.emails))
    if len(emails) > acc.seats:
        raise HTTPException(409, f"Оплачено мест: {acc.seats}, а почт {len(emails)}")
    await db.execute(delete(CorporateSeat).where(CorporateSeat.account_id == acc.id))
    for e in emails:
        db.add(CorporateSeat(account_id=acc.id, email=e))
    await db.commit()
    return await _out(db, acc)
