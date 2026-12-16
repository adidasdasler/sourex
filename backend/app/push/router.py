from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.auth.deps import CurrentUser
from app.core.config import get_settings
from app.core.deps import DbSession
from app.push.models import PushSubscription

router = APIRouter(prefix="/push", tags=["push"])


@router.get("/key")
async def key() -> dict:
    s = get_settings()
    on = bool(s.vapid_public_key and s.vapid_private_key)
    return {"enabled": on, "public_key": s.vapid_public_key if on else None}


class Keys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class SubIn(BaseModel):
    endpoint: str = Field(pattern=r"^https://", max_length=1000)
    keys: Keys


@router.post("/subscribe", status_code=204)
async def subscribe(body: SubIn, user: CurrentUser, db: DbSession) -> None:
    row = await db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )
    if row is None:
        db.add(
            PushSubscription(
                user_id=user.id,
                endpoint=body.endpoint,
                p256dh=body.keys.p256dh,
                auth=body.keys.auth,
            )
        )
    else:  # тот же браузер, другой аккаунт или новые ключи
        row.user_id, row.p256dh, row.auth = user.id, body.keys.p256dh, body.keys.auth
    await db.commit()


class UnsubIn(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.post("/unsubscribe", status_code=204)
async def unsubscribe(body: UnsubIn, user: CurrentUser, db: DbSession) -> None:
    await db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id
        )
    )
    await db.commit()


@router.get("/status")
async def status(user: CurrentUser, db: DbSession) -> dict:
    n = len(
        list(
            await db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user.id))
        )
    )
    return {"devices": n}
