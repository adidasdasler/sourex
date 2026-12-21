import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("user_id", "supplier", "offer_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    supplier: Mapped[str] = mapped_column(String(32))
    offer_key: Mapped[str] = mapped_column(String(255))
    brand: Mapped[str] = mapped_column(String(64))
    code: Mapped[str] = mapped_column(String(64))
    # артикул, по которому искали: нужен, чтобы перепроверить предложение у поставщика
    search_brand: Mapped[str] = mapped_column(String(64))
    search_code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255))
    qty: Mapped[int] = mapped_column(Integer)
    packing: Mapped[int] = mapped_column(Integer, default=1)
    price: Mapped[int] = mapped_column(Integer)  # цена для клиента за штуку, ₽
    retail_price: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )  # примерно в рознице, ₽
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    returnable: Mapped[bool] = mapped_column(Boolean)
    rejects_percent: Mapped[float | None] = mapped_column(Float)
    delivery_days_max: Mapped[int | None] = mapped_column(Integer)
    warehouse: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # со склада поставщика (наличие) или под заказ: от этого зависят сроки возврата
    from_stock: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    number: Mapped[int] = mapped_column(Integer, Identity(start=1001), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    subtotal: Mapped[int] = mapped_column(Integer)
    service_fee: Mapped[int] = mapped_column(Integer, default=0)
    delivery_price: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    money_scheme: Mapped[str] = mapped_column(String(16))
    delivery_provider: Mapped[str] = mapped_column(String(16))
    delivery_point: Mapped[dict] = mapped_column(JSON)
    recipient_name: Mapped[str] = mapped_column(String(120))
    recipient_phone: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str | None] = mapped_column(String(500))
    review_reasons: Mapped[list] = mapped_column(JSON, default=list)
    supplier_order_id: Mapped[str | None] = mapped_column(String(64))
    # код получения: клиент называет его или показывает QR при выдаче, заказ становится «Выполнен»
    handover_code: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # для какой машины заказ: отчёт о расходах по машинам
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL"), index=True
    )

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list["OrderEvent"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="OrderEvent.at",
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    supplier: Mapped[str] = mapped_column(String(32))
    offer_key: Mapped[str] = mapped_column(String(255))
    brand: Mapped[str] = mapped_column(String(64))
    code: Mapped[str] = mapped_column(String(64))
    search_brand: Mapped[str] = mapped_column(String(64))
    search_code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255))
    qty: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    retail_price: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    returnable: Mapped[bool] = mapped_column(Boolean)
    rejects_percent: Mapped[float | None] = mapped_column(Float)
    delivery_days_max: Mapped[int | None] = mapped_column(Integer)
    warehouse: Mapped[str] = mapped_column(String(120), default="", server_default="")
    from_stock: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # дата, которую мы пообещали клиенту при оформлении
    eta_date: Mapped[date | None] = mapped_column(Date)

    order: Mapped[Order] = relationship(back_populates="items")


class OrderEvent(Base):
    """История заказа: смена статуса, заметки администратора."""

    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(String(500))
    by_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    order: Mapped[Order] = relationship(back_populates="events")
