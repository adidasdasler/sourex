import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import AdminUser, CurrentUser
from app.core.config import get_settings
from app.core.deps import DbSession
from app.orders.models import Order, OrderItem
from app.returns import service
from app.returns.models import ReturnRequest
from app.returns.rules import DOCS

router = APIRouter(tags=["returns"])


class KindOut(BaseModel):
    kind: str
    title: str
    hint: str
    allowed: bool
    deadline: datetime | None
    why: str | None
    docs: list[dict]
    confirm: bool
    needs_car: bool


class OptionOut(BaseModel):
    item_id: uuid.UUID
    available_qty: int
    sealed: bool
    kinds: list[KindOut]
    policy_text: str


class ReturnIn(BaseModel):
    order_id: uuid.UUID
    item_id: uuid.UUID
    qty: int = Field(ge=1, le=1000)
    kind: str
    comment: str | None = Field(default=None, max_length=1000)
    confirmed: bool = False
    car: dict | None = None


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
    car: dict | None
    files: list[dict]
    missing_docs: list[dict]
    deadline_note: str | None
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
        reason_title=r.policy.get("kind_title", r.reason),
        comment=r.comment,
        car=r.car,
        files=[{**f, "url": f"/api/returns/{r.id}/files/{f['name']}"} for f in r.files or []],
        missing_docs=[{"kind": d, "title": DOCS[d]} for d in service.missing_docs(r)],
        deadline_note=(
            f"Привезите деталь в течение {r.policy.get('handover_days', 7)} дней, "
            "в упаковке и со всеми стикерами"
            if r.status == "approved"
            else None
        ),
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
    res = []
    for x in await service.options(db, o):
        res.append(
            OptionOut(
                item_id=x.item.id,
                available_qty=x.available_qty,
                sealed=x.sealed,
                policy_text=service.policy_for(x.item.supplier)["text"],
                kinds=[
                    KindOut(
                        **{**k.__dict__, "docs": [{"kind": d, "title": DOCS[d]} for d in k.docs]}
                    )
                    for k in x.kinds
                ],
            )
        )
    return res


@router.post("/returns")
async def create(data: ReturnIn, user: CurrentUser, db: DbSession) -> ReturnOut:
    o = await _order(db, user, data.order_id)
    try:
        r = await service.create(
            db,
            user.id,
            o,
            data.item_id,
            data.qty,
            data.kind,
            data.comment,
            confirmed=data.confirmed,
            car=data.car,
        )
    except service.ReturnError as e:
        raise HTTPException(400, str(e)) from e
    return await _out(db, r)


FILE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}
MAX_FILE = 10 * 1024 * 1024


def _folder() -> Path:
    return Path(get_settings().media_dir) / "returns"


def _save(name: str, data: bytes) -> None:
    _folder().mkdir(parents=True, exist_ok=True)
    (_folder() / name).write_bytes(data)


@router.post("/returns/{return_id}/files")
async def upload(
    return_id: uuid.UUID,
    kind: str,
    user: CurrentUser,
    db: DbSession,
    file: Annotated[UploadFile, File()],
) -> ReturnOut:
    """Фото и документы к заявке. Когда всё нужное загружено, заявка уходит на рассмотрение."""
    r = await db.get(ReturnRequest, return_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Заявка не найдена")
    ext = FILE_TYPES.get(file.content_type or "")
    if ext is None:
        raise HTTPException(415, "Нужна фотография JPEG или PNG либо PDF")
    data = await file.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise HTTPException(413, "Файл больше 10 МБ")
    name = f"{uuid.uuid4().hex}{ext}"
    await asyncio.to_thread(_save, name, data)
    try:
        await service.add_file(db, r, kind, name)
    except service.ReturnError as e:
        raise HTTPException(400, str(e)) from e
    return await _out(db, r)


@router.get("/returns/{return_id}/files/{name}")
async def get_file(return_id: uuid.UUID, name: str, user: CurrentUser, db: DbSession):
    """Документы видят только автор заявки и администратор."""
    r = await db.get(ReturnRequest, return_id)
    if not r or (r.user_id != user.id and not user.is_admin):
        raise HTTPException(404)
    if name not in {f["name"] for f in r.files or []}:
        raise HTTPException(404)
    return FileResponse(_folder() / name)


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
