"""Отправка писем. Сменный бэкенд: console для разработки, smtp для продакшена."""

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

import anyio

from app.core.config import get_settings

log = logging.getLogger("sourex.mail")


class Mailer(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))
        log.warning("MAIL to=%s subject=%s\n%s", to, subject, body)


class SmtpMailer:
    async def send(self, to: str, subject: str, body: str) -> None:
        s = get_settings()
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
        msg.set_content(body)

        def _send() -> None:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15) as smtp:
                smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)

        await anyio.to_thread.run_sync(_send)


_mailer: Mailer | None = None


def get_mailer() -> Mailer:
    global _mailer
    if _mailer is None:
        _mailer = SmtpMailer() if get_settings().mail_backend == "smtp" else ConsoleMailer()
    return _mailer
