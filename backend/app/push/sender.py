"""Отправка Web Push. Без ключей VAPID выключена."""

import json
import logging
from typing import Protocol

import anyio

from app.core.config import get_settings

log = logging.getLogger("sourex.push")


class Gone(Exception):
    """Подписка больше не действует (пользователь отключил уведомления)."""


class PushSender(Protocol):
    enabled: bool

    async def send(self, endpoint: str, p256dh: str, auth: str, payload: dict) -> None: ...


class DisabledPush:
    enabled = False

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []

    async def send(self, endpoint: str, p256dh: str, auth: str, payload: dict) -> None:
        self.sent.append((endpoint, payload))


class WebPush:
    enabled = True

    async def send(self, endpoint: str, p256dh: str, auth: str, payload: dict) -> None:
        from pywebpush import WebPushException, webpush

        s = get_settings()

        def _do() -> None:
            webpush(
                subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=s.vapid_private_key,
                vapid_claims={"sub": s.vapid_subject},
                ttl=24 * 3600,
            )

        try:
            await anyio.to_thread.run_sync(_do)
        except WebPushException as e:
            status = getattr(e.response, "status_code", None)
            if status in (404, 410):
                raise Gone() from e
            log.warning("push failed: %s", e)


_sender: PushSender | None = None


def get_push() -> PushSender:
    global _sender
    if _sender is None:
        s = get_settings()
        _sender = WebPush() if s.vapid_private_key and s.vapid_public_key else DisabledPush()
    return _sender
