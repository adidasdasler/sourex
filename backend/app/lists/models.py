import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class WishList(Base):
    """Список «на потом»: детали к будущему ремонту. Цены по ним отслеживаются."""

    __tablename__ = "wish_lists"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list["WishItem"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="WishItem.added_at"
    )


class WishItem(Base):
    __tablename__ = "wish_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    list_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wish_lists.id", ondelete="CASCADE"), index=True
    )
    brand: Mapped[str] = mapped_column(String(64))
    code: Mapped[str] = mapped_column(String(64))
    qty: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str | None] = mapped_column(String(200))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Estimate(Base):
    """Смета по ссылке: корзину можно отправить мастеру или получить от него."""

    __tablename__ = "estimates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(String(1000))
    # [{brand, code, search_brand, search_code, offer_key, name, qty, price, retail_price}]
    items: Mapped[list] = mapped_column(JSON)
    # смета автосервиса для своего клиента: цены с наценкой сервиса, опт не показываем
    markup_percent: Mapped[int | None] = mapped_column(Integer)
    company: Mapped[str | None] = mapped_column(String(120))
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_clients.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
