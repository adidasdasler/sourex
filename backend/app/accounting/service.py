"""Учёт ИП на УСН «доходы» при агентской схеме.

Доход ИП: оплаченные подписки (личные, бизнес, подарочные, корпоративные места, подбор)
и агентское вознаграждение из заказов. Деньги за детали и доставку идут поставщику и
перевозчику по агентскому договору и доходом не являются. Возврат вознаграждения или подписки
уменьшает доход датой возврата.

Налог считается нарастающим итогом по кварталам. ИП без работников уменьшает налог
на взносы «за себя» за этот год (фиксированные и 1% свыше 300 000 ₽), вплоть до нуля.
Сроки: уведомления 25-го, платежи 28-го числа месяца после квартала, декларация за год
до 25 апреля, налог за год до 28 апреля. Если срок выпал на выходной, он переносится
на понедельник (праздники не учитываем).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounting.models import TaxPayment
from app.billing.models import Payment
from app.core.config import get_settings
from app.orders.models import Order

PURPOSE = {
    "subscription": "Подписка",
    "corporate": "Корпоративные места",
    "gift": "Подарочный сертификат",
    "selection": "Подбор под ключ",
}
PERIODS = {
    "q1": (3, "I квартал", "34/01"),
    "h1": (6, "полугодие", "34/02"),
    "9m": (9, "9 месяцев", "34/03"),
    "y": (12, "год", ""),
}
KBK_USN = "18210501011011000110"


def shift(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


@dataclass
class Entry:
    day: date
    doc: str
    content: str
    amount: int  # минус: возврат


def _span(year: int, months: int = 12) -> tuple[datetime, datetime]:
    end = date(year + 1, 1, 1) if months == 12 else date(year, months + 1, 1)
    return datetime.combine(date(year, 1, 1), time.min, UTC), datetime.combine(end, time.min, UTC)


async def entries(db: AsyncSession, year: int) -> list[Entry]:
    start, end = _span(year)
    out: list[Entry] = []
    pays = await db.scalars(
        select(Payment).where(
            Payment.status == "succeeded", Payment.paid_at >= start, Payment.paid_at < end
        )
    )
    for p in pays:
        doc = f"Чек к платежу {str(p.id)[:8]}"
        if p.purpose in PURPOSE:
            title = PURPOSE[p.purpose] + (f" «{p.tariff_code}»" if p.tariff_code else "")
            out.append(Entry(p.paid_at.date(), doc, f"{title}, оплата клиента", p.amount))
        elif p.purpose == "order" and p.order_id:
            o = await db.get(Order, p.order_id)
            if o and o.service_fee:
                out.append(
                    Entry(
                        p.paid_at.date(),
                        doc,
                        f"Агентское вознаграждение, заказ №{o.number}",
                        o.service_fee,
                    )
                )
    # заказ отменён после оплаты: вознаграждение вернули клиенту
    canceled = await db.scalars(
        select(Order).where(
            Order.status == "canceled", Order.paid_at.is_not(None), Order.service_fee > 0
        )
    )
    for o in canceled:
        at = max((e.at for e in o.events if e.status == "canceled"), default=None)
        if at and start <= at < end:
            out.append(
                Entry(
                    at.date(),
                    f"Возврат по заказу №{o.number}",
                    f"Возврат агентского вознаграждения, заказ №{o.number}",
                    -o.service_fee,
                )
            )
    out.sort(key=lambda e: e.day)
    return out


def contrib_1pct(year: int, income: int) -> int:
    s = get_settings()
    v = max(0, income - 300_000) // 100
    cap = s.contrib_1pct_cap.get(year)
    return min(v, cap) if cap else v


@dataclass
class Period:
    code: str
    title: str
    income: int  # нарастающим итогом
    tax: int
    deduction: int
    payable_total: int  # к уплате нарастающим итогом
    due: int  # к уплате за этот период
    paid: int
    notice_code: str
    notice_until: date | None
    pay_until: date
    declaration_until: date | None


async def summary(db: AsyncSession, year: int) -> dict:
    s = get_settings()
    es = await entries(db, year)
    paid = list(await db.scalars(select(TaxPayment).where(TaxPayment.year == year)))
    fixed = s.contrib_fixed.get(year, 0)
    year_income = sum(e.amount for e in es)
    one = contrib_1pct(year, year_income)
    periods, prev = [], 0
    for code, (months, title, ncode) in PERIODS.items():
        income = sum(e.amount for e in es if e.day.month <= months)
        tax = round(income * s.usn_rate / 100)
        ded = min(tax, fixed + contrib_1pct(year, income))
        total = tax - ded
        due = max(0, total - prev)
        prev = max(prev, total)
        if code == "y":
            pay = shift(date(year + 1, 4, 28))
            notice, decl = None, shift(date(year + 1, 4, 25))
        else:
            pay = shift(date(year, months + 1, 28))
            notice, decl = shift(date(year, months + 1, 25)), None
        periods.append(
            Period(
                code,
                title,
                income,
                tax,
                ded,
                total,
                due,
                sum(p.amount for p in paid if p.kind == "usn" and p.period == code),
                ncode,
                notice,
                pay,
                decl,
            )
        )
    contribs = [
        {
            "kind": "contrib_fixed",
            "title": "Фиксированные взносы",
            "amount": fixed,
            "until": shift(date(year, 12, 28)),
            "paid": sum(p.amount for p in paid if p.kind == "contrib_fixed"),
        },
        {
            "kind": "contrib_1pct",
            "title": "1% с дохода свыше 300 000 ₽",
            "amount": one,
            "until": shift(date(year + 1, 7, 1)),
            "paid": sum(p.amount for p in paid if p.kind == "contrib_1pct"),
        },
    ]
    return {
        "year": year,
        "rate": s.usn_rate,
        "income": year_income,
        "entries": es,
        "periods": periods,
        "contribs": contribs,
        "payments": paid,
    }


def deadlines(sm: dict) -> list[dict]:
    """Сроки года по порядку: что сделать, до какого числа, сколько и сделано ли."""
    out = []
    filed = {x.period for x in sm["payments"] if x.kind == "notice"}
    for p in sm["periods"]:
        if p.notice_until:
            out.append(
                {
                    "until": p.notice_until,
                    "what": f"Уведомление по УСН за {p.title}",
                    "amount": p.due,
                    "done": p.code in filed or p.paid > 0 or p.due == 0,
                    "code": f"notice:{p.code}",
                }
            )
        if p.declaration_until:
            out.append(
                {
                    "until": p.declaration_until,
                    "what": f"Декларация УСН за {sm['year']} год",
                    "amount": None,
                    "done": "y" in filed,
                    "code": "declaration",
                }
            )
        out.append(
            {
                "until": p.pay_until,
                "what": ("Налог УСН за год" if p.code == "y" else f"Аванс УСН за {p.title}"),
                "amount": p.due,
                "done": p.due == 0 or p.paid >= p.due,
                "code": f"pay:{p.code}",
            }
        )
    for c in sm["contribs"]:
        out.append(
            {
                "until": c["until"],
                "what": c["title"],
                "amount": c["amount"],
                "done": c["amount"] == 0 or c["paid"] >= c["amount"],
                "code": c["kind"],
            }
        )
    out.sort(key=lambda d: d["until"])
    return out


async def send_reminders(db: AsyncSession, redis, today: date | None = None) -> int:
    """Напоминание администраторам за 7 и за 1 день до срока. Каждое один раз."""
    from app.auth.models import User
    from app.notifications.service import notify

    today = today or datetime.now(UTC).date()
    admins = list(await db.scalars(select(User).where(User.is_admin.is_(True))))
    if not admins:
        return 0
    sent = 0
    for year in {today.year - 1, today.year}:
        for d in deadlines(await summary(db, year)):
            left = (d["until"] - today).days
            if d["done"] or left not in (7, 1):
                continue
            key = f"tax-remind:{year}:{d['code']}:{left}"
            if not await redis.set(key, "1", nx=True, ex=60 * 60 * 24 * 30):
                continue
            amount = f" К уплате {d['amount']:,} ₽.".replace(",", " ") if d["amount"] else ""
            for a in admins:
                await notify(
                    db,
                    a,
                    "tax",
                    f"{d['what']}: срок {d['until']:%d.%m.%Y}",
                    f"Осталось {left} дн.{amount} Всё посчитано в админке, раздел «Учёт».",
                    "/admin?tab=accounting",
                )
            sent += 1
    await db.commit()
    return sent
