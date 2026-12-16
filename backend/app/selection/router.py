"""Подбор под ключ: клиент присылает VIN и описание, эксперт собирает смету."""

import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AdminUser, CurrentUser
from app.auth.models import User
from app.billing.models import Subscription, Tariff
from app.billing.service import create_payment
from app.business.service import has_business
from app.catalog import service as catalog
from app.catalog.normalize import normalize_code
from app.core.config import get_settings
from app.core.deps import DbSession, RedisDep
from app.garage.models import Vehicle
from app.lists.models import Estimate
from app.notifications.service import notify
from app.billing.providers import get_provider
from app.selection.models import STATUSES, SelectionRequest
from app.suppliers.base import SupplierError
from app.suppliers.registry import get_supplier

router = APIRouter(tags=["selection"])


async def is_free(db: AsyncSession, user: User) -> bool:
    """Бесплатно на годовом и бизнес-тарифе."""
    if user.is_admin or await has_business(db, user):
        return True
    t = datetime.now(UTC)
    found = await db.scalar(
        select(Subscription.id)
        .join(Tariff, Tariff.code == Subscription.tariff_code)
        .where(
            Subscription.user_id == user.id,
            Subscription.ends_at > t,
            Tariff.hours >= 8760,
        )
        .limit(1)
    )
    return found is not None


class RequestIn(BaseModel):
    vehicle_id: uuid.UUID | None = None
    vin: str | None = Field(default=None, max_length=17)
    car: str | None = Field(default=None, max_length=120)  # если машины нет в гараже
    description: str = Field(min_length=10, max_length=2000)
    phone: str | None = Field(default=None, pattern=r"^\+7\d{10}$")
    return_url: str = "/cabinet?tab=selection"


class RequestOut(BaseModel):
    id: uuid.UUID
    number: int
    car: str
    description: str
    phone: str | None
    status: str
    status_title: str
    price: int
    estimate_token: str | None
    expert_comment: str | None
    created_at: datetime
    done_at: datetime | None
    payment_url: str | None = None
    user_email: str | None = None  # только в админке


def _out(r: SelectionRequest, **extra) -> RequestOut:
    return RequestOut(
        id=r.id,
        number=r.number,
        car=r.car,
        description=r.description,
        phone=r.phone,
        status=r.status,
        status_title=STATUSES[r.status],
        price=r.price,
        estimate_token=r.estimate_token,
        expert_comment=r.expert_comment,
        created_at=r.created_at,
        done_at=r.done_at,
        **extra,
    )


@router.get("/selection/price")
async def price(user: CurrentUser, db: DbSession) -> dict:
    free = await is_free(db, user)
    return {"price": 0 if free else get_settings().selection_price, "free": free}


@router.post("/selection", status_code=201)
async def create(body: RequestIn, user: CurrentUser, db: DbSession) -> RequestOut:
    car = (body.car or "").strip()
    if body.vehicle_id:
        v = await db.get(Vehicle, body.vehicle_id)
        if v is None or v.user_id != user.id:
            raise HTTPException(404, "Машина не найдена")
        label = v.title or " ".join(str(x) for x in [v.make, v.model, v.year] if x)
        car = ", ".join(x for x in [label, f"VIN {v.vin}" if v.vin else ""] if x)
    elif body.vin:
        car = ", ".join(x for x in [car, f"VIN {body.vin.upper()}"] if x)
    if not car:
        raise HTTPException(422, "Укажите машину или VIN")
    free = await is_free(db, user)
    r = SelectionRequest(
        user_id=user.id,
        vehicle_id=body.vehicle_id,
        car=car[:200],
        description=body.description.strip(),
        phone=body.phone,
        status="new" if free else "awaiting_payment",
        price=0 if free else get_settings().selection_price,
    )
    db.add(r)
    await db.commit()
    url = None
    if not free:
        p = await create_payment(
            db,
            get_provider(),
            user_id=user.id,
            purpose="selection",
            amount=r.price,
            description=f"Подбор запчастей Sourex №{r.number}",
            return_url=body.return_url,
        )
        r.payment_id = p.id
        await db.commit()
        url = p.confirmation_url
    return _out(r, payment_url=url)


async def on_paid(db: AsyncSession, payment_id: uuid.UUID) -> None:
    r = await db.scalar(select(SelectionRequest).where(SelectionRequest.payment_id == payment_id))
    if r and r.status == "awaiting_payment":
        r.status = "new"
        await db.commit()


@router.get("/selection")
async def mine(user: CurrentUser, db: DbSession) -> list[RequestOut]:
    rows = await db.scalars(
        select(SelectionRequest)
        .where(SelectionRequest.user_id == user.id)
        .order_by(SelectionRequest.created_at.desc())
    )
    return [_out(r) for r in rows]


# ---------- эксперт (админка) ----------


@router.get("/admin/selection")
async def admin_list(_: AdminUser, db: DbSession, status: str = "new,in_work") -> list[RequestOut]:
    q = select(SelectionRequest, User.email).join(User, User.id == SelectionRequest.user_id)
    if status:
        q = q.where(SelectionRequest.status.in_(status.split(",")))
    rows = await db.execute(q.order_by(SelectionRequest.created_at))
    return [_out(r, user_email=e) for r, e in rows]


async def _get(db, request_id: uuid.UUID) -> SelectionRequest:
    r = await db.get(SelectionRequest, request_id)
    if r is None:
        raise HTTPException(404, "Заявка не найдена")
    return r


@router.post("/admin/selection/{request_id}/take")
async def take(request_id: uuid.UUID, _: AdminUser, db: DbSession) -> RequestOut:
    r = await _get(db, request_id)
    if r.status != "new":
        raise HTTPException(409, "Заявку уже взяли или закрыли")
    r.status = "in_work"
    await db.commit()
    return _out(r)


class PartIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=2, max_length=64)
    qty: int = Field(default=1, ge=1, le=99)


class DoneIn(BaseModel):
    items: list[PartIn] = Field(min_length=1, max_length=50)
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/admin/selection/{request_id}/done")
async def done(
    request_id: uuid.UUID, body: DoneIn, _: AdminUser, db: DbSession, redis: RedisDep
) -> RequestOut:
    """Эксперт перечисляет артикулы, мы берём лучшие предложения и отправляем клиенту смету."""
    r = await _get(db, request_id)
    if r.status not in ("new", "in_work"):
        raise HTTPException(409, "Заявка закрыта")
    items, missing = [], []
    for p in body.items:
        code = normalize_code(p.code)
        try:
            offers = await catalog.search_offers(redis, get_supplier(), p.brand, code)
        except SupplierError as e:
            raise HTTPException(503, str(e)) from e
        fits = [
            o
            for o in offers
            if not o.is_cross and o.amount >= p.qty and o.brand.upper() == p.brand.upper()
        ]
        if not fits:
            missing.append(f"{p.brand} {p.code}")
            continue
        o = min(fits, key=lambda o: (o.price, not o.returnable, o.delivery_days_max or 99))
        price = int(catalog.sell_price(o.price))
        items.append(
            {
                "brand": o.brand,
                "code": o.code,
                "search_brand": p.brand.upper(),
                "search_code": code,
                "offer_key": o.offer_key,
                "name": o.name,
                "qty": p.qty,
                "price": price,
                "retail_price": max(int(catalog.retail_price(o.price)), price),
            }
        )
    if missing:
        raise HTTPException(409, "Нет в наличии: " + ", ".join(missing))
    est = Estimate(
        token=secrets.token_urlsafe(9),
        author_id=r.user_id,
        title=f"Подбор №{r.number}: {r.car}"[:120],
        note=body.comment,
        items=items,
    )
    db.add(est)
    r.status = "done"
    r.estimate_token = est.token
    r.expert_comment = body.comment
    r.done_at = datetime.now(UTC)
    user = await db.get(User, r.user_id)
    await notify(
        db,
        user,
        "selection",
        f"Подбор №{r.number} готов",
        f"Мы собрали детали для {r.car}. Проверьте список и положите в корзину в один клик.",
        link=f"/estimate/{est.token}",
    )
    await db.commit()
    return _out(r)


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/admin/selection/{request_id}/cancel")
async def cancel(
    request_id: uuid.UUID, body: CancelIn, _: AdminUser, db: DbSession
) -> RequestOut:
    r = await _get(db, request_id)
    if r.status in ("done", "canceled"):
        raise HTTPException(409, "Заявка закрыта")
    r.status = "canceled"
    r.expert_comment = body.reason
    user = await db.get(User, r.user_id)
    note = " Деньги за подбор вернём." if r.price and r.payment_id else ""
    await notify(
        db, user, "selection", f"Подбор №{r.number} отменён", body.reason + note, "/cabinet"
    )
    await db.commit()
    return _out(r)
