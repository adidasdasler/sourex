"""Аналитика для владельца: выручка, приток и отток подписчиков, заказы, топ деталей.
Считается на лету по базе: на объёмах MVP этого достаточно."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.models import Payment, Subscription, Tariff
from app.orders.models import Order
from app.orders.service import PAID_STATUSES

RENEW_GRACE = timedelta(days=7)  # продлил в течение недели после окончания — не отток


def _month_key(d: datetime) -> str:
    return f"{d.year}-{d.month:02d}"


def _months_back(n: int, now: datetime) -> list[tuple[str, datetime, datetime]]:
    out = []
    y, m = now.year, now.month
    for _ in range(n):
        start = datetime(y, m, 1, tzinfo=UTC)
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append((f"{y}-{m:02d}", start, datetime(ny, nm, 1, tzinfo=UTC)))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return list(reversed(out))


def _periods(subs: list[Subscription]) -> dict:
    """Непрерывные периоды доступа каждого пользователя (с учётом недели на продление)."""
    by_user = defaultdict(list)
    for s in sorted(subs, key=lambda s: s.starts_at):
        p = by_user[s.user_id]
        if p and s.starts_at <= p[-1][1] + RENEW_GRACE:
            p[-1] = (p[-1][0], max(p[-1][1], s.ends_at))
        else:
            p.append((s.starts_at, s.ends_at))
    return by_user


async def analytics(db: AsyncSession, months: int = 6) -> dict:
    now = datetime.now(UTC)
    months_list = _months_back(months, now)
    subs = list(await db.scalars(select(Subscription)))
    payments = list(await db.scalars(select(Payment).where(Payment.status == "succeeded")))
    orders = list(await db.scalars(select(Order).where(Order.status.in_(PAID_STATUSES))))
    tariffs = {t.code: t for t in await db.scalars(select(Tariff))}
    periods = _periods(subs)

    rows = []
    for key, start, end in months_list:
        active_start = sum(1 for ps in periods.values() if any(a <= start < b for a, b in ps))
        new = sum(1 for ps in periods.values() if start <= ps[0][0] < end)
        returned = sum(1 for ps in periods.values() for a, _ in ps[1:] if start <= a < end)
        churned = sum(
            1
            for ps in periods.values()
            for _, b in ps
            if start <= b < end and b + RENEW_GRACE <= now
        )
        month_orders = [o for o in orders if o.paid_at and start <= o.paid_at < end]
        rows.append(
            {
                "month": key,
                "subscription_revenue": sum(
                    p.amount
                    for p in payments
                    if p.purpose == "subscription" and p.paid_at and start <= p.paid_at < end
                ),
                "active_at_start": active_start,
                "new_subscribers": new,
                "returned_subscribers": returned,
                "churned": churned,
                "churn_rate": round(churned / active_start * 100, 1) if active_start else None,
                "orders": len(month_orders),
                "orders_turnover": sum(o.total for o in month_orders),
                "customer_savings": sum(
                    max(i.retail_price - i.price, 0) * i.qty for o in month_orders for i in o.items
                ),
            }
        )

    active_now = [s for s in subs if s.starts_at <= now < s.ends_at]
    # месячная выручка в пересчёте: цена тарифа / его длительность в месяцах
    mrr = 0.0
    for s in {s.user_id: s for s in sorted(active_now, key=lambda s: s.ends_at)}.values():
        t = tariffs.get(s.tariff_code)
        if t:
            mrr += t.price / max(t.hours / 720, 1)

    since = months_list[0][1]
    mix = Counter(
        p.tariff_code
        for p in payments
        if p.purpose == "subscription" and p.paid_at and p.paid_at >= since
    )
    parts: dict = {}
    for o in orders:
        if not o.paid_at or o.paid_at < since:
            continue
        for i in o.items:
            k = (i.brand, i.code)
            row = parts.setdefault(
                k,
                {
                    "brand": i.brand,
                    "code": i.code,
                    "name": i.name,
                    "qty": 0,
                    "orders": 0,
                    "turnover": 0,
                },
            )
            row["qty"] += i.qty
            row["orders"] += 1
            row["turnover"] += i.qty * i.price
    top = sorted(parts.values(), key=lambda r: (-r["qty"], -r["turnover"]))[:10]
    paid_orders = [o for o in orders if o.paid_at and o.paid_at >= since]
    return {
        "months": rows,
        "active_subscribers": len({s.user_id for s in active_now}),
        "mrr": round(mrr),
        "tariff_mix": [
            {"tariff": code, "title": tariffs[code].title if code in tariffs else code, "count": n}
            for code, n in mix.most_common()
        ],
        "top_parts": top,
        "avg_check": round(sum(o.total for o in paid_orders) / len(paid_orders))
        if paid_orders
        else 0,
        "customer_savings_total": sum(
            max(i.retail_price - i.price, 0) * i.qty for o in orders for i in o.items
        ),
    }
