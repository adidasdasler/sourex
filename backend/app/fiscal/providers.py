"""Онлайн-касса. Облачную кассу ЮKassa или Robokassa подключим реализацией FiscalProvider."""

import logging
from typing import Protocol

from app.core.config import get_settings
from app.fiscal.models import Receipt

log = logging.getLogger("sourex.fiscal")


class FiscalProvider(Protocol):
    name: str

    async def send(self, receipt: Receipt) -> str:
        """Отправить чек, вернуть его номер у провайдера."""
        ...


class LogFiscal:
    """Ничего не отправляет: пишет чек в журнал. Для разработки и до выбора кассы."""

    name = "log"

    async def send(self, receipt: Receipt) -> str:
        log.info(
            "RECEIPT %s %s %s ₽ to=%s", receipt.stage, receipt.id, receipt.total, receipt.email
        )
        return f"log-{receipt.id}"


def get_fiscal() -> FiscalProvider:
    name = get_settings().fiscal_provider
    if name == "log":
        return LogFiscal()
    raise RuntimeError(f"Неизвестная касса: {name}")
