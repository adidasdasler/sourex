"""Яндекс Доставка (экспресс, B2B API v2): оценка цены и заявка на курьера.
Документация: yandex.ru/support/delivery-profile/ru/api/express/openapi/
Токен — в SOUREX_YANDEX_DELIVERY_TOKEN, в чат не присылать."""

import uuid
from dataclasses import dataclass

import httpx

BASE_URL = "https://b2b.taxi.yandex.net/b2b/cargo/integration/v2"


class YandexError(Exception):
    pass


@dataclass
class Contact:
    name: str
    phone: str


class YandexDelivery:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {token}", "Accept-Language": "ru"},
            timeout=15.0,
            transport=transport,
        )

    async def _post(self, path: str, body: dict, params: dict | None = None) -> dict:
        try:
            r = await self._http.post(path, json=body, params=params)
        except httpx.HTTPError as e:
            raise YandexError("Яндекс Доставка не отвечает") from e
        if r.status_code >= 400:
            try:
                msg = r.json().get("message") or r.text
            except ValueError:
                msg = r.text
            if r.status_code == 400 and "address" in r.text:
                msg = "Яндекс не нашёл адрес: проверьте город, улицу и дом"
            raise YandexError(str(msg)[:300])
        return r.json()

    @staticmethod
    def _item(weight_kg: float) -> dict:
        return {
            "quantity": 1,
            "weight": round(max(weight_kg, 0.5), 2),
            "size": {"length": 0.5, "width": 0.4, "height": 0.3},
        }

    async def check_price(self, src: str, dst: str, weight_kg: float = 3) -> int:
        """Цена курьера от src до dst, ₽ (округляем вверх)."""
        data = await self._post(
            "/check-price",
            {
                "items": [self._item(weight_kg)],
                "route_points": [{"fullname": src}, {"fullname": dst}],
                "requirements": {"taxi_class": "courier"},
            },
        )
        return int(-(-float(data["price"]) // 1))

    async def create_claim(
        self,
        src: str,
        dst: str,
        sender: Contact,
        recipient: Contact,
        title: str,
        comment: str,
        weight_kg: float = 3,
    ) -> str:
        """Заявка на курьера. Возвращает id заявки; её ещё нужно подтвердить (accept)."""
        item = {
            **self._item(weight_kg),
            "title": title[:200],
            "cost_value": "0",
            "cost_currency": "RUB",
            "pickup_point": 1,
            "dropoff_point": 2,
        }
        data = await self._post(
            "/claims/create",
            {
                "items": [item],
                "route_points": [
                    {
                        "point_id": 1,
                        "visit_order": 1,
                        "type": "source",
                        "contact": {"name": sender.name, "phone": sender.phone},
                        "address": {"fullname": src, "comment": comment[:300]},
                    },
                    {
                        "point_id": 2,
                        "visit_order": 2,
                        "type": "destination",
                        "contact": {"name": recipient.name, "phone": recipient.phone},
                        "address": {"fullname": dst},
                    },
                ],
                "client_requirements": {"taxi_class": "courier"},
                "comment": comment[:300],
            },
            params={"request_id": str(uuid.uuid4())},
        )
        return data["id"]
