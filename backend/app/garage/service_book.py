"""Сервисная книжка: регламент ТО, расчёт сроков, напоминания, сборка корзины."""

import calendar
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.catalog import service as catalog
from app.garage.models import ServiceTask, Vehicle
from app.notifications.service import notify
from app.orders import service as orders
from app.suppliers.base import SupplierError
from app.suppliers.registry import get_supplier

log = logging.getLogger("sourex.service_book")

# Типовой регламент для легковой машины. Клиент может поменять интервалы под свою.
DEFAULT_TASKS = [
    ("Масло двигателя и масляный фильтр", 10000, 12),
    ("Воздушный фильтр", 20000, 24),
    ("Салонный фильтр", 15000, 12),
    ("Свечи зажигания", 30000, 36),
    ("Тормозная жидкость", 40000, 24),
    ("Ремень ГРМ", 60000, 48),
]

SOON_KM = 1000
SOON_DAYS = 30


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


@dataclass
class TaskState:
    status: str  # ok / soon / overdue / unknown
    km_left: int | None
    due_date: date | None
    days_left: int | None


def task_state(task: ServiceTask, mileage: int | None, today: date | None = None) -> TaskState:
    today = today or datetime.now(UTC).date()
    km_left = None
    if task.interval_km and task.last_done_km is not None and mileage is not None:
        km_left = task.last_done_km + task.interval_km - mileage
    due_date = days_left = None
    if task.interval_months and task.last_done_at:
        due_date = add_months(task.last_done_at, task.interval_months)
        days_left = (due_date - today).days
    if km_left is None and days_left is None:
        return TaskState("unknown", None, None, None)
    if (km_left is not None and km_left < 0) or (days_left is not None and days_left < 0):
        status = "overdue"
    elif (km_left is not None and km_left <= SOON_KM) or (
        days_left is not None and days_left <= SOON_DAYS
    ):
        status = "soon"
    else:
        status = "ok"
    return TaskState(status, km_left, due_date, days_left)


def default_tasks(vehicle: Vehicle) -> list[ServiceTask]:
    return [
        ServiceTask(
            vehicle_id=vehicle.id, title=t, interval_km=km, interval_months=mo, sort=i, parts=[]
        )
        for i, (t, km, mo) in enumerate(DEFAULT_TASKS)
    ]


async def tasks_of(db: AsyncSession, vehicle: Vehicle) -> list[ServiceTask]:
    rows = await db.scalars(
        select(ServiceTask)
        .where(ServiceTask.vehicle_id == vehicle.id)
        .order_by(ServiceTask.sort, ServiceTask.title)
    )
    return list(rows)


@dataclass
class PartResult:
    brand: str
    code: str
    ok: bool
    message: str


async def collect_to_cart(
    db: AsyncSession, redis: Redis, user: User, tasks: list[ServiceTask]
) -> list[PartResult]:
    """Положить в корзину детали для выбранных работ: по каждому артикулу берём
    самое дешёвое оригинальное предложение, которого хватает по количеству
    (при равной цене — с возвратом и быстрее)."""
    supplier = get_supplier()
    results = []
    for task in tasks:
        for part in task.parts or []:
            brand, code, qty = part["brand"], part["code"], int(part.get("qty") or 1)
            try:
                offers = await catalog.search_offers(redis, supplier, brand, code)
            except SupplierError as e:
                results.append(PartResult(brand, code, False, str(e)))
                continue
            fits = [
                o
                for o in offers
                if not o.is_cross and o.amount >= qty and o.brand.upper() == brand.upper()
            ] or [o for o in offers if not o.is_cross and o.amount >= qty]
            if not fits:
                results.append(PartResult(brand, code, False, "Нет в наличии"))
                continue
            best = min(fits, key=lambda o: (o.price, not o.returnable, o.delivery_days_max or 99))
            try:
                await orders.add_to_cart(db, redis, user, brand, code, best.offer_key, qty)
            except orders.OrderError as e:
                results.append(PartResult(brand, code, False, e.message))
                continue
            results.append(PartResult(brand, code, True, "Добавлено в корзину"))
    return results


async def send_reminders(db: AsyncSession) -> int:
    """Напомнить о работах, срок которых подошёл. Одно письмо на машину,
    повторно — только после того, как работу отметят выполненной."""
    rows = await db.execute(
        select(ServiceTask, Vehicle, User)
        .join(Vehicle, Vehicle.id == ServiceTask.vehicle_id)
        .join(User, User.id == Vehicle.user_id)
        .where(ServiceTask.notified_at.is_(None), User.is_blocked.is_(False))
    )
    due: dict = {}
    for task, vehicle, user in rows:
        st = task_state(task, vehicle.mileage_km)
        if st.status in ("soon", "overdue"):
            due.setdefault((vehicle.id, user.id), (vehicle, user, []))[2].append((task, st))
    now = datetime.now(UTC)
    for vehicle, user, items in due.values():
        car = vehicle.title or " ".join(filter(None, [vehicle.make, vehicle.model])) or "машина"
        lines = []
        for task, st in items:
            when = "пора сейчас" if st.status == "overdue" else _soon_text(st)
            lines.append(f"• {task.title}: {when}")
            task.notified_at = now
        await notify(
            db,
            user,
            "service_due",
            f"Пора на ТО: {car}",
            "Подходит срок работ по сервисной книжке:\n"
            + "\n".join(lines)
            + "\n\nНужные детали можно собрать в корзину одной кнопкой.",
            link=f"/garage/{vehicle.id}",
        )
    await db.commit()
    return len(due)


def _soon_text(st: TaskState) -> str:
    parts = []
    if st.km_left is not None and st.km_left <= SOON_KM:
        parts.append(f"через {st.km_left} км")
    if st.days_left is not None and st.days_left <= SOON_DAYS:
        parts.append(f"через {st.days_left} дн.")
    return " или ".join(parts) or "скоро"
