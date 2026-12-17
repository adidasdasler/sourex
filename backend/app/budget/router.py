import uuid
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.budget.service import BIG_COST, forecast
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.orders.models import Order

router = APIRouter(prefix="/garage", tags=["budget"])


class BudgetIn(BaseModel):
    monthly_budget: int | None = Field(default=None, ge=0, le=10_000_000)


class PlannedOut(BaseModel):
    title: str
    due: str
    cost: int | None
    overdue: bool


class ForecastOut(BaseModel):
    monthly_budget: int | None
    spent_this_month: int
    items: list[PlannedOut]
    by_month: dict[str, int]
    over_budget: list[str]  # месяцы, где план больше бюджета
    big: list[dict]  # крупные траты: сколько откладывать в месяц
    total: int


async def _own(db, user, vehicle_id) -> Vehicle:
    v = await db.get(Vehicle, vehicle_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(404, "Машина не найдена")
    return v


@router.put("/{vehicle_id}/budget")
async def set_budget(
    vehicle_id: uuid.UUID, body: BudgetIn, user: CurrentUser, db: DbSession
) -> dict:
    v = await _own(db, user, vehicle_id)
    v.monthly_budget = body.monthly_budget
    await db.commit()
    return {"monthly_budget": v.monthly_budget}


@router.get("/{vehicle_id}/forecast")
async def get_forecast(
    vehicle_id: uuid.UUID, user: CurrentUser, db: DbSession, months: int = 12
) -> ForecastOut:
    v = await _own(db, user, vehicle_id)
    months = max(1, min(months, 24))
    plan = await forecast(db, v, months)
    now = datetime.now(UTC)
    by_month: dict[str, int] = defaultdict(int)
    for p in plan:
        by_month[f"{p.due:%Y-%m}"] += p.cost or 0
    spent = sum(
        o.subtotal
        for o in await db.scalars(
            select(Order).where(
                Order.vehicle_id == v.id,
                Order.paid_at >= now.replace(day=1, hour=0, minute=0, second=0, microsecond=0),
                Order.status.not_in(("canceled", "refund_pending")),
            )
        )
    )
    big = []
    for p in plan:
        if p.cost and p.cost >= BIG_COST and not p.overdue:
            left = max(1, round((p.due - now.date()).days / 30))
            big.append(
                {
                    "title": p.title,
                    "due": p.due.isoformat(),
                    "cost": p.cost,
                    "per_month": -(-p.cost // left),
                }
            )
    return ForecastOut(
        monthly_budget=v.monthly_budget,
        spent_this_month=spent,
        items=[
            PlannedOut(title=p.title, due=p.due.isoformat(), cost=p.cost, overdue=p.overdue)
            for p in plan
        ],
        by_month=dict(sorted(by_month.items())),
        over_budget=[m for m, c in by_month.items() if v.monthly_budget and c > v.monthly_budget],
        big=big[:3],
        total=sum(by_month.values()),
    )
