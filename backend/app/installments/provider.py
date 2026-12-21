"""Рассрочка. Банк платит магазину сразу всю сумму, покупатель платит банку частями,
поэтому провайдер рассрочки — это ещё один PaymentProvider с расчётом графика.
Сейчас демо-заглушка; банк подключим реализацией InstallmentProvider."""

from dataclasses import dataclass
from typing import Protocol

from app.billing.models import Payment
from app.billing.providers import CreatedPayment, PaymentProvider
from app.core.config import get_settings


@dataclass
class Plan:
    parts: int
    every_days: int
    first: int  # первый платёж сейчас
    part: int  # остальные платежи
    overpay: int  # переплата покупателя, ₽
    title: str


class InstallmentProvider(PaymentProvider, Protocol):
    title: str
    min_amount: int
    max_amount: int

    def plans(self, amount: int) -> list[Plan]: ...


class DemoInstallments:
    """Как «оплата частями»: 4 платежа раз в 2 недели без переплаты (комиссию платит
    магазин). Оплата подтверждается так же, как у тестового провайдера."""

    name = "fake"  # подтверждается тестовым эндпоинтом
    title = "Оплата частями (демо)"
    min_amount = 1000
    max_amount = 150_000

    def plans(self, amount: int) -> list[Plan]:
        if not self.min_amount <= amount <= self.max_amount:
            return []
        part = amount // 4
        first = amount - part * 3
        return [Plan(4, 14, first, part, 0, "4 платежа раз в 2 недели")]

    async def create(self, payment: Payment, description: str, return_url: str) -> CreatedPayment:
        return CreatedPayment(
            provider_payment_id=f"fake-inst-{payment.id}",
            confirmation_url=f"/api/payments/fake/{payment.id}/succeed",
        )


def get_installments() -> InstallmentProvider | None:
    s = get_settings()
    if s.installments == "demo" and s.env in ("dev", "test"):
        return DemoInstallments()
    return None
