"""Списки «на потом» и сметы по ссылке."""

import secrets
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser, OptionalUser
from app.business.models import BusinessProfile
from app.business.service import client_belongs, has_business, with_markup
from app.catalog.access import can_see_prices
from app.catalog.normalize import normalize_code
from app.core.deps import DbSession, RedisDep
from app.lists.models import Estimate, WishItem, WishList
from app.orders import service as orders
from app.suppliers.base import SupplierError
from app.watches.models import Watch
from app.watches.service import add_watch

router = APIRouter(tags=["lists"])

SUB_ONLY = "Эта функция доступна с подпиской"


async def _require_sub(db, user) -> None:
    if not await can_see_prices(db, user):
        raise HTTPException(403, SUB_ONLY)


# ---------- списки «на потом» ----------


class ListIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    vehicle_id: uuid.UUID | None = None


class ListItemIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=2, max_length=64)
    qty: int = Field(default=1, ge=1, le=99)
    note: str | None = Field(default=None, max_length=200)


class ListItemOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    name: str
    qty: int
    note: str | None
    price: int | None  # лучшая цена сейчас (по данным слежения)
    start_price: int | None  # когда добавили
    in_stock: bool
    sum: int | None


class ListOut(BaseModel):
    id: uuid.UUID
    title: str
    vehicle_id: uuid.UUID | None
    items: list[ListItemOut]
    total: int  # по позициям с известной ценой
    total_at_start: int
    unknown: int  # позиций без цены (нет в наличии)


async def _list_out(db, user, wl: WishList) -> ListOut:
    watches = {
        (w.brand, w.code): w
        for w in await db.scalars(select(Watch).where(Watch.user_id == user.id))
    }
    items = []
    for i in wl.items:
        w = watches.get((i.brand, i.code))
        price = w.last_price if w and w.in_stock else None
        items.append(
            ListItemOut(
                id=i.id,
                brand=i.brand,
                code=i.code,
                name=w.name if w else "",
                qty=i.qty,
                note=i.note,
                price=price,
                start_price=w.start_price if w else None,
                in_stock=bool(w and w.in_stock),
                sum=price * i.qty if price is not None else None,
            )
        )
    return ListOut(
        id=wl.id,
        title=wl.title,
        vehicle_id=wl.vehicle_id,
        items=items,
        total=sum(i.sum or 0 for i in items),
        total_at_start=sum((i.start_price or 0) * i.qty for i in items if i.sum is not None),
        unknown=sum(1 for i in items if i.sum is None),
    )


async def _own_list(db, user, list_id: uuid.UUID) -> WishList:
    wl = await db.get(WishList, list_id)
    if wl is None or wl.user_id != user.id:
        raise HTTPException(404, "Список не найден")
    return wl


@router.get("/lists")
async def my_lists(user: CurrentUser, db: DbSession) -> list[ListOut]:
    rows = await db.scalars(
        select(WishList).where(WishList.user_id == user.id).order_by(WishList.created_at)
    )
    return [await _list_out(db, user, wl) for wl in rows]


@router.post("/lists", status_code=201)
async def create_list(body: ListIn, user: CurrentUser, db: DbSession) -> ListOut:
    await _require_sub(db, user)
    wl = WishList(user_id=user.id, title=body.title, vehicle_id=body.vehicle_id, items=[])
    db.add(wl)
    await db.commit()
    return await _list_out(db, user, wl)


@router.delete("/lists/{list_id}", status_code=204)
async def delete_list(list_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await db.delete(await _own_list(db, user, list_id))
    await db.commit()


@router.post("/lists/{list_id}/items")
async def add_item(
    list_id: uuid.UUID, body: ListItemIn, user: CurrentUser, db: DbSession, redis: RedisDep
) -> ListOut:
    """Добавить деталь в список: заодно ставим её на слежение за ценой."""
    await _require_sub(db, user)
    wl = await _own_list(db, user, list_id)
    try:
        w = await add_watch(db, redis, user, body.brand, body.code)
    except SupplierError as e:
        raise HTTPException(503, str(e)) from e
    existing = next((i for i in wl.items if (i.brand, i.code) == (w.brand, w.code)), None)
    if existing:
        existing.qty += body.qty
    else:
        wl.items.append(WishItem(brand=w.brand, code=w.code, qty=body.qty, note=body.note))
    await db.commit()
    await db.refresh(wl)
    return await _list_out(db, user, wl)


@router.delete("/lists/{list_id}/items/{item_id}")
async def remove_item(
    list_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ListOut:
    wl = await _own_list(db, user, list_id)
    wl.items = [i for i in wl.items if i.id != item_id]
    await db.commit()
    return await _list_out(db, user, wl)


@router.post("/lists/{list_id}/to-cart")
async def list_to_cart(
    list_id: uuid.UUID, user: CurrentUser, db: DbSession, redis: RedisDep
) -> list[dict]:
    await _require_sub(db, user)
    wl = await _own_list(db, user, list_id)
    return [
        (await orders.add_best_offer(db, redis, user, i.brand, i.code, i.qty)).__dict__
        for i in wl.items
    ]


# ---------- сметы по ссылке ----------


class EstimateIn(BaseModel):
    title: str = Field(default="Смета", min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    # бизнес-тариф: смета для своего клиента с наценкой сервиса
    for_client: bool = False
    client_id: uuid.UUID | None = None
    markup_percent: int | None = Field(default=None, ge=0, le=300)


class EstimateItemOut(BaseModel):
    brand: str
    code: str
    name: str
    qty: int
    price: int | None  # оптовая цена — только подписчикам
    retail_price: int
    client_price: int | None = None  # смета сервиса: цена для клиента


class EstimateOut(BaseModel):
    token: str
    title: str
    note: str | None
    author: str
    created_at: datetime
    items: list[EstimateItemOut]
    total: int | None
    retail_total: int
    prices_visible: bool
    is_mine: bool
    business: bool = False  # смета автосервиса для клиента
    company: str | None = None
    client_total: int | None = None
    client_name: str | None = None


def _author_name(user) -> str:
    return user.name or user.email.split("@")[0]


async def _estimate_out(db, est: Estimate, viewer) -> EstimateOut:
    from app.auth.models import User

    author = await db.get(User, est.author_id)
    mine = bool(viewer and viewer.id == est.author_id)
    if est.markup_percent is not None:
        return await _business_estimate_out(db, est, author, mine)
    visible = await can_see_prices(db, viewer)
    return EstimateOut(
        token=est.token,
        title=est.title,
        note=est.note,
        author=_author_name(author) if author else "",
        created_at=est.created_at,
        items=[
            EstimateItemOut(
                brand=i["brand"],
                code=i["code"],
                name=i["name"],
                qty=i["qty"],
                price=i["price"] if visible else None,
                retail_price=i["retail_price"],
            )
            for i in est.items
        ],
        total=sum(i["price"] * i["qty"] for i in est.items) if visible else None,
        retail_total=sum(i["retail_price"] * i["qty"] for i in est.items),
        prices_visible=visible,
        is_mine=bool(viewer and viewer.id == est.author_id),
    )


@router.post("/estimates", status_code=201)
async def create_estimate(body: EstimateIn, user: CurrentUser, db: DbSession) -> EstimateOut:
    """Сохранить текущую корзину как смету и получить ссылку."""
    await _require_sub(db, user)
    items = await orders.cart(db, user)
    if not items:
        raise HTTPException(400, "Корзина пуста")
    markup = company = client_id = None
    if body.for_client:
        if not await has_business(db, user):
            raise HTTPException(403, "Сметы для клиентов — на бизнес-тарифе")
        profile = await db.get(BusinessProfile, user.id)
        markup = (
            body.markup_percent
            if body.markup_percent is not None
            else (profile.markup_percent if profile else 20)
        )
        company = profile.company_name if profile else None
        if body.client_id:
            if not await client_belongs(db, user.id, body.client_id):
                raise HTTPException(404, "Клиент не найден")
            client_id = body.client_id
    est = Estimate(
        token=secrets.token_urlsafe(9),
        author_id=user.id,
        title=body.title,
        note=body.note,
        markup_percent=markup,
        company=company,
        client_id=client_id,
        items=[
            {
                "brand": i.brand,
                "code": i.code,
                "search_brand": i.search_brand,
                "search_code": i.search_code,
                "offer_key": i.offer_key,
                "name": i.name,
                "qty": i.qty,
                "price": i.price,
                "retail_price": i.retail_price,
            }
            for i in items
        ],
    )
    db.add(est)
    await db.commit()
    return await _estimate_out(db, est, user)


@router.get("/estimates")
async def my_estimates(user: CurrentUser, db: DbSession) -> list[EstimateOut]:
    rows = await db.scalars(
        select(Estimate).where(Estimate.author_id == user.id).order_by(Estimate.created_at.desc())
    )
    return [await _estimate_out(db, e, user) for e in rows]


async def _business_estimate_out(db, est: Estimate, author, mine: bool) -> EstimateOut:
    """Клиент сервиса видит только итоговые цены сервиса, сам сервис — ещё опт и свою маржу."""
    from app.business.models import Client

    m = est.markup_percent or 0
    items = []
    for i in est.items:
        cp = with_markup(i["price"], m)
        items.append(
            EstimateItemOut(
                brand=i["brand"],
                code=i["code"],
                name=i["name"],
                qty=i["qty"],
                price=i["price"] if mine else None,
                retail_price=i["retail_price"] if mine else cp,
                client_price=cp,
            )
        )
    client = await db.get(Client, est.client_id) if est.client_id and mine else None
    return EstimateOut(
        token=est.token,
        title=est.title,
        note=est.note,
        author=est.company or (_author_name(author) if author else ""),
        created_at=est.created_at,
        items=items,
        total=sum(i["price"] * i["qty"] for i in est.items) if mine else None,
        retail_total=sum(i.retail_price * i.qty for i in items),
        prices_visible=mine,
        is_mine=mine,
        business=True,
        company=est.company,
        client_total=sum((i.client_price or 0) * i.qty for i in items),
        client_name=client.name if client else None,
    )


async def _by_token(db, token: str) -> Estimate:
    est = await db.scalar(select(Estimate).where(Estimate.token == token))
    if est is None:
        raise HTTPException(404, "Смета не найдена")
    return est


@router.get("/estimates/{token}")
async def view_estimate(token: str, db: DbSession, user: OptionalUser) -> EstimateOut:
    """Открыть смету по ссылке: состав видят все, оптовые цены — только подписчики."""
    return await _estimate_out(db, await _by_token(db, token), user)


@router.post("/estimates/{token}/to-cart")
async def estimate_to_cart(
    token: str, user: CurrentUser, db: DbSession, redis: RedisDep
) -> list[dict]:
    await _require_sub(db, user)
    est = await _by_token(db, token)
    return [
        (
            await orders.add_best_offer(
                db,
                redis,
                user,
                i.get("search_brand") or i["brand"],
                normalize_code(i.get("search_code") or i["code"]),
                i["qty"],
                prefer_offer_key=i["offer_key"],
            )
        ).__dict__
        for i in est.items
    ]


@router.delete("/estimates/{token}", status_code=204)
async def delete_estimate(token: str, user: CurrentUser, db: DbSession) -> None:
    est = await _by_token(db, token)
    if est.author_id != user.id:
        raise HTTPException(404, "Смета не найдена")
    await db.delete(est)
    await db.commit()
