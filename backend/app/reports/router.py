"""Отчёт для бухгалтерии ИП по каждому заказу: детали (деньги поставщику по агентской схеме)
отдельно от агентского вознаграждения, доставка, возвраты и чистый итог."""

from collections import defaultdict
from datetime import UTC, date, datetime, time

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app.auth.deps import AdminUser
from app.auth.models import User
from app.core.deps import DbSession
from app.export.router import _csv, _xlsx
from app.orders.models import Order
from app.orders.service import PAID_STATUSES, STATUSES
from app.returns.models import ReturnRequest
from app.returns.service import STATUSES as RET_STATUSES

router = APIRouter(prefix="/admin/reports", tags=["reports"])

HEAD = [
    "Дата оплаты",
    "Заказ",
    "Статус",
    "Выполнен",
    "Клиент",
    "Поставщик",
    "Заказ у поставщика",
    "Детали, ₽ (агентская, оплата поставщику)",
    "Закупка у поставщика, ₽",
    "Агентское вознаграждение, ₽",
    "Доставка, ₽",
    "Оплачено клиентом, ₽",
    "Возвраты: позиции",
    "Возвраты в работе, ₽",
    "Возвращено клиенту, ₽",
    "Итого после возвратов, ₽",
]


def _d(dt: datetime | None) -> str:
    return dt.astimezone(UTC).strftime("%d.%m.%Y") if dt else ""


async def rows(db, start: datetime, end: datetime) -> list[list]:
    orders = list(
        await db.scalars(
            select(Order)
            .where(
                Order.paid_at.is_not(None),
                Order.paid_at.between(start, end),
                Order.status.in_(PAID_STATUSES | {"refund_pending", "canceled"}),
            )
            .order_by(Order.paid_at)
        )
    )
    if not orders:
        return []
    ids = [o.id for o in orders]
    emails = dict(
        (
            await db.execute(
                select(User.id, User.email).where(User.id.in_({o.user_id for o in orders}))
            )
        ).all()
    )
    rets: dict = defaultdict(list)
    for r in await db.scalars(select(ReturnRequest).where(ReturnRequest.order_id.in_(ids))):
        rets[r.order_id].append(r)
    out = []
    for o in orders:
        done = max((e.at for e in o.events if e.status == "completed"), default=None)
        rs = rets[o.id]
        pending = sum(r.refund for r in rs if r.status in ("docs", "new", "approved"))
        refunded = sum(r.refund for r in rs if r.status == "refunded")
        out.append(
            [
                _d(o.paid_at),
                o.number,
                STATUSES.get(o.status, o.status),
                _d(done),
                emails.get(o.user_id, ""),
                ", ".join(sorted({i.supplier for i in o.items})),
                o.supplier_order_id or "",
                o.subtotal,
                float(sum(i.purchase_price * i.qty for i in o.items)),
                o.service_fee,
                o.delivery_price,
                o.total,
                "; ".join(f"{r.qty} шт. ({RET_STATUSES[r.status]})" for r in rs),
                pending,
                refunded,
                o.total - refunded,
            ]
        )
    return out


@router.get("/orders")
async def orders_report(
    _: AdminUser,
    db: DbSession,
    fmt: str = "xlsx",
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    if fmt not in ("xlsx", "csv"):
        raise HTTPException(422, "fmt: xlsx или csv")
    today = datetime.now(UTC).date()
    d1, d2 = date_from or today.replace(day=1), date_to or today
    start, end = datetime.combine(d1, time.min, UTC), datetime.combine(d2, time.max, UTC)
    data = await rows(db, start, end)
    name = f"sourex-orders-{d1:%Y%m%d}-{d2:%Y%m%d}.{fmt}"
    if fmt == "xlsx":
        body = _xlsx("Заказы", HEAD, data)
        mt = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        body, mt = _csv(HEAD, data), "text/csv; charset=windows-1251"
    return Response(
        body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
