"""Возвраты: право на возврат считается по правилам поставщика, у которого был заказ."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.orders.models import Order, OrderItem
from app.returns.models import ReturnRequest

REASONS = {
    "defect": "Брак или неисправность",
    "not_fit": "Не подошла",
    "changed_mind": "Передумал",
}
STATUSES = {
    "new": "На рассмотрении",
    "approved": "Одобрен, ждём деталь",
    "rejected": "Отклонён",
    "refunded": "Деньги возвращены",
}
ACTIVE = ("new", "approved", "refunded")


class ReturnError(Exception):
    pass


def policy_for(supplier: str) -> dict:
    p = get_settings().return_policies
    base = {"days": 7, "fee_percent": 0, "defect_days": 365, "confirmed": False, "text": ""}
    return {**base, **p.get("*", {}), **p.get(supplier, {})}


def received_at(order: Order) -> datetime | None:
    done = [e.at for e in order.events if e.status == "completed"]
    return max(done) if done else None


@dataclass
class Option:
    item: OrderItem
    policy: dict
    available_qty: int
    allowed: bool  # можно вернуть по любой причине
    defect_only: bool  # можно только по браку
    deadline: datetime | None
    defect_deadline: datetime | None
    why: str | None


async def _requested(db: AsyncSession, item_id: uuid.UUID) -> int:
    q = select(func.coalesce(func.sum(ReturnRequest.qty), 0)).where(
        ReturnRequest.item_id == item_id, ReturnRequest.status.in_(ACTIVE)
    )
    return int((await db.execute(q)).scalar_one())


async def options(db: AsyncSession, order: Order, now: datetime | None = None) -> list[Option]:
    now = now or datetime.now(UTC)
    got = received_at(order) if order.status == "completed" else None
    res = []
    for it in order.items:
        pol = policy_for(it.supplier)
        left = it.qty - await _requested(db, it.id)
        dl = got + timedelta(days=pol["days"]) if got else None
        ddl = got + timedelta(days=pol["defect_days"]) if got else None
        why = None
        allowed = defect_only = False
        if not got:
            why = "Вернуть можно после получения заказа"
        elif left <= 0:
            why = "По этой позиции заявка уже подана"
        else:
            defect_only = now <= ddl
            allowed = it.returnable and now <= dl
            if not allowed:
                if not it.returnable:
                    why = "Поставщик не принимает эту деталь назад, только при браке"
                else:
                    why = "Срок возврата прошёл, остался возврат по браку"
                if not defect_only:
                    why = "Срок возврата прошёл"
        res.append(Option(it, pol, max(left, 0), allowed, defect_only, dl, ddl, why))
    return res


async def create(
    db: AsyncSession,
    user_id: uuid.UUID,
    order: Order,
    item_id: uuid.UUID,
    qty: int,
    reason: str,
    comment: str | None,
) -> ReturnRequest:
    if reason not in REASONS:
        raise ReturnError("Неизвестная причина")
    opt = next((o for o in await options(db, order) if o.item.id == item_id), None)
    if opt is None:
        raise ReturnError("Позиция не найдена")
    ok = opt.allowed or (reason == "defect" and opt.defect_only)
    if not ok:
        raise ReturnError(opt.why or "Эту позицию вернуть нельзя")
    if qty < 1 or qty > opt.available_qty:
        raise ReturnError(f"Можно вернуть не больше {opt.available_qty} шт.")
    if reason == "defect" and not (comment or "").strip():
        raise ReturnError("Опишите, в чём брак")
    amount = opt.item.price * qty
    fee = 0 if reason == "defect" else -(-amount * int(opt.policy["fee_percent"]) // 100)
    r = ReturnRequest(
        user_id=user_id,
        order_id=order.id,
        item_id=item_id,
        supplier=opt.item.supplier,
        qty=qty,
        reason=reason,
        comment=comment,
        policy=opt.policy,
        amount=amount,
        fee=fee,
        refund=amount - fee,
    )
    db.add(r)
    await db.commit()
    return r


TRANSITIONS = {"new": {"approved", "rejected"}, "approved": {"refunded", "rejected"}}


async def decide(db: AsyncSession, r: ReturnRequest, status: str, note: str | None) -> None:
    if status not in TRANSITIONS.get(r.status, set()):
        raise ReturnError(f"Нельзя перевести из «{STATUSES[r.status]}»")
    if status == "rejected" and not (note or "").strip():
        raise ReturnError("Напишите клиенту причину отказа")
    r.status = status
    r.admin_note = note
    r.decided_at = datetime.now(UTC)
    await db.commit()
