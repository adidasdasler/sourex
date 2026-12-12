import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.auth.deps import CurrentUser
from app.core.deps import DbSession
from app.garage.models import Vehicle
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
    if count >= MAX_VEHICLES:
        raise HTTPException(409, f"В гараже не больше {MAX_VEHICLES} машин")
    data = body.model_dump()
    if body.vin and not (body.make and body.year):
        info = await get_vin_decoder().decode(body.vin)
        data["make"] = data["make"] or info.manufacturer
        data["year"] = data["year"] or info.model_year
        data["model"] = data["model"] or info.model
        data["engine"] = data["engine"] or info.engine
    v = Vehicle(user_id=user.id, **data)
    db.add(v)
    await db.commit()
    return VehicleOut.model_validate(v)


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
    for k, val in body.model_dump(exclude_unset=True).items():
        setattr(v, k, val)
    await db.commit()
    return VehicleOut.model_validate(v)


@router.delete("/garage/{vehicle_id}", status_code=204)
async def delete_vehicle(vehicle_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    v = await _own(db, user, vehicle_id)
    await db.delete(v)
    await db.commit()
