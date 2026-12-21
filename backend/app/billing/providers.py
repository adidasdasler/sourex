"""Платёжные провайдеры. Сейчас есть только тестовый; ЮKassa и Robokassa
подключаются как ещё одна реализация PaymentProvider."""

from dataclasses import dataclass
from typing import Protocol

from app.billing.models import Payment
from app.core.config import get_settings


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


class PaymentsUnavailable(Exception):
    """Онлайн-оплата не подключена: на рабочем сервере тестовую оплату не показываем."""


def get_provider() -> PaymentProvider:
    s = get_settings()
    if s.env not in ("dev", "test"):
        # Настоящий провайдер (Робокасса или другой) появится здесь по payment_provider.
        raise PaymentsUnavailable
    return FakeProvider()
