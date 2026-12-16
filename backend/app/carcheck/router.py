"""Проверка машины перед покупкой: расшифровка VIN, что посмотреть,
отзывные кампании и сколько уйдёт на обслуживание в первый год."""

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser
from app.budget.service import forecast
from app.carcheck.knowledge import GENERAL, tips_for
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.garage.service_book import default_tasks
from app.garage.vin import VinError, get_vin_decoder
from app.recalls.router import RecallOut, recall_out
from app.recalls.source import get_recall_source

router = APIRouter(prefix="/check", tags=["carcheck"])


class CheckIn(BaseModel):
    vin: str
    model: str | None = Field(default=None, max_length=64)
    mileage_km: int | None = Field(default=None, ge=0, le=2_000_000)


class Upcoming(BaseModel):
    title: str
    due: str
    cost: int | None


class CheckOut(BaseModel):
    vin: str
    make: str | None
    model: str | None
    year: int | None
    general: list[str]
    make_tips: list[str]
    recalls: list[RecallOut]
    first_year: list[Upcoming]
    first_year_total: int


@router.post("")
async def check(body: CheckIn, user: CurrentUser, db: DbSession) -> CheckOut:
    try:
        info = await get_vin_decoder().decode(body.vin)
    except VinError as e:
        raise HTTPException(422, str(e)) from e
    model = body.model or info.model
    car = Vehicle(
        id=uuid.uuid4(),
        user_id=user.id,
        make=info.manufacturer,
        model=model,
        year=info.model_year,
        mileage_km=body.mileage_km,
    )
    # история обслуживания у чужой машины неизвестна: считаем от пробега
    plan = await forecast(db, car, 12, tasks=default_tasks(car))
    seen: set[str] = set()
    first_year = []
    for p in plan:
        if p.title in seen:
            continue
        seen.add(p.title)
        first_year.append(Upcoming(title=p.title, due=p.due.isoformat(), cost=p.cost))
    recalls = await get_recall_source().find(info.manufacturer, model, info.model_year)
    return CheckOut(
        vin=info.vin,
        make=info.manufacturer,
        model=model,
        year=info.model_year,
        general=GENERAL,
        make_tips=tips_for(info.manufacturer),
        recalls=[recall_out(r) for r in recalls],
        first_year=first_year,
        first_year_total=sum(u.cost or 0 for u in first_year),
    )
