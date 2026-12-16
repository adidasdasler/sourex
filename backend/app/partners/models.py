import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Identity, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

PARTNER_KINDS = {"service": "Автосервис", "tires": "Шиномонтаж и хранение шин"}
BOOKING_KINDS = {
    "install": ("service", "Установка деталей"),
    "repair": ("service", "Диагностика и ремонт"),
    "tire_change": ("tires", "Сезонная замена шин"),
    "tire_storage": ("tires", "Хранение шин"),
}
BOOKING_STATUSES = {
    "new": "Ждёт подтверждения",
    "confirmed": "Подтверждена",
    "done": "Выполнена",
    "canceled": "Отменена",
}


class Partner(Base):
    """Проверенный сервис или шиномонтаж. Пока ведём вручную в админке."""

    __tablename__ = "partners"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # service / tires
    city: Mapped[str] = mapped_column(String(64))
    address: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(20))
    hours: Mapped[str | None] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(String(500))  # что умеют, для клиента
    commission_percent: Mapped[int] = mapped_column(Integer, default=10)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Booking(Base):
    """Запись клиента к партнёру: установка купленных деталей, ремонт, шины."""

    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    number: Mapped[int] = mapped_column(Integer, Identity(start=1), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("partners.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"))
    desired_date: Mapped[date] = mapped_column(Date)
    phone: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    partner_note: Mapped[str | None] = mapped_column(String(500))  # время, что взять с собой
    job_price: Mapped[int | None] = mapped_column(Integer)  # стоимость работ, для комиссии
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
