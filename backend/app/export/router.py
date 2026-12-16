"""Выгрузка для бухгалтерии автосервиса: заказы (закупка) и сметы клиентам
(продажа) в Excel или CSV, который понимает загрузка в 1С (точка с запятой,
Windows-1251, даты ДД.ММ.ГГГГ)."""

import csv
import io
from datetime import UTC, date, datetime, time

from fastapi import APIRouter, HTTPException, Response
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select

from app.auth.deps import CurrentUser
from app.business.models import Client
from app.business.service import has_business, with_markup
from app.core.deps import DbSession
from app.garage.models import Vehicle
from app.lists.models import Estimate
from app.orders.models import Order
from app.orders.service import STATUSES

router = APIRouter(prefix="/business/export", tags=["export"])


ORDER_HEAD = [
    "Дата",
    "Заказ",
    "Статус",
    "Машина",
    "Бренд",
    "Артикул",
    "Наименование",
    "Кол-во",
    "Цена",
    "Сумма",
]
EST_HEAD = [
    "Дата",
    "Смета",
    "Клиент",
    "Бренд",
    "Артикул",
    "Наименование",
    "Кол-во",
    "Закупка",
    "Цена клиенту",
    "Сумма клиенту",
    "Наценка, %",
]


def _d(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%d.%m.%Y")


async def _orders(db, user, start: datetime, end: datetime) -> list[list]:
    rows = await db.scalars(
        select(Order)
        .where(
            Order.user_id == user.id,
            Order.paid_at.is_not(None),
            Order.paid_at >= start,
            Order.paid_at < end,
        )
        .order_by(Order.paid_at)
    )
    out = []
    for o in rows:
        car = await db.get(Vehicle, o.vehicle_id) if o.vehicle_id else None
        label = (car.title or " ".join(x for x in (car.make, car.model) if x)) if car else ""
        for i in o.items:
            out.append(
                [
                    _d(o.paid_at),
                    o.number,
                    STATUSES.get(o.status, o.status),
                    label,
                    i.brand,
                    i.code,
                    i.name,
                    i.qty,
                    i.price,
                    i.price * i.qty,
                ]
            )
    return out


async def _estimates(db, user, start: datetime, end: datetime) -> list[list]:
    rows = await db.scalars(
        select(Estimate)
        .where(
            Estimate.author_id == user.id,
            Estimate.markup_percent.is_not(None),
            Estimate.created_at >= start,
            Estimate.created_at < end,
        )
        .order_by(Estimate.created_at)
    )
    out = []
    for e in rows:
        client = await db.get(Client, e.client_id) if e.client_id else None
        for i in e.items:
            price = i.get("price")
            sell = with_markup(price, e.markup_percent) if price is not None else None
            qty = int(i.get("qty") or 1)
            out.append(
                [
                    _d(e.created_at),
                    e.title,
                    client.name if client else "",
                    i.get("brand"),
                    i.get("code"),
                    i.get("name"),
                    qty,
                    price,
                    sell,
                    sell * qty if sell is not None else None,
                    e.markup_percent,
                ]
            )
    return out


def _xlsx(title: str, head: list[str], rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for col, h in zip(ws.columns, head, strict=False):
        width = max([len(str(h))] + [len(str(c.value or "")) for c in col])
        ws.column_dimensions[col[0].column_letter].width = min(width + 2, 60)
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv(head: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(head)
    w.writerows(["" if v is None else v for v in r] for r in rows)
    return buf.getvalue().encode("cp1251", errors="replace")


@router.get("")
async def export(
    user: CurrentUser,
    db: DbSession,
    kind: str = "orders",
    fmt: str = "xlsx",
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    if not await has_business(db, user):
        raise HTTPException(403, "Выгрузка для бухгалтерии есть на бизнес-тарифе")
    if kind not in ("orders", "estimates") or fmt not in ("xlsx", "csv"):
        raise HTTPException(422, "kind: orders или estimates; fmt: xlsx или csv")
    today = datetime.now(UTC).date()
    d1 = date_from or today.replace(day=1)
    d2 = date_to or today
    if d2 < d1:
        raise HTTPException(422, "Дата окончания раньше начала")
    start = datetime.combine(d1, time.min, UTC)
    end = datetime.combine(d2, time.max, UTC)
    if kind == "orders":
        head, rows, title = ORDER_HEAD, await _orders(db, user, start, end), "Закупки"
    else:
        head, rows, title = EST_HEAD, await _estimates(db, user, start, end), "Сметы"
    name = f"sourex-{kind}-{d1:%Y%m%d}-{d2:%Y%m%d}.{fmt}"
    if fmt == "xlsx":
        body = _xlsx(title, head, rows)
        mt = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        body, mt = _csv(head, rows), "text/csv; charset=windows-1251"
    return Response(
        body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
