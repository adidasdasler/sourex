from fastapi import APIRouter
from pydantic import BaseModel

from app.auth.deps import CurrentUser
from app.core.deps import DbSession
from app.tips.service import tips_for

router = APIRouter(tags=["tips"])


class TipOut(BaseModel):
    id: str
    title: str
    body: str
    notes: list[str]
    link: str | None = None


@router.get("/tips")
async def tips(user: CurrentUser, db: DbSession) -> list[TipOut]:
    """Сезонные подсказки, актуальные сегодня."""
    return [
        TipOut(id=t.id, title=t.title, body=t.body, notes=notes, link=t.link)
        for t, notes in await tips_for(db, user)
    ]
