"""Сезонные подсказки: по дате и по машинам в гараже клиента."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.garage.models import Vehicle
from app.notifications.service import notify
from app.tips.models import TipSent


@dataclass(frozen=True)
class Tip:
    id: str
    start: tuple[int, int]  # (месяц, день)
    end: tuple[int, int]
    title: str
    body: str
    # для подсказок про конкретную машину: вернуть текст или None, если не подходит
    for_vehicle: Callable[[Vehicle, date], str | None] | None = None
    link: str | None = None  # куда вести: например, запись на шиномонтаж


def _older_than(years: int) -> Callable[[Vehicle, date], str | None]:
    def check(v: Vehicle, today: date) -> str | None:
        if v.year and today.year - v.year >= years:
            name = v.title or " ".join(filter(None, [v.make, v.model])) or "машине"
            return f"{name}: {today.year - v.year} лет"
        return None

    return check


TIPS = [
    Tip(
        "winter_tires",
        (10, 1),
        (11, 20),
        "Пора на зимнюю резину",
        "Переобуваться стоит, когда днём стабильно ниже +5 °C. Проверьте глубину протектора "
        "зимних шин: для зимы нужно не меньше 4 мм.",
        link="/services?kind=tires",
    ),
    Tip(
        "winter_washer",
        (10, 15),
        (12, 31),
        "Незамерзайка и щётки",
        "Залейте незамерзающую жидкость до первых морозов и проверьте щётки: если оставляют "
        "полосы, лучше заменить сейчас.",
    ),
    Tip(
        "battery_cold",
        (10, 15),
        (12, 15),
        "Проверьте аккумулятор перед морозами",
        "Аккумуляторы обычно служат 4–6 лет. Если ваш старше, проверьте его в сервисе "
        "до холодов, чтобы утром машина завелась.",
        _older_than(4),
    ),
    Tip(
        "summer_tires",
        (3, 25),
        (5, 10),
        "Пора на летнюю резину",
        "Меняйте, когда днём стабильно выше +7 °C и ночные заморозки прошли.",
        link="/services?kind=tires",
    ),
    Tip(
        "summer_ac",
        (4, 15),
        (6, 15),
        "Подготовьте кондиционер к жаре",
        "Перед летом стоит поменять салонный фильтр и проверить заправку кондиционера.",
    ),
]


def _in_window(tip: Tip, today: date) -> bool:
    md = (today.month, today.day)
    return tip.start <= md <= tip.end


async def tips_for(
    db: AsyncSession, user: User, today: date | None = None
) -> list[tuple[Tip, list[str]]]:
    today = today or datetime.now(UTC).date()
    vehicles = list(await db.scalars(select(Vehicle).where(Vehicle.user_id == user.id)))
    result = []
    for tip in TIPS:
        if not _in_window(tip, today):
            continue
        if tip.for_vehicle is None:
            result.append((tip, []))
            continue
        notes = [n for v in vehicles if (n := tip.for_vehicle(v, today))]
        if notes:
            result.append((tip, notes))
    return result


async def send_tips(db: AsyncSession, today: date | None = None) -> int:
    """Разослать актуальные подсказки клиентам с машинами в гараже. Каждую — один раз за сезон."""
    today = today or datetime.now(UTC).date()
    users = list(
        await db.scalars(
            select(User)
            .where(User.is_blocked.is_(False))
            .where(User.id.in_(select(Vehicle.user_id)))
        )
    )
    sent = 0
    for user in users:
        already = set(await db.scalars(select(TipSent.tip_key).where(TipSent.user_id == user.id)))
        fresh = [
            (tip, notes)
            for tip, notes in await tips_for(db, user, today)
            if f"{tip.id}:{today.year}" not in already
        ]
        if not fresh:
            continue
        lines = []
        for tip, notes in fresh:
            lines.append(f"• {tip.title}. {tip.body}" + (f" ({'; '.join(notes)})" if notes else ""))
            db.add(TipSent(user_id=user.id, tip_key=f"{tip.id}:{today.year}"))
        title = fresh[0][0].title if len(fresh) == 1 else "Сезонные советы для вашей машины"
        await notify(db, user, "season_tip", title, "\n".join(lines), link="/cabinet?tab=garage")
        sent += 1
    await db.commit()
    return sent
