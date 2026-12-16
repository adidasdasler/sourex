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
    await _extra_channels(db, user, title, body, link)
    return n


async def _extra_channels(db, user: User, title: str, body: str, link: str | None) -> None:
    """Дублируем в Telegram и push, если клиент их подключил. Ошибки не мешают остальному."""
    from sqlalchemy import select

    from app.push.models import PushSubscription
    from app.push.sender import Gone, get_push
    from app.telegram.bot import get_messenger
    from app.telegram.models import TelegramLink

    try:
        tg = await db.get(TelegramLink, user.id)
        if tg:
            url = f"\nhttps://sourex.ru{link}" if link else ""
            await get_messenger().send(tg.chat_id, f"{title}\n{body}{url}")
    except Exception:
        log.exception("telegram to %s failed", user.id)
    push = get_push()
    subs = await db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id))
    for sub in subs:
        try:
            await push.send(
                sub.endpoint,
                sub.p256dh,
                sub.auth,
                {"title": title, "body": body, "url": link or "/"},
            )
        except Gone:
            await db.delete(sub)
        except Exception:
            log.exception("push to %s failed", user.id)
