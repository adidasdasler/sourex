import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class TaxPayment(Base):
    """Что ИП уже заплатил: налог УСН (аванс или за год) и взносы «за себя».
    Нужно, чтобы отметить сроки выполненными и заполнить раздел IV книги доходов."""

    __tablename__ = "tax_payments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    year: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(
        String(16)
    )  # usn | contrib_fixed | contrib_1pct | notice (уведомление подано)
    period: Mapped[str] = mapped_column(String(4), default="")  # q1 | h1 | 9m | y для УСН
    amount: Mapped[int] = mapped_column(Integer)
    paid_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
