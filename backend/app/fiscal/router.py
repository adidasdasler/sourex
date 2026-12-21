import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.deps import AdminUser
from app.core.deps import DbSession
from app.fiscal.models import Receipt

router = APIRouter(prefix="/admin/receipts", tags=["fiscal"])


class ReceiptOut(BaseModel):
    id: uuid.UUID
    stage: str
    email: str
    total: int
    items: list[dict]
    warnings: list[str]
    status: str
    provider: str
    error: str | None
    created_at: datetime


@router.get("")
async def receipts(_: AdminUser, db: DbSession, status: str | None = None) -> list[ReceiptOut]:
    q = select(Receipt).order_by(Receipt.created_at.desc()).limit(200)
    if status:
        q = q.where(Receipt.status == status)
    return [ReceiptOut.model_validate(r, from_attributes=True) for r in await db.scalars(q)]
