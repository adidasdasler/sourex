from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser
from app.core.config import get_settings
from app.core.deps import RedisDep
from app.recognition.articles import extract_articles
from app.recognition.ocr import OcrUnavailable, get_ocr

router = APIRouter(prefix="/recognize", tags=["recognize"])

MAX_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png"}


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class Candidates(BaseModel):
    text: str
    candidates: list[str]


@router.get("/status")
async def status() -> dict:
    return {
        "photo": get_settings().ocr_provider == "yandex"
        and bool(get_settings().yandex_vision_api_key)
    }


@router.post("/text")
async def from_text(body: TextIn) -> Candidates:
    """Артикулы из произвольного текста — например, из голосового ввода в браузере."""
    return Candidates(text=body.text, candidates=extract_articles(body.text))


@router.post("/photo")
async def from_photo(
    user: CurrentUser, redis: RedisDep, file: Annotated[UploadFile, File()]
) -> Candidates:
    """Распознать артикул на фото детали или шильдика."""
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "Нужна фотография в формате JPEG или PNG")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Фото больше 5 МБ")
    key = f"ocr:{user.id}"
    if await redis.incr(key) > get_settings().ocr_daily_limit_per_user:
        raise HTTPException(429, "Лимит распознаваний на сегодня исчерпан")
    await redis.expire(key, 86400)
    try:
        text = await get_ocr().recognize(data, file.content_type)
    except OcrUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return Candidates(text=text[:2000], candidates=extract_articles(text))
