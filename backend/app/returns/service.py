"""Возвраты строго по правилам поставщика, у которого был заказ (rules.py)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.orders.models import Order, OrderItem
from app.returns.models import ReturnRequest
from app.returns.rules import AUTOEURO, DOCS

STATUSES = {
    "docs": "Ждём фото и документы",
    "new": "На рассмотрении",
    "approved": "Одобрен: привезите деталь",
    "rejected": "Отклонён",
    "refunded": "Деньги возвращены",
}
ACTIVE = ("docs", "new", "approved", "refunded")


class ReturnError(Exception):
    pass


def policy_for(supplier: str) -> dict:
    over = get_settings().return_policies
    return {**AUTOEURO, **over.get("*", {}), **over.get(supplier, {})}


def received_at(order: Order) -> datetime | None:
    done = [e.at for e in order.events if e.status == "completed"]
    return max(done) if done else None


def add_days(start: datetime, days: int, working: bool = False) -> datetime:
    if not working:
        return start + timedelta(days=days)
    d, left = start, days
    while left:
        d += timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def _has(name: str, words: list[str]) -> bool:
    n = name.lower()
    return any(w in n for w in words)


def required_docs(pol: dict, kind: str, item: OrderItem) -> list[str]:
    k = pol["kinds"][kind]
    if (
        kind == "hidden_defect"
        and item.from_stock
        and item.brand.upper() in pol["simplified_brands"]
    ):
        return list(k["simplified_docs"])
    return list(k["docs"])


@dataclass
class KindOption:
    kind: str
    title: str
    hint: str
    allowed: bool
    deadline: datetime | None
    why: str | None
    docs: list[str]
    confirm: bool
    needs_car: bool


@dataclass
class Option:
    item: OrderItem
    available_qty: int
    sealed: bool
    kinds: list[KindOption] = field(default_factory=list)


async def _requested(db: AsyncSession, item_id: uuid.UUID) -> int:
    q = select(func.coalesce(func.sum(ReturnRequest.qty), 0)).where(
        ReturnRequest.item_id == item_id, ReturnRequest.status.in_(ACTIVE)
    )
    return int((await db.execute(q)).scalar_one())


def _deadline(k: dict, got: datetime, item: OrderItem) -> datetime:
    if "stock_days" in k:
        return add_days(got, k["stock_days"] if item.from_stock else k["order_days"])
    return add_days(got, k["days"], k.get("working", False))


async def options(db: AsyncSession, order: Order, now: datetime | None = None) -> list[Option]:
    now = now or datetime.now(UTC)
    got = received_at(order) if order.status == "completed" else None
    res = []
    for it in order.items:
        pol = policy_for(it.supplier)
        left = it.qty - await _requested(db, it.id)
        opt = Option(it, max(left, 0), _has(it.name, pol["sealed"]))
        for key, k in pol["kinds"].items():
            dl = _deadline(k, got, it) if got else None
            why = None
            if not got:
                why = "Вернуть можно после получения заказа"
            elif left <= 0:
                why = "По этой позиции заявка уже подана"
            elif now > dl:
                why = f"Срок прошёл {dl:%d.%m.%Y}"
            elif key in ("good", "not_original") and (
                not it.returnable or _has(it.name, pol["nonreturnable"])
            ):
                why = "Эту деталь поставщик не принимает назад, только при браке"
            elif key == "visible_defect" and _has(it.name, pol["fragile"]):
                why = (
                    "Повреждения такой детали принимаются только при получении: "
                    "откажитесь от неё при курьере и попросите акт"
                )
            opt.kinds.append(
                KindOption(
                    key,
                    k["title"],
                    k.get("hint", ""),
                    why is None,
                    dl,
                    why,
                    required_docs(pol, key, it),
                    bool(k.get("confirm")),
                    bool(k.get("needs_car")),
                )
            )
        res.append(opt)
    return res


CAR_FIELDS = ("make", "model", "vin", "year", "mileage")


async def create(
    db: AsyncSession,
    user_id: uuid.UUID,
    order: Order,
    item_id: uuid.UUID,
    qty: int,
    kind: str,
    comment: str | None,
    confirmed: bool = False,
    car: dict | None = None,
) -> ReturnRequest:
    opt = next((o for o in await options(db, order) if o.item.id == item_id), None)
    if opt is None:
        raise ReturnError("Позиция не найдена")
    ko = next((k for k in opt.kinds if k.kind == kind), None)
    if ko is None:
        raise ReturnError("Неизвестная причина")
    if not ko.allowed:
        raise ReturnError(ko.why or "Эту позицию вернуть нельзя")
    if qty < 1 or qty > opt.available_qty:
        raise ReturnError(f"Можно вернуть не больше {opt.available_qty} шт.")
    if ko.confirm and not confirmed:
        raise ReturnError("Подтвердите, что деталь не ставили и упаковка цела")
    if ko.needs_car:
        car = {k: str((car or {}).get(k) or "").strip() for k in CAR_FIELDS}
        missing = [k for k in CAR_FIELDS if not car[k]]
        if missing:
            raise ReturnError("Укажите машину: марку, модель, VIN, год и пробег")
    if kind != "good" and not (comment or "").strip():
        raise ReturnError("Опишите, что не так")
    amount = opt.item.price * qty
    r = ReturnRequest(
        user_id=user_id,
        order_id=order.id,
        item_id=item_id,
        supplier=opt.item.supplier,
        qty=qty,
        reason=kind,
        comment=comment,
        car=car if ko.needs_car else None,
        files=[],
        status="docs" if ko.docs else "new",
        policy={
            "kind_title": ko.title,
            "deadline": ko.deadline.isoformat() if ko.deadline else None,
            "docs": ko.docs,
            "sealed": opt.sealed,
            "handover_days": policy_for(opt.item.supplier)["handover_days"],
        },
        amount=amount,
        fee=0,
        refund=amount,
    )
    db.add(r)
    await db.commit()
    return r


def missing_docs(r: ReturnRequest) -> list[str]:
    have = {f["kind"] for f in r.files or []}
    return [d for d in r.policy.get("docs", []) if d not in have]


async def add_file(db: AsyncSession, r: ReturnRequest, kind: str, name: str) -> None:
    if r.status not in ("docs", "new"):
        raise ReturnError("Заявка уже рассмотрена")
    if kind not in DOCS:
        raise ReturnError("Неизвестный документ")
    r.files = [*(r.files or []), {"kind": kind, "name": name, "title": DOCS[kind]}]
    if r.status == "docs" and not missing_docs(r):
        r.status = "new"
    await db.commit()


TRANSITIONS = {
    "docs": {"rejected"},
    "new": {"approved", "rejected"},
    "approved": {"refunded", "rejected"},
}


async def decide(db: AsyncSession, r: ReturnRequest, status: str, note: str | None) -> None:
    if status not in TRANSITIONS.get(r.status, set()):
        raise ReturnError(f"Нельзя перевести из «{STATUSES[r.status]}»")
    if status == "rejected" and not (note or "").strip():
        raise ReturnError("Напишите клиенту причину отказа")
    r.status = status
    r.admin_note = note
    r.decided_at = datetime.now(UTC)
    await db.commit()
