"""Все модели импортируются здесь, чтобы Alembic видел их в Base.metadata."""

from app.auth.models import Session, User  # noqa: F401
from app.billing.models import Payment, Subscription, Tariff  # noqa: F401
from app.core.db import Base  # noqa: F401
from app.garage.models import ServiceTask, Vehicle  # noqa: F401
from app.notifications.models import Notification  # noqa: F401
from app.orders.models import CartItem, Order, OrderEvent, OrderItem  # noqa: F401
from app.watches.models import Watch  # noqa: F401
