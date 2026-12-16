"""Партнёры: запись на установку деталей, ремонт, шиномонтаж и хранение шин."""

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import AdminUser, CurrentUser
from app.auth.models import User
from app.core.config import get_settings
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.notifications.mailer import get_mailer
from app.notifications.service import notify
from app.orders.models import Order
from app.partners.models import (
    BOOKING_KINDS,
    BOOKING_STATUSES,
    PARTNER_KINDS,
    Booking,
    Partner,
)

router = APIRouter(tags=["partners"])


class PartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: str = Field(pattern="^(service|tires)$")
    city: str = Field(min_length=2, max_length=64)
    address: str = Field(min_length=3, max_length=200)
    phone: str | None = Field(default=None, max_length=20)
    hours: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    commission_percent: int = Field(default=10, ge=0, le=100)
    is_active: bool = True


class PartnerOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    city: str
    address: str
    phone: str | None
    hours: str | None
    note: str | None

    model_config = {"from_attributes": True}


class AdminPartnerOut(PartnerOut):
    commission_percent: int
    is_active: bool


@router.get("/partners")
async def partners(db: DbSession, kind: str | None = None, city: str | None = None) -> dict:
    q = select(Partner).where(Partner.is_active.is_(True))
    if kind:
        q = q.where(Partner.kind == kind)
    if city:
        q = q.where(Partner.city == city)
    rows = await db.scalars(q.order_by(Partner.city, Partner.name))
    return {
        "partners": [PartnerOut.model_validate(p) for p in rows],
        "kinds": PARTNER_KINDS,
        "booking_kinds": {
            k: {"partner_kind": pk, "title": t} for k, (pk, t) in BOOKING_KINDS.items()
        },
    }


class BookingIn(BaseModel):
    partner_id: uuid.UUID
    kind: str
    desired_date: date
    phone: str = Field(pattern=r"^\+7\d{10}$")
    vehicle_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None
    comment: str | None = Field(default=None, max_length=500)


class BookingOut(BaseModel):
    id: uuid.UUID
    number: int
    kind: str
    kind_title: str
    partner: PartnerOut
    desired_date: date
    phone: str
    comment: str | None
    status: str
    status_title: str
    partner_note: str | None
    order_number: int | None = None
    car: str | None = None
    created_at: datetime
    # только в админке
    user_email: str | None = None
    job_price: int | None = None
    commission: int | None = None


async def _out(db, b: Booking, admin: bool = False) -> BookingOut:
    p = await db.get(Partner, b.partner_id)
    order = await db.get(Order, b.order_id) if b.order_id else None
    v = await db.get(Vehicle, b.vehicle_id) if b.vehicle_id else None
    extra = {}
    if admin:
        u = await db.get(User, b.user_id)
        extra = {
            "user_email": u.email if u else None,
            "job_price": b.job_price,
            "commission": round(b.job_price * p.commission_percent / 100) if b.job_price else None,
        }
    return BookingOut(
        id=b.id,
        number=b.number,
        kind=b.kind,
        kind_title=BOOKING_KINDS[b.kind][1],
        partner=PartnerOut.model_validate(p),
        desired_date=b.desired_date,
        phone=b.phone,
        comment=b.comment,
        status=b.status,
        status_title=BOOKING_STATUSES[b.status],
        partner_note=b.partner_note,
        order_number=order.number if order else None,
        car=(v.title or " ".join(str(x) for x in [v.make, v.model, v.year] if x)) if v else None,
        created_at=b.created_at,
        **extra,
    )


@router.post("/bookings", status_code=201)
async def book(body: BookingIn, user: CurrentUser, db: DbSession) -> BookingOut:
    p = await db.get(Partner, body.partner_id)
    if p is None or not p.is_active:
        raise HTTPException(404, "Партнёр не найден")
    if body.kind not in BOOKING_KINDS or BOOKING_KINDS[body.kind][0] != p.kind:
        raise HTTPException(422, "Этот партнёр такое не делает")
    today = datetime.now(UTC).date()
    if not (today <= body.desired_date <= today + timedelta(days=60)):
        raise HTTPException(422, "Выберите дату в ближайшие 60 дней")
    for model, oid, what in [(Vehicle, body.vehicle_id, "Машина"), (Order, body.order_id, "Заказ")]:
        if oid is not None:
            obj = await db.get(model, oid)
            if obj is None or obj.user_id != user.id:
                raise HTTPException(404, f"{what} не найден(а)")
    b = Booking(user_id=user.id, **body.model_dump())
    db.add(b)
    await db.commit()
    out = await _out(db, b)
    text = (
        f"Заявка №{b.number}: {out.kind_title}\nПартнёр: {p.name}, {p.city}, {p.address}\n"
        f"Дата: {b.desired_date:%d.%m.%Y}\nКлиент: {user.email}, {b.phone}\n"
        f"Машина: {out.car or '—'}\nЗаказ: {out.order_number or '—'}\n"
        f"Комментарий: {b.comment or '—'}"
    )
    for email in get_settings().admin_emails:
        await get_mailer().send(email, f"Sourex: новая запись к партнёру №{b.number}", text)
    return out


@router.get("/bookings")
async def my_bookings(user: CurrentUser, db: DbSession) -> list[BookingOut]:
    rows = await db.scalars(
        select(Booking).where(Booking.user_id == user.id).order_by(Booking.created_at.desc())
    )
    return [await _out(db, b) for b in rows]


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: uuid.UUID, user: CurrentUser, db: DbSession) -> BookingOut:
    b = await db.get(Booking, booking_id)
    if b is None or b.user_id != user.id:
        raise HTTPException(404, "Запись не найдена")
    if b.status in ("done", "canceled"):
        raise HTTPException(409, "Запись уже закрыта")
    b.status = "canceled"
    await db.commit()
    return await _out(db, b)


# ---------- админка ----------


@router.get("/admin/partners")
async def admin_partners(_: AdminUser, db: DbSession) -> list[AdminPartnerOut]:
    rows = await db.scalars(select(Partner).order_by(Partner.city, Partner.name))
    return [AdminPartnerOut.model_validate(p) for p in rows]


@router.post("/admin/partners", status_code=201)
async def add_partner(body: PartnerIn, _: AdminUser, db: DbSession) -> AdminPartnerOut:
    p = Partner(**body.model_dump())
    db.add(p)
    await db.commit()
    return AdminPartnerOut.model_validate(p)


@router.put("/admin/partners/{partner_id}")
async def edit_partner(
    partner_id: uuid.UUID, body: PartnerIn, _: AdminUser, db: DbSession
) -> AdminPartnerOut:
    p = await db.get(Partner, partner_id)
    if p is None:
        raise HTTPException(404, "Партнёр не найден")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    await db.commit()
    return AdminPartnerOut.model_validate(p)


@router.get("/admin/bookings")
async def admin_bookings(
    _: AdminUser, db: DbSession, status: str = "new,confirmed"
) -> list[BookingOut]:
    q = select(Booking)
    if status:
        q = q.where(Booking.status.in_(status.split(",")))
    rows = await db.scalars(q.order_by(Booking.desired_date, Booking.created_at))
    return [await _out(db, b, admin=True) for b in rows]


class BookingStatusIn(BaseModel):
    status: str = Field(pattern="^(confirmed|done|canceled)$")
    note: str | None = Field(default=None, max_length=500)
    job_price: int | None = Field(default=None, ge=0, le=10_000_000)


@router.post("/admin/bookings/{booking_id}/status")
async def booking_status(
    booking_id: uuid.UUID, body: BookingStatusIn, _: AdminUser, db: DbSession
) -> BookingOut:
    b = await db.get(Booking, booking_id)
    if b is None:
        raise HTTPException(404, "Запись не найдена")
    b.status = body.status
    if body.note:
        b.partner_note = body.note
    if body.job_price is not None:
        b.job_price = body.job_price
    out = await _out(db, b)
    if body.status in ("confirmed", "canceled"):
        user = await db.get(User, b.user_id)
        verb = "подтверждена" if body.status == "confirmed" else "отменена"
        await notify(
            db,
            user,
            "booking",
            f"Запись №{b.number} {verb}",
            f"{out.kind_title}, {out.partner.name}, {out.partner.address}, "
            f"{b.desired_date:%d.%m.%Y}." + (f" {body.note}" if body.note else ""),
            "/cabinet?tab=services",
        )
    await db.commit()
    return await _out(db, b, admin=True)
