"""Склад мастера (бизнес-тариф): остатки, минимумы, докупка в корзину,
приход из полученного заказа."""

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.business.service import has_business
from app.core.deps import DbSession, RedisDep
from app.orders.models import Order
from app.stock import service
from app.stock.models import StockItem, StockMove

router = APIRouter(prefix="/business/stock", tags=["stock"])


async def _biz(db, user) -> None:
    if not await has_business(db, user):
        raise HTTPException(403, "Склад есть на бизнес-тарифе")


class ItemIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    qty: int = Field(default=0, ge=0, le=100_000)
    min_qty: int = Field(default=0, ge=0, le=100_000)
    reorder_qty: int | None = Field(default=None, ge=1, le=100_000)
    auto_reorder: bool = False
    place: str | None = Field(default=None, max_length=64)

    @field_validator("brand", "code")
    @classmethod
    def up(cls, v: str) -> str:
        return v.strip().upper()


class ItemOut(ItemIn):
    id: uuid.UUID
    low: bool
    need: int


def _out(i: StockItem) -> ItemOut:
    return ItemOut(
        id=i.id,
        brand=i.brand,
        code=i.code,
        name=i.name,
        qty=i.qty,
        min_qty=i.min_qty,
        reorder_qty=i.reorder_qty,
        auto_reorder=i.auto_reorder,
        place=i.place,
        low=i.qty < i.min_qty,
        need=service.need(i),
    )


async def _item(db, user, item_id) -> StockItem:
    i = await db.get(StockItem, item_id)
    if i is None or i.user_id != user.id:
        raise HTTPException(404, "Позиция не найдена")
    return i


@router.get("")
async def list_items(user: CurrentUser, db: DbSession) -> list[ItemOut]:
    await _biz(db, user)
    rows = await db.scalars(
        select(StockItem)
        .where(StockItem.user_id == user.id)
        .order_by(StockItem.brand, StockItem.code)
    )
    items = [_out(i) for i in rows]
    return sorted(items, key=lambda i: not i.low)


@router.post("", status_code=201)
async def add_item(body: ItemIn, user: CurrentUser, db: DbSession) -> ItemOut:
    await _biz(db, user)
    exists = await db.scalar(
        select(StockItem).where(
            StockItem.user_id == user.id, StockItem.brand == body.brand, StockItem.code == body.code
        )
    )
    if exists:
        raise HTTPException(409, "Такая позиция уже есть на складе")
    i = StockItem(user_id=user.id, **body.model_dump())
    db.add(i)
    await db.flush()
    if i.qty:
        db.add(StockMove(item_id=i.id, delta=i.qty, reason="Начальный остаток"))
    await db.commit()
    return _out(i)


@router.put("/{item_id}")
async def update_item(
    item_id: uuid.UUID, body: ItemIn, user: CurrentUser, db: DbSession
) -> ItemOut:
    await _biz(db, user)
    i = await _item(db, user, item_id)
    if body.qty != i.qty:
        db.add(StockMove(item_id=i.id, delta=body.qty - i.qty, reason="Инвентаризация"))
    for k, v in body.model_dump().items():
        setattr(i, k, v)
    await db.commit()
    return _out(i)


@router.delete("/{item_id}", status_code=204)
async def delete_item(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await _biz(db, user)
    await db.delete(await _item(db, user, item_id))
    await db.commit()


class UseIn(BaseModel):
    qty: int = Field(ge=1, le=100_000)
    note: str | None = Field(default=None, max_length=150)


@router.post("/{item_id}/use")
async def use(item_id: uuid.UUID, body: UseIn, user: CurrentUser, db: DbSession) -> ItemOut:
    """Списать на работу."""
    await _biz(db, user)
    i = await _item(db, user, item_id)
    if body.qty > i.qty:
        raise HTTPException(409, f"На складе только {i.qty} шт.")
    i.qty -= body.qty
    db.add(StockMove(item_id=i.id, delta=-body.qty, reason=body.note or "Расход"))
    await db.commit()
    return _out(i)


class ReorderOut(BaseModel):
    brand: str
    code: str
    ok: bool
    message: str


@router.post("/reorder")
async def reorder(user: CurrentUser, db: DbSession, redis: RedisDep) -> list[ReorderOut]:
    """Положить в корзину всё, что ниже минимума."""
    await _biz(db, user)
    items = list(await db.scalars(select(StockItem).where(StockItem.user_id == user.id)))
    res = await service.reorder(db, redis, user, items)
    return [ReorderOut(**r.__dict__) for r in res]


@router.post("/receive/{order_id}")
async def receive(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[ItemOut]:
    """Оприходовать полученный заказ: остатки увеличатся, новые позиции появятся."""
    await _biz(db, user)
    order = await db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "Заказ не найден")
    if order.status != "completed":
        raise HTTPException(409, "Оприходовать можно полученный заказ")
    if await db.scalar(select(StockMove.id).where(StockMove.order_id == order.id).limit(1)):
        raise HTTPException(409, "Этот заказ уже оприходован")
    touched = []
    for oi in order.items:
        i = await db.scalar(
            select(StockItem).where(
                StockItem.user_id == user.id,
                StockItem.brand == oi.brand.upper(),
                StockItem.code == oi.code.upper(),
            )
        )
        if i is None:
            i = StockItem(
                user_id=user.id, brand=oi.brand.upper(), code=oi.code.upper(), name=oi.name, qty=0
            )
            db.add(i)
            await db.flush()
        i.qty += oi.qty
        db.add(
            StockMove(
                item_id=i.id, delta=oi.qty, reason=f"Заказ №{order.number}", order_id=order.id
            )
        )
        touched.append(i)
    await db.commit()
    return [_out(i) for i in touched]
