"""Фоновый обработчик: проверка отслеживаемых деталей и напоминания о ТО.

Запуск: python -m app.worker          (бесконечный цикл)
        python -m app.worker --once   (один проход, удобно для cron)
"""

import argparse
import asyncio
import logging

from app import models as _models  # noqa: F401  регистрирует все модели
from app.accounting.service import send_reminders as tax_reminders
from app.budget.service import send_alerts
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.redis import redis_client
from app.garage.service_book import send_reminders
from app.recalls.service import check_all as check_recalls
from app.reliability.service import refresh as reliability_refresh
from app.stock.service import auto_reorder as stock_auto_reorder
from app.tips.service import send_tips
from app.watches.service import check_watches

log = logging.getLogger("sourex.worker")


async def run_once() -> dict:
    result = {}
    async with SessionLocal() as db:
        result["reliability"] = len(await reliability_refresh(db, redis_client))
    async with SessionLocal() as db:
        result["watches"] = await check_watches(db, redis_client)
    async with SessionLocal() as db:
        result["service_reminders"] = await send_reminders(db)
    async with SessionLocal() as db:
        result["season_tips"] = await send_tips(db)
    async with SessionLocal() as db:
        result["budget_alerts"] = await send_alerts(db, redis_client)
    async with SessionLocal() as db:
        result["recalls"] = await check_recalls(db)
    async with SessionLocal() as db:
        result["stock_reorder"] = await stock_auto_reorder(db, redis_client)
    async with SessionLocal() as db:
        result["tax_reminders"] = await tax_reminders(db, redis_client)
    return result


async def main(once: bool) -> None:
    interval = get_settings().worker_interval_minutes * 60
    while True:
        try:
            log.info("worker pass: %s", await run_once())
        except Exception:
            log.exception("worker pass failed")
        if once:
            return
        await asyncio.sleep(interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--once", action="store_true")
    asyncio.run(main(p.parse_args().once))
