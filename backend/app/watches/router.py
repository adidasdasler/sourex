import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.catalog.access import can_see_prices
from app.core.deps import DbSession, RedisDep
from app.suppliers.base import SupplierError
from app.watches import service
from app.watches.models import Watch

router = APIRouter(prefix="/watches", tags=["watches"])


class WatchIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=2, max_length=64)


class WatchOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    name: str
    last_price: int | None
    start_price: int | None
    in_stock: bool
    checked_at: datetime | None

    model_config = {"from_attributes": True}


MAX_WATCHES = 50


@router.get("")
async def my_watches(user: CurrentUser, db: DbSession) -> list[WatchOut]:
    rows = await db.scalars(
        select(Watch).where(Watch.user_id == user.id).order_by(Watch.created_at.desc())
    )
    return [WatchOut.model_validate(w) for w in rows]


@router.post("", status_code=201)
async def add(body: WatchIn, user: CurrentUser, db: DbSession, redis: RedisDep) -> WatchOut:
    if not await can_see_prices(db, user):
        raise HTTPException(403, "Следить за ценой можно с подпиской")
    count = len((await db.scalars(select(Watch.id).where(Watch.user_id == user.id))).all())
    if count >= MAX_WATCHES:
        raise HTTPException(409, f"Можно следить не больше чем за {MAX_WATCHES} деталями")
    try:
        w = await service.add_watch(db, redis, user, body.brand, body.code)
    except SupplierError as e:
        raise HTTPException(503, str(e)) from e
    return WatchOut.model_validate(w)


@router.delete("/{watch_id}", status_code=204)
async def remove(watch_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    w = await db.get(Watch, watch_id)
    if w is None or w.user_id != user.id:
        raise HTTPException(404, "Не найдено")
    await db.delete(w)
    await db.commit()
