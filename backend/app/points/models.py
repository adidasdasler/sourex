import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class PointsEntry(Base):
    """Движение баллов: начисление за отзывы и фото, списание за подписку."""

    __tablename__ = "points_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    ref: Mapped[str | None] = mapped_column(String(64), index=True)  # review:<id>, photo:<id>
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
