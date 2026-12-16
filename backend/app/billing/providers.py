"""Платёжные провайдеры. Сейчас есть только тестовый; ЮKassa и Robokassa
подключаются как ещё одна реализация PaymentProvider."""

from dataclasses import dataclass
from typing import Protocol

from app.billing.models import Payment


@dataclass
class CreatedPayment:
    provider_payment_id: str
    confirmation_url: str


class PaymentProvider(Protocol):
    name: str

    async def create(self, payment: Payment, description: str, return_url: str) -> CreatedPayment:
        """Создать платёж у провайдера и вернуть ссылку на оплату."""
        ...


class FakeProvider:
    """Для разработки: «оплата» подтверждается запросом на /api/payments/fake/{id}/succeed."""

    name = "fake"

    async def create(self, payment: Payment, description: str, return_url: str) -> CreatedPayment:
        return CreatedPayment(
            provider_payment_id=f"fake-{payment.id}",
            confirmation_url=f"/api/payments/fake/{payment.id}/succeed",
        )


def get_provider() -> PaymentProvider:
    return FakeProvider()
