"""Клубы владельцев по маркам: участники, сообщения, что чаще всего берут
для этой марки, совместные закупки."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.auth.deps import AdminUser, CurrentUser, OptionalUser
from app.auth.models import User
from app.clubs.models import ClubPost, GroupBuy, GroupBuyJoin
from app.core.deps import DbSession, RedisDep
from app.garage.models import Vehicle
from app.notifications.service import notify
from app.orders import service as orders
from app.orders.models import Order, OrderItem

router = APIRouter(tags=["clubs"])

MIN_MEMBERS_TOP = 3  # «что берут» показываем, когда в клубе хотя бы трое


def _make(make: str) -> str:
    return make.strip().lower()


async def _members(db, make: str) -> int:
    return int(
        await db.scalar(
            select(func.count(func.distinct(Vehicle.user_id))).where(
                func.lower(Vehicle.make) == make
            )
        )
    )


async def _is_member(db, user: User, make: str) -> bool:
    return bool(
        await db.scalar(
            select(Vehicle.id)
            .where(Vehicle.user_id == user.id, func.lower(Vehicle.make) == make)
            .limit(1)
        )
    )


class ClubBrief(BaseModel):
    make: str
    title: str
    members: int
    mine: bool


@router.get("/clubs")
async def clubs(db: DbSession, user: OptionalUser) -> list[ClubBrief]:
    rows = await db.execute(
        select(
            func.lower(Vehicle.make),
            func.min(Vehicle.make),
            func.count(func.distinct(Vehicle.user_id)),
        )
        .where(Vehicle.make.is_not(None))
        .group_by(func.lower(Vehicle.make))
        .order_by(func.count(func.distinct(Vehicle.user_id)).desc())
    )
    mine = set()
    if user:
        mine = {
            m.lower()
            for m in await db.scalars(select(Vehicle.make).where(Vehicle.user_id == user.id))
            if m
        }
    return [ClubBrief(make=k, title=t, members=n, mine=k in mine) for k, t, n in rows]


class PostOut(BaseModel):
    id: uuid.UUID
    author: str
    text: str
    created_at: datetime


class GroupBuyOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    title: str
    note: str | None
    target_qty: int
    joined_qty: int
    participants: int
    my_qty: int
    deadline: datetime
    status: str


class TopPart(BaseModel):
    brand: str
    code: str
    name: str
    buyers: int


class ClubOut(BaseModel):
    make: str
    members: int
    is_member: bool
    posts: list[PostOut]
    top_parts: list[TopPart]
    group_buys: list[GroupBuyOut]


async def _gb_out(db, g: GroupBuy, user: User | None) -> GroupBuyOut:
    rows = list(await db.scalars(select(GroupBuyJoin).where(GroupBuyJoin.group_buy_id == g.id)))
    return GroupBuyOut(
        id=g.id,
        brand=g.brand,
        code=g.code,
        title=g.title,
        note=g.note,
        target_qty=g.target_qty,
        joined_qty=sum(j.qty for j in rows),
        participants=len(rows),
        my_qty=sum(j.qty for j in rows if user and j.user_id == user.id),
        deadline=g.deadline,
        status=g.status,
    )


@router.get("/clubs/{make}")
async def club(make: str, db: DbSession, user: OptionalUser) -> ClubOut:
    make = _make(make)
    members = await _members(db, make)
    posts = await db.execute(
        select(ClubPost, User.name)
        .join(User, User.id == ClubPost.user_id)
        .where(ClubPost.make == make, ClubPost.is_hidden.is_(False))
        .order_by(ClubPost.created_at.desc())
        .limit(50)
    )
    top: list[TopPart] = []
    if members >= MIN_MEMBERS_TOP:
        rows = await db.execute(
            select(
                OrderItem.brand,
                OrderItem.code,
                func.min(OrderItem.name),
                func.count(func.distinct(Order.user_id)),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .join(Vehicle, Vehicle.id == Order.vehicle_id)
            .where(func.lower(Vehicle.make) == make, Order.paid_at.is_not(None))
            .group_by(OrderItem.brand, OrderItem.code)
            .order_by(func.count(func.distinct(Order.user_id)).desc())
            .limit(10)
        )
        top = [TopPart(brand=b, code=c, name=n, buyers=k) for b, c, n, k in rows]
    gbs = await db.scalars(
        select(GroupBuy)
        .where(GroupBuy.make == make, GroupBuy.status == "open")
        .order_by(GroupBuy.deadline)
    )
    return ClubOut(
        make=make,
        members=members,
        is_member=bool(user) and await _is_member(db, user, make),
        posts=[
            PostOut(
                id=p.id,
                author=(name or "Участник").split()[0],
                text=p.text,
                created_at=p.created_at,
            )
            for p, name in posts
        ],
        top_parts=top,
        group_buys=[await _gb_out(db, g, user) for g in gbs],
    )


class PostIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


@router.post("/clubs/{make}/posts", status_code=201)
async def add_post(make: str, body: PostIn, user: CurrentUser, db: DbSession) -> PostOut:
    make = _make(make)
    if not await _is_member(db, user, make):
        raise HTTPException(
            403, "Писать в клуб могут владельцы этой марки: добавьте машину в гараж"
        )
    p = ClubPost(make=make, user_id=user.id, text=body.text.strip())
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return PostOut(
        id=p.id, author=(user.name or "Участник").split()[0], text=p.text, created_at=p.created_at
    )


@router.post("/admin/club-posts/{post_id}/hide", status_code=204)
async def hide_post(post_id: uuid.UUID, admin: AdminUser, db: DbSession) -> None:
    p = await db.get(ClubPost, post_id)
    if p is None:
        raise HTTPException(404, "Сообщение не найдено")
    p.is_hidden = True
    await db.commit()


class JoinIn(BaseModel):
    qty: int = Field(ge=0, le=100)  # 0 — выйти


@router.post("/group-buys/{gb_id}/join")
async def join(gb_id: uuid.UUID, body: JoinIn, user: CurrentUser, db: DbSession) -> GroupBuyOut:
    g = await db.get(GroupBuy, gb_id)
    if g is None:
        raise HTTPException(404, "Закупка не найдена")
    if g.status != "open" or g.deadline < datetime.now(UTC):
        raise HTTPException(409, "Запись в закупку закрыта")
    j = await db.scalar(
        select(GroupBuyJoin).where(
            GroupBuyJoin.group_buy_id == g.id, GroupBuyJoin.user_id == user.id
        )
    )
    if body.qty == 0:
        if j:
            await db.delete(j)
    elif j:
        j.qty = body.qty
    else:
        db.add(GroupBuyJoin(group_buy_id=g.id, user_id=user.id, qty=body.qty))
    await db.commit()
    return await _gb_out(db, g, user)


class GroupBuyIn(BaseModel):
    make: str
    brand: str
    code: str
    title: str = Field(min_length=3, max_length=200)
    note: str | None = Field(default=None, max_length=1000)
    target_qty: int = Field(ge=2, le=10_000)
    deadline: datetime


@router.post("/admin/group-buys", status_code=201)
async def create_gb(body: GroupBuyIn, admin: AdminUser, db: DbSession) -> GroupBuyOut:
    g = GroupBuy(
        make=_make(body.make),
        brand=body.brand.strip().upper(),
        code=body.code.strip().upper(),
        title=body.title,
        note=body.note,
        target_qty=body.target_qty,
        deadline=body.deadline,
    )
    db.add(g)
    await db.commit()
    return await _gb_out(db, g, None)


@router.post("/admin/group-buys/{gb_id}/close")
async def close_gb(
    gb_id: uuid.UUID, admin: AdminUser, db: DbSession, redis: RedisDep
) -> GroupBuyOut:
    """Закрыть набор. Набрали нужное количество: кладём деталь участникам в корзину
    и сообщаем; не набрали: сообщаем, что закупка не состоялась."""
    g = await db.get(GroupBuy, gb_id)
    if g is None:
        raise HTTPException(404, "Закупка не найдена")
    if g.status != "open":
        raise HTTPException(409, "Закупка уже закрыта")
    joins = list(await db.scalars(select(GroupBuyJoin).where(GroupBuyJoin.group_buy_id == g.id)))
    ok = sum(j.qty for j in joins) >= g.target_qty
    g.status = "done" if ok else "failed"
    for j in joins:
        user = await db.get(User, j.user_id)
        if user is None:
            continue
        if ok:
            await orders.add_best_offer(db, redis, user, g.brand, g.code, j.qty)
            await notify(
                db,
                user,
                "group_buy",
                f"Совместная закупка состоялась: {g.title}",
                f"Положили в корзину {j.qty} шт. Оформите заказ, пока цена держится.",
                "/cart",
            )
        else:
            await notify(
                db,
                user,
                "group_buy",
                f"Совместная закупка не набралась: {g.title}",
                "Не хватило участников. Деталь можно заказать как обычно.",
                f"/search?q={g.code}",
            )
    await db.commit()
    return await _gb_out(db, g, None)
