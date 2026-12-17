"""Бюджет на машину: прогноз плановых трат по сервисной книжке и предупреждения о крупных."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.calculator.router import car_class_for, typical_cost
from app.garage import service_book
from app.garage.models import Vehicle
from app.notifications.service import notify

KM_PER_YEAR = 15000  # если не знаем, сколько машина ездит
BIG_COST = 5000  # о таких тратах предупреждаем заранее
ALERT_DAYS = 90


@dataclass
class Planned:
    task_id: str
    title: str
    due: date
    cost: int | None
    overdue: bool


def _next_due(task, mileage: int | None, today: date) -> date | None:
    st = service_book.task_state(task, mileage, today)
    dates = []
    if st.due_date:
        dates.append(st.due_date)
    km_left = st.km_left
    if km_left is None and task.interval_km and mileage is not None and not st.due_date:
        # история неизвестна: считаем, что работу делали на последнем «круглом» пробеге
        km_left = task.interval_km - mileage % task.interval_km
    if km_left is not None:
        dates.append(today + timedelta(days=round(km_left / KM_PER_YEAR * 365)))
    if not dates and task.interval_months:
        dates.append(today + timedelta(days=30))  # ничего не знаем: ближайший месяц
    return min(dates) if dates else None


def _step(task) -> timedelta | None:
    steps = []
    if task.interval_months:
        steps.append(timedelta(days=round(task.interval_months * 30.4)))
    if task.interval_km:
        steps.append(timedelta(days=round(task.interval_km / KM_PER_YEAR * 365)))
    return min(steps) if steps else None


async def forecast(
    db: AsyncSession,
    v: Vehicle,
    months: int = 12,
    today: date | None = None,
    tasks: list | None = None,
) -> list[Planned]:
    today = today or datetime.now(UTC).date()
    until = today + timedelta(days=round(months * 30.4))
    cls = car_class_for(v.make)
    out = []
    if tasks is None:
        tasks = await service_book.tasks_of(db, v)
    for t in tasks:
        due = _next_due(t, v.mileage_km, today)
        step = _step(t)
        if due is None or step is None:
            continue
        cost = typical_cost(t.title, cls)
        first = True
        while due <= until:
            overdue = due < today
            out.append(Planned(str(t.id), t.title, max(due, today), cost, overdue and first))
            due = max(due, today) + step
            first = False
    out.sort(key=lambda p: p.due)
    return out


def _rub(n: int) -> str:
    return f"{n:,} ₽".replace(",", "\u00a0")


async def send_alerts(db: AsyncSession, redis: Redis) -> int:
    """«Через 3 месяца ГРМ, отложите 9 000 ₽»: один раз на каждую крупную работу."""
    sent = 0
    today = datetime.now(UTC).date()
    for v in await db.scalars(select(Vehicle)):
        for p in await forecast(db, v, months=4, today=today):
            if not p.cost or p.cost < BIG_COST or p.overdue:
                continue
            days = (p.due - today).days
            if days > ALERT_DAYS or days < 14:
                continue
            key = f"budget:alert:{p.task_id}:{p.due:%Y%m}"
            if not await redis.set(key, "1", ex=200 * 86400, nx=True):
                continue
            user = await db.get(User, v.user_id)
            name = v.title or " ".join(x for x in [v.make, v.model] if x) or "машина"
            months = max(1, round(days / 30))
            await notify(
                db,
                user,
                "budget",
                f"{name}: через {months} мес. {p.title.lower()}",
                f"Примерно {_rub(p.cost)} по нашим ценам. Если откладывать "
                f"по {_rub(-(-p.cost // months))} в месяц, к сроку будет готово.",
                f"/garage/{v.id}",
            )
            sent += 1
    await db.commit()
    return sent
