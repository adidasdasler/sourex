import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.auth.deps import AdminUser, CurrentUser
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.orders.models import Order, OrderItem
from app.reviews.models import Review

router = APIRouter(tags=["reviews"])

REVIEWABLE = ("ready", "completed")


class ReviewIn(BaseModel):
    order_item_id: uuid.UUID
    rating: int = Field(ge=1, le=5)
    text: str = Field(min_length=10, max_length=2000)
    vehicle_id: uuid.UUID | None = None


class ReviewOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    name: str
    rating: int
    text: str
    vehicle_label: str | None
    author_name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class BrandSummary(BaseModel):
    brand: str
    avg: float | None
    count: int
    items: list[ReviewOut]


def _label(v: Vehicle | None) -> str | None:
    if v is None:
        return None
    return " ".join(str(x) for x in [v.make, v.model, v.year] if x) or v.title


@router.post("/reviews", status_code=201)
async def add_review(body: ReviewIn, user: CurrentUser, db: DbSession) -> ReviewOut:
    """Оставить отзыв: только о детали, которую клиент получил по своему заказу."""
    row = (
        await db.execute(
            select(OrderItem, Order)
            .join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.id == body.order_item_id)
        )
    ).first()
    if row is None or row[1].user_id != user.id:
        raise HTTPException(404, "Позиция заказа не найдена")
    item, order = row
    if order.status not in REVIEWABLE:
        raise HTTPException(400, "Отзыв можно оставить после получения заказа")
    if await db.scalar(select(Review.id).where(Review.order_item_id == item.id)):
        raise HTTPException(409, "Вы уже оставили отзыв на эту деталь")
    vehicle = None
    if body.vehicle_id:
        vehicle = await db.get(Vehicle, body.vehicle_id)
        if vehicle is None or vehicle.user_id != user.id:
            raise HTTPException(404, "Машина не найдена")
    r = Review(
        user_id=user.id,
        order_item_id=item.id,
        brand=item.brand.upper(),
        code=item.code,
        name=item.name,
        rating=body.rating,
        text=body.text.strip(),
        vehicle_label=_label(vehicle),
        author_name=(user.name or "Покупатель").split()[0],
    )
    db.add(r)
    await db.commit()
    return ReviewOut.model_validate(r)


@router.get("/reviews/brand/{brand}")
async def brand_reviews(brand: str, db: DbSession) -> BrandSummary:
    brand = brand.strip().upper()
    rows = list(
        await db.scalars(
            select(Review)
            .where(Review.brand == brand, Review.hidden.is_(False))
            .order_by(Review.created_at.desc())
            .limit(50)
        )
    )
    avg, count = (
        await db.execute(
            select(func.avg(Review.rating), func.count()).where(
                Review.brand == brand, Review.hidden.is_(False)
            )
        )
    ).one()
    return BrandSummary(
        brand=brand,
        avg=round(float(avg), 1) if avg else None,
        count=count,
        items=[ReviewOut.model_validate(r) for r in rows],
    )


@router.get("/reviews/summary")
async def summary(db: DbSession, brands: str = Query(max_length=1000)) -> dict:
    """Средняя оценка по брендам для бейджей в поиске: ?brands=KNECHT,MANN-FILTER"""
    names = {b.strip().upper() for b in brands.split(",") if b.strip()}
    rows = await db.execute(
        select(Review.brand, func.avg(Review.rating), func.count())
        .where(Review.brand.in_(names), Review.hidden.is_(False))
        .group_by(Review.brand)
    )
    return {b: {"avg": round(float(a), 1), "count": c} for b, a, c in rows}


@router.get("/reviews/mine/reviewable")
async def reviewable(user: CurrentUser, db: DbSession) -> list[dict]:
    """Полученные детали, о которых клиент ещё не оставил отзыв."""
    rows = await db.execute(
        select(OrderItem, Order.number)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user.id, Order.status.in_(REVIEWABLE))
        .where(OrderItem.id.not_in(select(Review.order_item_id)))
    )
    return [
        {"order_item_id": i.id, "order_number": n, "brand": i.brand, "code": i.code, "name": i.name}
        for i, n in rows
    ]


@router.post("/admin/reviews/{review_id}/hide", status_code=204)
async def hide(review_id: uuid.UUID, _: AdminUser, db: DbSession) -> None:
    r = await db.get(Review, review_id)
    if r is None:
        raise HTTPException(404)
    r.hidden = True
    await db.commit()
