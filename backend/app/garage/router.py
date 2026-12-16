import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.auth.deps import CurrentUser
from app.business.service import MAX_VEHICLES_BUSINESS, client_belongs, has_business
from app.catalog.access import can_see_prices
from app.catalog.normalize import normalize_code
from app.core.deps import DbSession, RedisDep
from app.garage import service_book
from app.garage.models import ServiceTask, Vehicle
from app.garage.vin import VinError, get_vin_decoder, normalize_vin

router = APIRouter(tags=["garage"])

MAX_VEHICLES = 20


class VinOut(BaseModel):
    vin: str
    manufacturer: str | None
    model_year: int | None
    model: str | None
    engine: str | None


class VehicleIn(BaseModel):
    vin: str | None = None
    make: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=64)
    year: int | None = Field(default=None, ge=1950, le=2100)
    engine: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=120)
    comment: str | None = Field(default=None, max_length=500)
    mileage_km: int | None = Field(default=None, ge=0, le=3_000_000)
    client_id: uuid.UUID | None = None

    @field_validator("vin")
    @classmethod
    def check_vin(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        try:
            return normalize_vin(v)
        except VinError as e:
            raise ValueError(str(e)) from e


class VehicleOut(VehicleIn):
    id: uuid.UUID

    model_config = {"from_attributes": True}


@router.get("/vin/{vin}")
async def decode_vin(vin: str) -> VinOut:
    try:
        info = await get_vin_decoder().decode(vin)
    except VinError as e:
        raise HTTPException(422, str(e)) from e
    return VinOut(**info.__dict__)


@router.get("/garage")
async def list_vehicles(user: CurrentUser, db: DbSession) -> list[VehicleOut]:
    rows = await db.scalars(
        select(Vehicle).where(Vehicle.user_id == user.id).order_by(Vehicle.created_at)
    )
    return [VehicleOut.model_validate(v) for v in rows]


@router.post("/garage", status_code=201)
async def add_vehicle(body: VehicleIn, user: CurrentUser, db: DbSession) -> VehicleOut:
    count = await db.scalar(select(func.count()).where(Vehicle.user_id == user.id))
    limit = MAX_VEHICLES_BUSINESS if await has_business(db, user) else MAX_VEHICLES
    if count >= limit:
        raise HTTPException(409, f"В гараже не больше {limit} машин")
    await _check_client(db, user, body.client_id)
    data = body.model_dump()
    if body.vin and not (body.make and body.year):
        info = await get_vin_decoder().decode(body.vin)
        data["make"] = data["make"] or info.manufacturer
        data["year"] = data["year"] or info.model_year
        data["model"] = data["model"] or info.model
        data["engine"] = data["engine"] or info.engine
    if data.get("mileage_km") is not None:
        data["mileage_updated_at"] = datetime.now(UTC)
    v = Vehicle(user_id=user.id, **data)
    db.add(v)
    await db.flush()
    db.add_all(service_book.default_tasks(v))
    await db.commit()
    return VehicleOut.model_validate(v)


async def _check_client(db, user, client_id: uuid.UUID | None) -> None:
    if client_id is not None and not await client_belongs(db, user.id, client_id):
        raise HTTPException(404, "Клиент не найден")


async def _own(db: DbSession, user: CurrentUser, vehicle_id: uuid.UUID) -> Vehicle:
    v = await db.get(Vehicle, vehicle_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(404, "Машина не найдена")
    return v


@router.patch("/garage/{vehicle_id}")
async def update_vehicle(
    vehicle_id: uuid.UUID, body: VehicleIn, user: CurrentUser, db: DbSession
) -> VehicleOut:
    v = await _own(db, user, vehicle_id)
    changes = body.model_dump(exclude_unset=True)
    await _check_client(db, user, changes.get("client_id"))
    for k, val in changes.items():
        setattr(v, k, val)
    if "mileage_km" in changes:
        v.mileage_updated_at = datetime.now(UTC)
    await db.commit()
    return VehicleOut.model_validate(v)


@router.delete("/garage/{vehicle_id}", status_code=204)
async def delete_vehicle(vehicle_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    v = await _own(db, user, vehicle_id)
    await db.delete(v)
    await db.commit()


# ---------- сервисная книжка ----------


class PartIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=64)
    qty: int = Field(default=1, ge=1, le=99)

    @field_validator("code")
    @classmethod
    def norm(cls, v: str) -> str:
        return normalize_code(v)

    @field_validator("brand")
    @classmethod
    def norm_brand(cls, v: str) -> str:
        return v.strip().upper()


class TaskIn(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    interval_km: int | None = Field(default=None, ge=500, le=500_000)
    interval_months: int | None = Field(default=None, ge=1, le=240)
    last_done_km: int | None = Field(default=None, ge=0)
    last_done_at: date | None = None
    parts: list[PartIn] | None = Field(default=None, max_length=10)


class TaskOut(BaseModel):
    id: uuid.UUID
    title: str
    interval_km: int | None
    interval_months: int | None
    last_done_km: int | None
    last_done_at: date | None
    parts: list[dict]
    status: str
    km_left: int | None
    due_date: date | None
    days_left: int | None


class ServiceBookOut(BaseModel):
    vehicle: VehicleOut
    tasks: list[TaskOut]


class DoneIn(BaseModel):
    km: int | None = Field(default=None, ge=0)
    done_at: date | None = None


class ToCartIn(BaseModel):
    task_ids: list[uuid.UUID] | None = None  # None: все работы, которым подошёл срок


def _task_out(t: ServiceTask, mileage: int | None) -> TaskOut:
    st = service_book.task_state(t, mileage)
    return TaskOut(
        id=t.id,
        title=t.title,
        interval_km=t.interval_km,
        interval_months=t.interval_months,
        last_done_km=t.last_done_km,
        last_done_at=t.last_done_at,
        parts=t.parts or [],
        status=st.status,
        km_left=st.km_left,
        due_date=st.due_date,
        days_left=st.days_left,
    )


async def _book(db, v: Vehicle) -> ServiceBookOut:
    tasks = await service_book.tasks_of(db, v)
    return ServiceBookOut(
        vehicle=VehicleOut.model_validate(v),
        tasks=[_task_out(t, v.mileage_km) for t in tasks],
    )


async def _own_task(db, v: Vehicle, task_id: uuid.UUID) -> ServiceTask:
    t = await db.get(ServiceTask, task_id)
    if t is None or t.vehicle_id != v.id:
        raise HTTPException(404, "Работа не найдена")
    return t


@router.get("/garage/{vehicle_id}/service")
async def service_book_get(
    vehicle_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ServiceBookOut:
    return await _book(db, await _own(db, user, vehicle_id))


@router.post("/garage/{vehicle_id}/service", status_code=201)
async def service_task_add(
    vehicle_id: uuid.UUID, body: TaskIn, user: CurrentUser, db: DbSession
) -> ServiceBookOut:
    v = await _own(db, user, vehicle_id)
    if not body.title:
        raise HTTPException(422, "Укажите название работы")
    if not (body.interval_km or body.interval_months):
        raise HTTPException(422, "Укажите интервал в километрах или месяцах")
    data = body.model_dump()
    data["parts"] = [p.model_dump() for p in body.parts or []]
    db.add(ServiceTask(vehicle_id=v.id, sort=100, **data))
    await db.commit()
    return await _book(db, v)


@router.patch("/garage/{vehicle_id}/service/{task_id}")
async def service_task_update(
    vehicle_id: uuid.UUID, task_id: uuid.UUID, body: TaskIn, user: CurrentUser, db: DbSession
) -> ServiceBookOut:
    v = await _own(db, user, vehicle_id)
    t = await _own_task(db, v, task_id)
    changes = body.model_dump(exclude_unset=True)
    if "parts" in changes:
        changes["parts"] = [p.model_dump() for p in body.parts or []]
    for k, val in changes.items():
        setattr(t, k, val)
    if {"interval_km", "interval_months", "last_done_km", "last_done_at"} & changes.keys():
        t.notified_at = None
    await db.commit()
    return await _book(db, v)


@router.delete("/garage/{vehicle_id}/service/{task_id}")
async def service_task_delete(
    vehicle_id: uuid.UUID, task_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ServiceBookOut:
    v = await _own(db, user, vehicle_id)
    await db.delete(await _own_task(db, v, task_id))
    await db.commit()
    return await _book(db, v)


@router.post("/garage/{vehicle_id}/service/{task_id}/done")
async def service_task_done(
    vehicle_id: uuid.UUID, task_id: uuid.UUID, body: DoneIn, user: CurrentUser, db: DbSession
) -> ServiceBookOut:
    """Отметить работу выполненной: по умолчанию при текущем пробеге и сегодня."""
    v = await _own(db, user, vehicle_id)
    t = await _own_task(db, v, task_id)
    t.last_done_km = body.km if body.km is not None else v.mileage_km
    t.last_done_at = body.done_at or datetime.now(UTC).date()
    t.notified_at = None
    if body.km is not None and (v.mileage_km is None or body.km > v.mileage_km):
        v.mileage_km = body.km
        v.mileage_updated_at = datetime.now(UTC)
    await db.commit()
    return await _book(db, v)


@router.post("/garage/{vehicle_id}/service/to-cart")
async def service_to_cart(
    vehicle_id: uuid.UUID, body: ToCartIn, user: CurrentUser, db: DbSession, redis: RedisDep
) -> list[dict]:
    """Собрать в корзину детали для работ (по умолчанию — тех, которым подошёл срок)."""
    if not await can_see_prices(db, user):
        raise HTTPException(403, "Собрать корзину по оптовым ценам можно с подпиской")
    v = await _own(db, user, vehicle_id)
    tasks = await service_book.tasks_of(db, v)
    if body.task_ids is not None:
        chosen = [t for t in tasks if t.id in set(body.task_ids)]
    else:
        chosen = [
            t
            for t in tasks
            if service_book.task_state(t, v.mileage_km).status in ("soon", "overdue")
        ]
    if not any(t.parts for t in chosen):
        raise HTTPException(400, "Для выбранных работ не указаны артикулы деталей")
    res = await service_book.collect_to_cart(db, redis, user, chosen)
    return [r.__dict__ for r in res]
