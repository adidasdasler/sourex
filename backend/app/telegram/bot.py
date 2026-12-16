"""Отправка сообщений в Telegram. Сменная реализация: без токена бот выключен."""

import logging
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("sourex.telegram")


class Messenger(Protocol):
    enabled: bool

    async def send(self, chat_id: str, text: str) -> None: ...


class DisabledMessenger:
    enabled = False

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []  # для тестов и разработки

    async def send(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))
        log.info("TELEGRAM (off) to=%s: %s", chat_id, text)


class TelegramMessenger:
    enabled = True

    def __init__(self, token: str) -> None:
        self._url = f"https://api.telegram.org/bot{token}"
        self._http = httpx.AsyncClient(timeout=10)

    async def send(self, chat_id: str, text: str) -> None:
        r = await self._http.post(
            f"{self._url}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        )
        if r.status_code != 200:
            log.warning("telegram send failed %s: %s", r.status_code, r.text[:200])


_messenger: Messenger | None = None


def get_messenger() -> Messenger:
    global _messenger
    if _messenger is None:
        token = get_settings().telegram_bot_token
        _messenger = TelegramMessenger(token) if token else DisabledMessenger()
    return _messenger
