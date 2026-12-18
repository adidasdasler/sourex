"""Логистика по городам (решено 2026-12-17).

- Пермь: заказ у AutoEuro оформляем на самовывоз со склада в Перми, деталь забирает
  курьер Яндекс Доставки и везёт клиенту.
- Москва: AutoEuro привозит на наш адрес, дальше курьер Яндекса до клиента или
  пункт выдачи (свой СДЭК; пока тестовые ПВЗ).
- Регионы: позже, через свой договор СДЭК.
Цена доставки всегда показывается до оплаты."""

from dataclasses import asdict, dataclass

from app.core.config import get_settings
from app.delivery.providers import DeliveryQuote, PickupPoint, StubDelivery
from app.delivery.yandex import YandexDelivery, YandexError

CITIES = ("Пермь", "Москва")


class DeliveryError(ValueError):
    pass


@dataclass
class Method:
    code: str  # courier / pickup
    title: str
    note: str
    needs_address: bool
    price_from: int | None
    points: list[PickupPoint]


@dataclass
class Quote:
    provider: str  # yandex / stub
    method: str
    price: int
    days_min: int
    days_max: int
    estimated: bool  # True: примерная цена (нет ключа Яндекса)
    point: dict  # что сохраняем в заказ


def _city(city: str) -> str:
    c = next((x for x in CITIES if x.lower() == city.strip().lower()), None)
    if c is None:
        raise DeliveryError("Пока доставляем в Пермь и Москву")
    return c


def origin(city: str) -> str:
    """Откуда забирает курьер: склад AutoEuro в Перми или наш адрес в Москве."""
    return get_settings().delivery_origins.get(city, "")


def yandex() -> YandexDelivery | None:
    t = get_settings().yandex_delivery_token
    return YandexDelivery(t) if t else None


def methods(city: str) -> list[Method]:
    c = _city(city)
    s = get_settings()
    courier_note = (
        "Заберём деталь со склада AutoEuro в Перми и привезём курьером"
        if c == "Пермь"
        else "Привезём курьером Яндекс Доставки в день, когда деталь придёт к нам"
    )
    out = [
        Method(
            "courier",
            "Курьер до двери",
            courier_note,
            True,
            s.courier_stub_prices.get(c),
            [],
        )
    ]
    if c == "Москва":
        stub = StubDelivery()
        pts = [p for p in stub._all() if p.city == c]
        out.append(
            Method("pickup", "Пункт выдачи", "Заберёте сами", False, s.stub_delivery_price, pts)
        )
    return out


async def quote(
    city: str, method: str, point_id: str | None = None, address: str | None = None
) -> Quote:
    c = _city(city)
    s = get_settings()
    if method == "pickup":
        if c != "Москва":
            raise DeliveryError("В этом городе только доставка курьером")
        stub = StubDelivery()
        p = stub.point(point_id or "")
        if p is None or p.city != c:
            raise DeliveryError("Выберите пункт выдачи")
        q: DeliveryQuote = await stub.quote(p.id)
        return Quote("stub", "pickup", q.price, q.days_min, q.days_max, False, {**asdict(p)})
    if method != "courier":
        raise DeliveryError("Неизвестный способ доставки")
    address = (address or "").strip()
    if len(address) < 8:
        raise DeliveryError("Укажите адрес: улица и дом")
    full = address if c.lower() in address.lower() else f"{c}, {address}"
    days = (0, 1) if c == "Пермь" else (1, 2)  # после прихода детали на склад / к нам
    y = yandex()
    src = origin(c)
    if y is None or not src:
        price, estimated = s.courier_stub_prices.get(c, 500), True
    else:
        try:
            price, estimated = await y.check_price(src, full) + s.courier_buffer, False
        except YandexError as e:
            raise DeliveryError(str(e)) from e
    return Quote(
        "yandex",
        "courier",
        price,
        *days,
        estimated,
        {"id": "courier", "city": c, "address": full, "method": "courier", "from": src},
    )
