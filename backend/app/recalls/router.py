import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.auth.deps import CurrentUser
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.recalls.source import Recall, get_recall_source

router = APIRouter(tags=["recalls"])


class RecallOut(BaseModel):
    id: str
    title: str
    description: str
    url: str | None
    demo: bool


def recall_out(r: Recall) -> RecallOut:
    return RecallOut(
        id=r.id,
        title=r.title,
        description=r.description,
        url=r.url,
        demo=get_recall_source().name == "demo",
    )


@router.get("/garage/{vehicle_id}/recalls")
async def vehicle_recalls(
    vehicle_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[RecallOut]:
    v = await db.get(Vehicle, vehicle_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(404, "Машина не найдена")
    return [recall_out(r) for r in await get_recall_source().find(v.make, v.model, v.year)]
