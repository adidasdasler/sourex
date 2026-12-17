from fastapi import APIRouter
from pydantic import BaseModel

from app.installments.provider import get_installments

router = APIRouter(prefix="/installments", tags=["installments"])


class PlanOut(BaseModel):
    parts: int
    every_days: int
    first: int
    part: int
    overpay: int
    title: str


class OfferOut(BaseModel):
    available: bool
    provider: str | None
    plans: list[PlanOut]


@router.get("/offer")
async def offer(amount: int) -> OfferOut:
    p = get_installments()
    plans = p.plans(amount) if p else []
    return OfferOut(
        available=bool(plans),
        provider=p.title if p else None,
        plans=[PlanOut(**pl.__dict__) for pl in plans],
    )
