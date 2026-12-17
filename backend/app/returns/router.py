import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import AdminUser, CurrentUser
from app.core.deps import DbSession
from app.orders.models import Order, OrderItem
from app.returns import service
from app.returns.models import ReturnRequest

router = APIRouter(tags=["returns"])


class OptionOut(BaseModel):
    item_id: uuid.UUID
    available_qty: int
    allowed: bool
    defect_only: bool
    deadline: datetime | None
    defect_deadline: datetime | None
    why: str | None
    fee_percent: int
    policy_text: str


class ReturnIn(BaseModel):
    order_id: uuid.UUID
    item_id: uuid.UUID
    qty: int = Field(ge=1, le=1000)
    reason: str
    comment: str | None = Field(default=None, max_length=1000)


class ReturnOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    order_number: int
    item_id: uuid.UUID
    brand: str
    code: str
    name: str
    supplier: str
    qty: int
    reason: str
    reason_title: str
    comment: str | None
    status: str
    status_title: str
    amount: int
    fee: int
    refund: int
    admin_note: str | None
    created_at: datetime
    email: str | None = None


class DecideIn(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=500)


async def _order(db, user, order_id) -> Order:
    o = await db.get(Order, order_id)
    if not o or o.user_id != user.id:
        raise HTTPException(404, "Заказ не найден")
    return o


async def _out(db, r: ReturnRequest, email: str | None = None) -> ReturnOut:
    it = await db.get(OrderItem, r.item_id)
    o = await db.get(Order, r.order_id)
    return ReturnOut(
        id=r.id,
        order_id=r.order_id,
        order_number=o.number,
        item_id=r.item_id,
        brand=it.brand,
        code=it.code,
        name=it.name,
        supplier=r.supplier,
        qty=r.qty,
        reason=r.reason,
        reason_title=service.REASONS[r.reason],
        comment=r.comment,
        status=r.status,
        status_title=service.STATUSES[r.status],
        amount=r.amount,
        fee=r.fee,
        refund=r.refund,
        admin_note=r.admin_note,
        created_at=r.created_at,
        email=email,
    )


@router.get("/orders/{order_id}/returns/options")
async def options(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[OptionOut]:
    o = await _order(db, user, order_id)
    return [
        OptionOut(
            item_id=x.item.id,
            available_qty=x.available_qty,
            allowed=x.allowed,
            defect_only=x.defect_only,
            deadline=x.deadline,
            defect_deadline=x.defect_deadline,
            why=x.why,
            fee_percent=int(x.policy["fee_percent"]),
            policy_text=x.policy.get("text", ""),
        )
        for x in await service.options(db, o)
    ]


@router.post("/returns")
async def create(data: ReturnIn, user: CurrentUser, db: DbSession) -> ReturnOut:
    o = await _order(db, user, data.order_id)
    try:
        r = await service.create(db, user.id, o, data.item_id, data.qty, data.reason, data.comment)
    except service.ReturnError as e:
        raise HTTPException(400, str(e)) from e
    return await _out(db, r)


@router.get("/returns")
async def mine(user: CurrentUser, db: DbSession) -> list[ReturnOut]:
    rows = await db.scalars(
        select(ReturnRequest)
        .where(ReturnRequest.user_id == user.id)
        .order_by(ReturnRequest.created_at.desc())
    )
    return [await _out(db, r) for r in rows]


@router.get("/admin/returns")
async def admin_list(_: AdminUser, db: DbSession, status: str | None = None) -> list[ReturnOut]:
    from app.auth.models import User

    q = select(ReturnRequest, User.email).join(User, User.id == ReturnRequest.user_id)
    if status:
        q = q.where(ReturnRequest.status == status)
    rows = await db.execute(q.order_by(ReturnRequest.created_at.desc()).limit(200))
    return [await _out(db, r, email) for r, email in rows]


@router.post("/admin/returns/{return_id}")
async def decide(return_id: uuid.UUID, data: DecideIn, _: AdminUser, db: DbSession) -> ReturnOut:
    r = await db.get(ReturnRequest, return_id)
    if not r:
        raise HTTPException(404, "Заявка не найдена")
    try:
        await service.decide(db, r, data.status, data.note)
    except service.ReturnError as e:
        raise HTTPException(400, str(e)) from e
    return await _out(db, r)
