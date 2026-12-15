from dataclasses import asdict

from fastapi import APIRouter

from app.delivery.providers import get_delivery

router = APIRouter(prefix="/delivery", tags=["delivery"])


@router.get("/points")
async def points(city: str = "") -> dict:
    d = get_delivery()
    quote_price = None
    pts = await d.points(city)
    if pts:
        quote_price = (await d.quote(pts[0].id)).price
    return {
        "provider": d.name,
        "title": d.title,
        "price": quote_price,
        "points": [asdict(p) for p in pts],
    }
