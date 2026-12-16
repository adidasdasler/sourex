from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.recognition.articles import extract_articles

router = APIRouter(prefix="/recognize", tags=["recognize"])


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class Candidates(BaseModel):
    text: str
    candidates: list[str]


@router.post("/text")
async def from_text(body: TextIn) -> Candidates:
    """Артикулы из произвольного текста — например, из голосового ввода в браузере."""
    return Candidates(text=body.text, candidates=extract_articles(body.text))
