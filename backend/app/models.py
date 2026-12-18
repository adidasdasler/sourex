"""Все модели импортируются здесь, чтобы Alembic видел их в Base.metadata."""

from app.accounting.models import TaxPayment  # noqa: F401
from app.affiliates.models import Affiliate, AffiliateEarning, Referral  # noqa: F401
from app.auth.models import Session, User  # noqa: F401
from app.billing.models import (  # noqa: F401
    Payment,
    Subscription,
    SubscriptionFreeze,
    Tariff,
)
from app.business.models import BusinessProfile, Client  # noqa: F401
from app.clubs.models import (
    ClubPost,  # noqa: F401
    GroupBuy,  # noqa: F401
    GroupBuyJoin,  # noqa: F401
)
from app.core.db import Base  # noqa: F401
from app.corporate.models import (
    CorporateAccount,  # noqa: F401
    CorporateOrder,  # noqa: F401
    CorporateSeat,  # noqa: F401
)
from app.fiscal.models import Receipt  # noqa: F401
from app.garage.models import ServiceTask, Vehicle  # noqa: F401
from app.gifts.models import GiftCertificate  # noqa: F401
from app.lists.models import Estimate, WishItem, WishList  # noqa: F401
from app.notifications.models import Notification  # noqa: F401
from app.orders.models import CartItem, Order, OrderEvent, OrderItem  # noqa: F401
from app.partners.models import Booking, Partner  # noqa: F401
from app.points.models import PointsEntry  # noqa: F401
from app.push.models import PushSubscription  # noqa: F401
from app.recalls.models import RecallNotice  # noqa: F401
from app.returns.models import ReturnRequest  # noqa: F401
from app.reviews.models import Review  # noqa: F401
from app.selection.models import SelectionRequest  # noqa: F401
from app.stock.models import (
    StockItem,  # noqa: F401
    StockMove,  # noqa: F401
)
from app.telegram.models import TelegramLink  # noqa: F401
from app.tips.models import TipSent  # noqa: F401
from app.watches.models import Watch  # noqa: F401
