"""Диагностика по симптомам и расшифровка ошибок OBD: подсказки и детали под машину."""

import re
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.auth.deps import OptionalUser
from app.core.deps import DbSession
from app.diagnosis.knowledge import OBD, SYMPTOMS, match_symptoms
from app.garage.models import Vehicle

router = APIRouter(tags=["diagnosis"])

DISCLAIMER = "Это подсказка, а не диагноз. Точную причину определит сервис."


class CauseOut(BaseModel):
    title: str
    how_often: str
    parts: list[str]


class SymptomOut(BaseModel):
    id: str
    title: str
    urgency: str
    advice: str
    causes: list[CauseOut]


class DiagnosisOut(BaseModel):
    car: str | None
    found: list[SymptomOut]
    obd: list[dict]
    disclaimer: str = DISCLAIMER
    selection_text: str  # готовый текст заявки на подбор под ключ


class DiagnosisIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)
    vehicle_id: uuid.UUID | None = None


def _obd_out(code: str) -> dict | None:
    o = OBD.get(code)
    if o is None:
        return None
    return {
        "code": code,
        "title": o.title,
        "meaning": o.meaning,
        "parts": list(o.parts),
        "urgency": o.urgency,
    }


@router.get("/diagnosis/symptoms")
async def symptoms() -> list[dict]:
    """Готовые варианты для быстрого выбора."""
    return [{"id": s.id, "title": s.title} for s in SYMPTOMS]


@router.post("/diagnosis")
async def diagnose(body: DiagnosisIn, db: DbSession, user: OptionalUser) -> DiagnosisOut:
    car = None
    if body.vehicle_id and user:
        v = await db.get(Vehicle, body.vehicle_id)
        if v and v.user_id == user.id:
            car = v.title or " ".join(str(x) for x in [v.make, v.model, v.year] if x)
    by_id = {s.id: s for s in SYMPTOMS}
    found = [by_id[body.text]] if body.text in by_id else match_symptoms(body.text)
    codes = [c.upper() for c in re.findall(r"\b[PpCcBbUu]\d{4}\b", body.text)]
    obd = [o for c in codes if (o := _obd_out(c))]
    out = [
        SymptomOut(
            id=s.id,
            title=s.title,
            urgency=s.urgency,
            advice=s.advice,
            causes=[
                CauseOut(title=c.title, how_often=c.how_often, parts=list(c.parts))
                for c in s.causes
            ],
        )
        for s in found
    ]
    what = body.text if body.text not in by_id else by_id[body.text].title
    return DiagnosisOut(
        car=car,
        found=out,
        obd=obd,
        selection_text=f"Симптом: {what}. Подберите, пожалуйста, детали для проверки и ремонта.",
    )


@router.get("/obd/{code}")
async def obd(code: str) -> dict:
    code = code.strip().upper()
    o = _obd_out(code)
    if o is None:
        if not re.fullmatch(r"[PCBU]\d{4}", code):
            raise HTTPException(422, "Код ошибки выглядит как P0300: буква и четыре цифры")
        raise HTTPException(
            404, "Такого кода пока нет в нашей базе. Пришлите его в подбор под ключ"
        )
    return {**o, "disclaimer": DISCLAIMER}
