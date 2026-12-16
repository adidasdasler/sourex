import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Identity, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

STATUSES = {
    "awaiting_payment": "Ждёт оплаты",
    "new": "Новая",
    "in_work": "Подбираем",
    "done": "Готово",
    "canceled": "Отменена",
}


class SelectionRequest(Base):
    """Подбор под ключ: клиент описывает проблему, эксперт собирает корзину."""

    __tablename__ = "selection_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    number: Mapped[int] = mapped_column(Integer, Identity(start=101), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    car: Mapped[str] = mapped_column(String(200))  # «Kia Rio 2019, VIN …»
    description: Mapped[str] = mapped_column(String(2000))
    phone: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), index=True)
    price: Mapped[int] = mapped_column(Integer, default=0)
    payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payments.id"))
    estimate_token: Mapped[str | None] = mapped_column(String(32))
    expert_comment: Mapped[str | None] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
