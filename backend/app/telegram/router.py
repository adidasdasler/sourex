"""Telegram-бот: уведомления в чат и быстрый поиск цены по артикулу."""

import secrets
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.auth.deps import AdminUser, CurrentUser
from app.auth.models import User
from app.catalog import service as catalog
from app.catalog.access import can_see_prices
from app.core.config import get_settings
from app.core.deps import DbSession, RedisDep
from app.recognition.articles import extract_articles
from app.suppliers.base import SupplierError
from app.suppliers.registry import get_supplier
from app.telegram.bot import get_messenger
from app.telegram.models import TelegramLink

router = APIRouter(tags=["telegram"])

LINK_TTL = 15 * 60
HELP = (
    "Я бот Sourex. Пришлите артикул, например OC90, и я покажу лучшие цены. "
    "Сюда же будут приходить уведомления: о снижении цены, ТО и заказах."
)


@router.get("/telegram/link")
async def link(user: CurrentUser, db: DbSession, redis: RedisDep) -> dict:
    """Ссылка на бота для привязки аккаунта (действует 15 минут)."""
    s = get_settings()
    linked = await db.get(TelegramLink, user.id) is not None
    if not (s.telegram_bot_token and s.telegram_bot_username):
        return {"enabled": False, "linked": linked, "url": None}
    token = secrets.token_urlsafe(12)
    await redis.set(f"tg:link:{token}", str(user.id), ex=LINK_TTL)
    return {
        "enabled": True,
        "linked": linked,
        "url": f"https://t.me/{s.telegram_bot_username}?start={token}",
    }


@router.delete("/telegram/link", status_code=204)
async def unlink(user: CurrentUser, db: DbSession) -> None:
    await db.execute(delete(TelegramLink).where(TelegramLink.user_id == user.id))
    await db.commit()


async def _price_reply(db, redis, user: User | None, text: str) -> str:
    codes = extract_articles(text, limit=1)
    if not codes:
        return HELP
    code = codes[0]
    supplier = get_supplier()
    try:
        brands = await catalog.search_brands(redis, supplier, code)
        if not brands:
            return f"По артикулу {code} ничего не нашли."
        b = brands[0]
        offers = await catalog.search_offers(redis, supplier, b.brand, b.code)
    except SupplierError:
        return "Поставщик сейчас не отвечает, попробуйте позже."
    url = f"https://sourex.ru/search?code={b.code}&brand={b.brand}"
    originals = sorted(
        (o for o in offers if not o.is_cross and o.amount > 0), key=lambda o: o.price
    )
    if not originals:
        return f"{b.brand} {b.code}: сейчас нет в наличии.\n{url}"
    if not await can_see_prices(db, user):
        return (
            f"{b.brand} {b.code} есть в наличии: {len(originals)} предложений. "
            f"Оптовые цены видны с подпиской Sourex, от 299 ₽ в сутки.\n{url}"
        )
    lines = [f"{b.brand} {b.code} {originals[0].name}"]
    for o in originals[:3]:
        lines.append(f"• {int(catalog.sell_price(o.price))} ₽ · {o.warehouse} · {o.amount} шт.")
    return "\n".join([*lines, url])


@router.post("/telegram/webhook/{secret}")
async def webhook(secret: str, request: Request, db: DbSession, redis: RedisDep) -> dict:
    s = get_settings()
    if not s.telegram_webhook_secret or secret != s.telegram_webhook_secret:
        raise HTTPException(404)
    update = await request.json()
    msg = update.get("message") or {}
    chat_id = str((msg.get("chat") or {}).get("id") or "")
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return {"ok": True}
    bot = get_messenger()
    link_row = await db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat_id))
    if text.startswith("/start"):
        token = text.removeprefix("/start").strip()
        user_id = await redis.getdel(f"tg:link:{token}") if token else None
        if not user_id:
            await bot.send(
                chat_id,
                HELP + "\n\nЧтобы получать уведомления, откройте ссылку из кабинета на сайте.",
            )
            return {"ok": True}
        user = await db.get(User, uuid.UUID(user_id))
        await db.execute(
            delete(TelegramLink).where(
                (TelegramLink.user_id == user.id) | (TelegramLink.chat_id == chat_id)
            )
        )
        db.add(TelegramLink(user_id=user.id, chat_id=chat_id))
        await db.commit()
        await bot.send(chat_id, f"Готово, аккаунт {user.email} привязан. " + HELP)
        return {"ok": True}
    if text.startswith("/stop"):
        if link_row:
            await db.delete(link_row)
            await db.commit()
        await bot.send(chat_id, "Больше не присылаю уведомления. Поиск цен работает как раньше.")
        return {"ok": True}
    user = await db.get(User, link_row.user_id) if link_row else None
    await bot.send(chat_id, await _price_reply(db, redis, user, text))
    return {"ok": True}


class ChannelPostIn(BaseModel):
    text: str = Field(min_length=5, max_length=4000)


@router.post("/admin/telegram/post", status_code=204)
async def channel_post(body: ChannelPostIn, _: AdminUser) -> None:
    """Пост в канал с горячими ценами и подсказками по ТО."""
    channel = get_settings().telegram_channel_id
    if not channel:
        raise HTTPException(409, "Канал не настроен")
    await get_messenger().send(channel, body.text)
