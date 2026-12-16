"""Калькулятор «сколько стоит содержать машину»: бесплатная страница для привлечения клиентов.

Цены ориентировочные (типичный опт по классу машины), их легко поправить в CLASSES.
"""

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.billing.models import Tariff
from app.core.config import get_settings
from app.core.deps import DbSession

router = APIRouter(prefix="/calculator", tags=["calculator"])

CLASSES = {
    "economy": "Эконом: Lada, Kia Rio, Hyundai Solaris, VW Polo",
    "middle": "Средний: Skoda Octavia, Toyota Camry, Kia Sportage",
    "premium": "Премиум: BMW, Mercedes-Benz, Audi, Lexus",
}

# работа, интервал км, интервал месяцев, оптовая цена деталей по классам
ITEMS = [
    ("Масло и масляный фильтр", 10000, 12, (3200, 4800, 9000)),
    ("Воздушный фильтр", 20000, 24, (450, 800, 1800)),
    ("Салонный фильтр", 15000, 12, (400, 700, 1500)),
    ("Свечи зажигания", 30000, 36, (1200, 2400, 5000)),
    ("Тормозная жидкость", 40000, 24, (450, 600, 900)),
    ("Ремень ГРМ с роликами", 60000, 48, (4500, 9000, 18000)),
    ("Передние тормозные колодки", 30000, None, (1800, 3200, 7000)),
    ("Передние тормозные диски", 60000, None, (4500, 7500, 16000)),
    ("Щётки стеклоочистителя", None, 12, (900, 1500, 3000)),
    ("Аккумулятор", None, 60, (6500, 9000, 16000)),
]


PREMIUM_MAKES = {
    "BMW",
    "MERCEDES-BENZ",
    "MERCEDES",
    "AUDI",
    "LEXUS",
    "PORSCHE",
    "VOLVO",
    "LAND ROVER",
    "INFINITI",
    "JAGUAR",
    "GENESIS",
}
MIDDLE_MAKES = {"TOYOTA", "SKODA", "MAZDA", "NISSAN", "HONDA", "MITSUBISHI", "SUBARU", "FORD"}


def car_class_for(make: str | None) -> str:
    m = (make or "").upper()
    if m in PREMIUM_MAKES:
        return "premium"
    if m in MIDDLE_MAKES:
        return "middle"
    return "economy"


def typical_cost(title: str, car_class: str) -> int | None:
    """Типичная цена деталей для работы сервисной книжки (по началу названия)."""
    idx = list(CLASSES).index(car_class)
    t = title.lower()
    keys = [
        ("масл", 0),
        ("воздушн", 1),
        ("салонн", 2),
        ("свеч", 3),
        ("тормозная жидк", 4),
        ("грм", 5),
        ("колодк", 6),
        ("диск", 7),
        ("щётк", 8),
        ("щетк", 8),
        ("аккумулятор", 9),
    ]
    for k, i in keys:
        if k in t:
            return ITEMS[i][3][idx]
    return None


class Line(BaseModel):
    title: str
    per_year: float
    price: int  # наша цена за раз
    retail_price: int
    year_cost: int
    year_retail: int


class CalcOut(BaseModel):
    car_class: str
    mileage_per_year: int
    lines: list[Line]
    total: int  # в год по оптовым ценам
    retail_total: int
    savings: int
    subscription: int  # годовая подписка
    net_savings: int  # выгода за вычетом подписки
    classes: dict[str, str]
    retail_markup_percent: float


@router.get("")
async def calculate(
    db: DbSession,
    car_class: str = Query(default="economy", pattern="^(economy|middle|premium)$"),
    mileage_per_year: int = Query(default=15000, ge=1000, le=200000),
) -> CalcOut:
    idx = list(CLASSES).index(car_class)
    markup = get_settings().retail_markup_percent
    lines = []
    for title, km, months, prices in ITEMS:
        per_year = max(mileage_per_year / km if km else 0, 12 / months if months else 0)
        price = prices[idx]
        retail = round(price * (1 + markup / 100))
        lines.append(
            Line(
                title=title,
                per_year=round(per_year, 2),
                price=price,
                retail_price=retail,
                year_cost=round(price * per_year),
                year_retail=round(retail * per_year),
            )
        )
    total = sum(x.year_cost for x in lines)
    retail_total = sum(x.year_retail for x in lines)
    year = await db.get(Tariff, "12m")
    sub = year.price if year else 0
    return CalcOut(
        car_class=car_class,
        mileage_per_year=mileage_per_year,
        lines=lines,
        total=total,
        retail_total=retail_total,
        savings=retail_total - total,
        subscription=sub,
        net_savings=retail_total - total - sub,
        classes=CLASSES,
        retail_markup_percent=markup,
    )
