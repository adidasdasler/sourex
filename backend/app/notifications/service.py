import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.notifications.mailer import get_mailer
from app.notifications.models import Notification

log = logging.getLogger("sourex.notify")


async def notify(
    db: AsyncSession,
    user: User,
    kind: str,
    title: str,
    body: str,
    link: str | None = None,
    email: bool = True,
) -> Notification:
    """Уведомление в кабинете и, если нужно, письмо. Коммит делает вызывающий."""
    n = Notification(user_id=user.id, kind=kind, title=title, body=body, link=link)
    db.add(n)
    if email:
        text = body + (f"\n\nПодробнее: https://sourex.ru{link}" if link else "")
        try:
            await get_mailer().send(user.email, f"Sourex: {title}", text)
        except Exception:  # письмо не должно ронять фоновую задачу
            log.exception("mail to %s failed", user.email)
    return n
