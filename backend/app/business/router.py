"""Бизнес-тариф: автосервисы, мастера, автопарки и перекупы."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.business.models import KINDS, BusinessProfile, Client
from app.business.service import has_business
from app.core.deps import DbSession
from app.garage import service_book
from app.garage.models import Vehicle
from app.orders.models import Order

router = APIRouter(prefix="/business", tags=["business"])

NOT_BUSINESS = "Это доступно на бизнес-тарифе"
SPENT_EXCLUDE = ("canceled", "refund_pending", "awaiting_payment")


async def _require(db, user) -> None:
    if not await has_business(db, user):
        raise HTTPException(403, NOT_BUSINESS)


class ProfileIn(BaseModel):
    kind: str = Field(pattern="^(service|fleet|dealer)$")
    company_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    markup_percent: int = Field(default=20, ge=0, le=300)


class ProfileOut(ProfileIn):
    active: bool  # бизнес-тариф действует
    kinds: dict[str, str]


@router.get("/profile")
async def get_profile(user: CurrentUser, db: DbSession) -> ProfileOut:
    p = await db.get(BusinessProfile, user.id)
    active = await has_business(db, user)
    if p is None:
        return ProfileOut(
            kind="service", company_name=user.name or "Мой сервис", active=active, kinds=KINDS
        )
    return ProfileOut(
        kind=p.kind,
        company_name=p.company_name,
        phone=p.phone,
        markup_percent=p.markup_percent,
        active=active,
        kinds=KINDS,
    )


@router.put("/profile")
async def put_profile(body: ProfileIn, user: CurrentUser, db: DbSession) -> ProfileOut:
    await _require(db, user)
    p = await db.get(BusinessProfile, user.id)
    if p is None:
        p = BusinessProfile(user_id=user.id, **body.model_dump())
        db.add(p)
    else:
        for k, v in body.model_dump().items():
            setattr(p, k, v)
    await db.commit()
    return await get_profile(user, db)


# ---------- клиенты ----------


class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=500)


class ClientOut(ClientIn):
    id: uuid.UUID
    vehicles: int = 0

    model_config = {"from_attributes": True}


@router.get("/clients")
async def clients(user: CurrentUser, db: DbSession) -> list[ClientOut]:
    await _require(db, user)
    rows = list(
        await db.scalars(select(Client).where(Client.owner_id == user.id).order_by(Client.name))
    )
    counts: dict = defaultdict(int)
    for cid in await db.scalars(
        select(Vehicle.client_id).where(Vehicle.user_id == user.id, Vehicle.client_id.is_not(None))
    ):
        counts[cid] += 1
    return [
        ClientOut(id=c.id, name=c.name, phone=c.phone, note=c.note, vehicles=counts[c.id])
        for c in rows
    ]


@router.post("/clients", status_code=201)
async def add_client(body: ClientIn, user: CurrentUser, db: DbSession) -> ClientOut:
    await _require(db, user)
    c = Client(owner_id=user.id, **body.model_dump())
    db.add(c)
    await db.commit()
    return ClientOut.model_validate(c)


async def _own_client(db, user, client_id: uuid.UUID) -> Client:
    c = await db.get(Client, client_id)
    if c is None or c.owner_id != user.id:
        raise HTTPException(404, "Клиент не найден")
    return c


@router.patch("/clients/{client_id}")
async def edit_client(
    client_id: uuid.UUID, body: ClientIn, user: CurrentUser, db: DbSession
) -> ClientOut:
    c = await _own_client(db, user, client_id)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    await db.commit()
    return ClientOut.model_validate(c)


@router.delete("/clients/{client_id}", status_code=204)
async def delete_client(client_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    c = await _own_client(db, user, client_id)
    for v in await db.scalars(select(Vehicle).where(Vehicle.client_id == c.id)):
        v.client_id = None
    await db.delete(c)
    await db.commit()


# ---------- парк машин: ТО и расходы ----------


class FleetVehicle(BaseModel):
    id: uuid.UUID
    label: str
    client: str | None
    mileage_km: int | None
    due: int  # работ, которым подошёл срок
    soon: int
    spent: int  # потрачено на запчасти за период
    orders: int
    by_month: dict[str, int]


class FleetOut(BaseModel):
    months: list[str]
    vehicles: list[FleetVehicle]
    total: int
    unassigned: int  # заказы без машины


def _label(v: Vehicle) -> str:
    return v.title or " ".join(str(x) for x in [v.make, v.model, v.year] if x) or "Без названия"


@router.get("/fleet")
async def fleet(user: CurrentUser, db: DbSession, months: int = 6) -> FleetOut:
    """Все машины разом: что пора менять и сколько потрачено на каждую по месяцам."""
    await _require(db, user)
    months = max(1, min(months, 24))
    now = datetime.now(UTC)
    keys = []
    y, m = now.year, now.month
    for _ in range(months):
        keys.append(f"{y}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    keys.reverse()
    since = datetime(int(keys[0][:4]), int(keys[0][5:]), 1, tzinfo=UTC)

    vehicles = list(
        await db.scalars(
            select(Vehicle).where(Vehicle.user_id == user.id).order_by(Vehicle.created_at)
        )
    )
    names = {
        c.id: c.name for c in await db.scalars(select(Client).where(Client.owner_id == user.id))
    }
    orders = list(
        await db.scalars(
            select(Order).where(
                Order.user_id == user.id,
                Order.paid_at.is_not(None),
                Order.paid_at >= since,
                Order.status.not_in(SPENT_EXCLUDE),
            )
        )
    )
    spent: dict = defaultdict(lambda: defaultdict(int))
    count: dict = defaultdict(int)
    unassigned = 0
    for o in orders:
        if o.vehicle_id is None:
            unassigned += o.subtotal
            continue
        spent[o.vehicle_id][f"{o.paid_at.year}-{o.paid_at.month:02d}"] += o.subtotal
        count[o.vehicle_id] += 1
    out = []
    for v in vehicles:
        states = [
            service_book.task_state(t, v.mileage_km).status
            for t in await service_book.tasks_of(db, v)
        ]
        by_month = {k: spent[v.id].get(k, 0) for k in keys}
        out.append(
            FleetVehicle(
                id=v.id,
                label=_label(v),
                client=names.get(v.client_id) if v.client_id else None,
                mileage_km=v.mileage_km,
                due=states.count("overdue"),
                soon=states.count("soon"),
                spent=sum(by_month.values()),
                orders=count[v.id],
                by_month=by_month,
            )
        )
    out.sort(key=lambda f: (-f.due, -f.soon, f.label))
    return FleetOut(
        months=keys,
        vehicles=out,
        total=sum(f.spent for f in out) + unassigned,
        unassigned=unassigned,
    )
