from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.garage.models import Vehicle
from app.notifications.service import notify
from app.recalls.models import RecallNotice
from app.recalls.source import get_recall_source


async def check_all(db: AsyncSession) -> int:
    """Пройти по машинам в гаражах и сообщить о новых кампаниях. Один раз на машину и кампанию."""
    src = get_recall_source()
    seen = {(n.vehicle_id, n.recall_id) for n in await db.scalars(select(RecallNotice))}
    rows = await db.execute(
        select(Vehicle, User)
        .join(User, User.id == Vehicle.user_id)
        .where(Vehicle.make.is_not(None), User.is_blocked.is_(False))
    )
    sent = 0
    for v, user in rows:
        for r in await src.find(v.make, v.model, v.year):
            if (v.id, r.id) in seen:
                continue
            db.add(RecallNotice(vehicle_id=v.id, recall_id=r.id))
            name = v.title or " ".join(x for x in (v.make, v.model) if x)
            await notify(
                db,
                user,
                "recall",
                f"{name}: отзывная кампания",
                f"{r.title}. {r.description} Обратитесь к официальному дилеру, работы бесплатные.",
                f"/garage/{v.id}",
            )
            sent += 1
    await db.commit()
    return sent
