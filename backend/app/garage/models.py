import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    vin: Mapped[str | None] = mapped_column(String(17))
    make: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    year: Mapped[int | None] = mapped_column(Integer)
    engine: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str | None] = mapped_column(String(120))  # «Моя Октавия»
    comment: Mapped[str | None] = mapped_column(String(500))
    mileage_km: Mapped[int | None] = mapped_column(Integer)
    monthly_budget: Mapped[int | None] = mapped_column(Integer)  # бюджет на машину в месяц
    # бизнес-тариф: чья это машина (клиент сервиса или водитель)
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_clients.id", ondelete="SET NULL"), index=True
    )
    mileage_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ServiceTask(Base):
    """Пункт сервисной книжки: что менять и как часто (по пробегу и/или по времени)."""

    __tablename__ = "service_tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    interval_km: Mapped[int | None] = mapped_column(Integer)
    interval_months: Mapped[int | None] = mapped_column(Integer)
    last_done_km: Mapped[int | None] = mapped_column(Integer)
    last_done_at: Mapped[date | None] = mapped_column(Date)
    # артикулы для «собрать в корзину»: [{"brand": "KNECHT", "code": "OC90", "qty": 1}]
    parts: Mapped[list] = mapped_column(JSON, default=list)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    # когда отправили напоминание; сбрасывается, когда работу отметили выполненной
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
