import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class TipSent(Base):
    """Какие сезонные подсказки уже отправили, чтобы не повторяться."""

    __tablename__ = "tips_sent"
    __table_args__ = (UniqueConstraint("user_id", "tip_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tip_key: Mapped[str] = mapped_column(String(64))  # winter_tires:2026
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
