"""Доставка. Сменный модуль: сейчас заглушка с фиксированной ценой и тестовыми ПВЗ.
Когда решится логистика, сюда встанут СДЭК (через АвтоЕвро или свой договор)
и Яндекс Доставка для срочных заказов по Москве."""

from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True, slots=True)
class PickupPoint:
    id: str
    city: str
    address: str
    hours: str


@dataclass(frozen=True, slots=True)
class DeliveryQuote:
    price: int  # ₽
    days_min: int
    days_max: int


class DeliveryProvider(Protocol):
    name: str
    title: str

    async def points(self, city: str) -> list[PickupPoint]: ...

    async def quote(self, point_id: str, weight_kg: float | None = None) -> DeliveryQuote: ...


_STUB_POINTS = [
    PickupPoint("msk-1", "Москва", "ул. Тверская, 1 (тестовый ПВЗ)", "10:00–21:00"),
    PickupPoint("msk-2", "Москва", "Ленинский пр-т, 30 (тестовый ПВЗ)", "09:00–20:00"),
    PickupPoint("prm-1", "Пермь", "ул. Ленина, 50 (тестовый ПВЗ)", "10:00–20:00"),
]


class StubDelivery:
    name = "stub"
    title = "Пункт выдачи"
    max_days = 3  # от склада поставщика до пункта выдачи, для честной даты

    async def points(self, city: str) -> list[PickupPoint]:
        city = city.strip().lower()
        return [p for p in _STUB_POINTS if not city or p.city.lower() == city]

    async def quote(self, point_id: str, weight_kg: float | None = None) -> DeliveryQuote:
        if point_id not in {p.id for p in _STUB_POINTS}:
            raise ValueError("Пункт выдачи не найден")
        return DeliveryQuote(price=get_settings().stub_delivery_price, days_min=1, days_max=3)

    def point(self, point_id: str) -> PickupPoint | None:
        return next((p for p in _STUB_POINTS if p.id == point_id), None)


def get_delivery() -> StubDelivery:
    return StubDelivery()
