import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

KINDS = {"service": "Автосервис или мастер", "fleet": "Таксопарк или автопарк", "dealer": "Перекуп"}


class BusinessProfile(Base):
    """Данные бизнеса на бизнес-тарифе: кто он и какую наценку ставит клиентам в сметах."""

    __tablename__ = "business_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(16), default="service")
    company_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20))
    markup_percent: Mapped[int] = mapped_column(Integer, default=20)


class Client(Base):
    """Клиент автосервиса или водитель в автопарке."""

    __tablename__ = "business_clients"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
