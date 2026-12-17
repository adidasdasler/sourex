import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class ReturnRequest(Base):
    """Заявка на возврат позиции заказа. Правила берутся у поставщика заказа
    и сохраняются в заявке на момент подачи."""

    __tablename__ = "return_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_items.id", ondelete="CASCADE"), index=True
    )
    supplier: Mapped[str] = mapped_column(String(32))
    qty: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))  # defect | not_fit | changed_mind
    comment: Mapped[str | None] = mapped_column(String(1000))
    # new | approved | rejected | refunded
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    policy: Mapped[dict] = mapped_column(JSON)
    amount: Mapped[int] = mapped_column(Integer)  # стоимость позиций, ₽
    fee: Mapped[int] = mapped_column(Integer)  # удержание поставщика, ₽
    refund: Mapped[int] = mapped_column(Integer)  # к возврату клиенту, ₽
    admin_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
