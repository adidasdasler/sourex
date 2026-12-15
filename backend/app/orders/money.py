"""Схема денег: кто продаёт клиенту и из чего складывается итог.
Сменный модуль, ждёт ответа АвтоЕвро и бухгалтера.

- resale (сейчас): ИП покупает у АвтоЕвро и перепродаёт клиенту; клиент платит ИП.
- agent: ИП — агент покупателя, берёт вознаграждение (service_fee_percent).
- direct: АвтоЕвро продаёт клиенту напрямую, ИП зарабатывает только на подписке.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from app.core.config import get_settings


@dataclass(frozen=True, slots=True)
class MoneyScheme:
    code: str
    title: str
    service_fee_percent: Decimal  # вознаграждение ИП сверх стоимости деталей

    def service_fee(self, subtotal: int) -> int:
        fee = Decimal(subtotal) * self.service_fee_percent / 100
        return int(fee.quantize(Decimal("1"), rounding=ROUND_CEILING))


SCHEMES = {
    "resale": MoneyScheme("resale", "Продажа от ИП", Decimal(0)),
    "agent": MoneyScheme("agent", "Агент покупателя", Decimal(3)),
    "direct": MoneyScheme("direct", "Продажа напрямую от поставщика", Decimal(0)),
}


def get_money_scheme() -> MoneyScheme:
    return SCHEMES[get_settings().money_scheme]
