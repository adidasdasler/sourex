import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.orders.service import STATUSES


class CartAddIn(BaseModel):
    brand: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=64)
    offer_key: str = Field(min_length=1, max_length=255)
    qty: int = Field(default=1, ge=1, le=999)


class CartQtyIn(BaseModel):
    qty: int = Field(ge=0, le=999)


class CartItemOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    name: str
    qty: int
    packing: int
    price: int
    retail_price: int
    sum: int
    returnable: bool
    from_stock: bool = False
    delivery_days_max: int | None
    eta_date: date | None = None


class CartOut(BaseModel):
    items: list[CartItemOut]
    subtotal: int
    savings: int  # сколько клиент экономит против розницы


class SavingsOut(BaseModel):
    saved: int
    subscription_spent: int
    net: int
    orders: int
    retail_markup_percent: float


class CheckoutIn(BaseModel):
    method: str = "pickup"  # pickup / courier
    city: str | None = None
    point_id: str | None = None
    address: str | None = Field(default=None, max_length=300)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(pattern=r"^\+7\d{10}$")
    comment: str | None = Field(default=None, max_length=500)
    vehicle_id: uuid.UUID | None = None
    return_url: str = "/cabinet?tab=orders"
    installment: bool = False  # оплатить частями


class CheckoutOut(BaseModel):
    order_id: uuid.UUID
    number: int
    total: int
    confirmation_url: str
    installment: bool = False


class OrderItemOut(BaseModel):
    id: uuid.UUID
    brand: str
    code: str
    name: str
    qty: int
    price: int
    retail_price: int
    returnable: bool
    from_stock: bool = False
    delivery_days_max: int | None
    eta_date: date | None = None

    model_config = {"from_attributes": True}


class OrderEventOut(BaseModel):
    status: str
    status_title: str
    note: str | None
    at: datetime


class OrderOut(BaseModel):
    id: uuid.UUID
    number: int
    status: str
    status_title: str
    subtotal: int
    service_fee: int
    delivery_price: int
    total: int
    savings: int
    delivery_point: dict
    recipient_name: str
    recipient_phone: str
    comment: str | None
    created_at: datetime
    paid_at: datetime | None
    items: list[OrderItemOut]
    events: list[OrderEventOut]
    payment_url: str | None = None
    vehicle_id: uuid.UUID | None = None
    handover_ready: bool = False  # есть код получения: показать QR в кабинете


class AdminOrderOut(OrderOut):
    user_id: uuid.UUID
    user_email: str | None = None
    review_reasons: list[str]
    supplier_order_id: str | None
    money_scheme: str
    purchase_total: float


def order_out(order, cls=OrderOut, **extra) -> OrderOut:
    data = dict(
        id=order.id,
        number=order.number,
        status=order.status,
        status_title=STATUSES.get(order.status, order.status),
        subtotal=order.subtotal,
        service_fee=order.service_fee,
        delivery_price=order.delivery_price,
        total=order.total,
        savings=sum(max(i.retail_price - i.price, 0) * i.qty for i in order.items),
        delivery_point=order.delivery_point,
        recipient_name=order.recipient_name,
        recipient_phone=order.recipient_phone,
        comment=order.comment,
        created_at=order.created_at,
        paid_at=order.paid_at,
        vehicle_id=order.vehicle_id,
        handover_ready=bool(order.handover_code) and order.status in ("in_transit", "ready"),
        items=[OrderItemOut.model_validate(i) for i in order.items],
        events=[
            OrderEventOut(
                status=e.status,
                status_title=STATUSES.get(e.status, e.status),
                note=e.note,
                at=e.at,
            )
            for e in order.events
        ],
    )
    if cls is AdminOrderOut:
        data.update(
            user_id=order.user_id,
            review_reasons=order.review_reasons or [],
            supplier_order_id=order.supplier_order_id,
            money_scheme=order.money_scheme,
            purchase_total=float(sum(i.purchase_price * i.qty for i in order.items)),
        )
    data.update(extra)
    return cls(**data)
