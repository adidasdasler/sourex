"""Учёт ИП в админке: книга доходов, налог и взносы по кварталам, сроки и файлы.
В налоговую ничего не отправляем: файлы и цифры для личного кабинета ИП на nalog.ru."""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.accounting import service
from app.accounting.models import TaxPayment
from app.auth.deps import AdminUser
from app.core.config import get_settings
from app.core.deps import DbSession
from app.export.router import _xlsx

router = APIRouter(prefix="/admin/accounting", tags=["accounting"])

KINDS = {
    "usn": "Налог УСН",
    "contrib_fixed": "Фиксированные взносы",
    "contrib_1pct": "Взнос 1%",
    "notice": "Уведомление подано",
}


def _year(year: int | None) -> int:
    return year or datetime.now(UTC).year


@router.get("")
async def summary(_: AdminUser, db: DbSession, year: int | None = None) -> dict:
    s = get_settings()
    sm = await service.summary(db, _year(year))
    return {
        "year": sm["year"],
        "rate": sm["rate"],
        "income": sm["income"],
        "entries_count": len(sm["entries"]),
        "inn": s.seller_inn,
        "oktmo": s.oktmo,
        "kbk": service.KBK_USN,
        "periods": [p.__dict__ for p in sm["periods"]],
        "contribs": sm["contribs"],
        "deadlines": service.deadlines(sm),
        "payments": [
            {
                "id": p.id,
                "kind": p.kind,
                "title": KINDS[p.kind],
                "period": p.period,
                "amount": p.amount,
                "paid_on": p.paid_on,
                "note": p.note,
            }
            for p in sorted(sm["payments"], key=lambda x: x.paid_on)
        ],
        "warnings": [
            w
            for w in [
                None if s.seller_inn else "Не указан ИНН ИП (SOUREX_SELLER_INN)",
                None
                if s.oktmo
                else "Не указан ОКТМО (SOUREX_OKTMO): он нужен в уведомлениях и декларации",
                None
                if sm["year"] in s.contrib_fixed
                else f"Нет суммы фиксированных взносов на {sm['year']} год",
            ]
            if w
        ],
    }


class PaymentIn(BaseModel):
    year: int = Field(ge=2024, le=2100)
    kind: str
    period: str = ""
    amount: int = Field(ge=0, le=100_000_000)
    paid_on: date
    note: str | None = Field(default=None, max_length=200)


@router.post("/payments")
async def add_payment(data: PaymentIn, _: AdminUser, db: DbSession) -> dict:
    if data.kind not in KINDS:
        raise HTTPException(422, "Неизвестный вид платежа")
    if data.kind in ("usn", "notice") and data.period not in service.PERIODS:
        raise HTTPException(422, "Укажите период: q1, h1, 9m или y")
    db.add(TaxPayment(**data.model_dump()))
    await db.commit()
    return {"ok": True}


@router.delete("/payments/{pid}")
async def del_payment(pid: uuid.UUID, _: AdminUser, db: DbSession) -> dict:
    p = await db.get(TaxPayment, pid)
    if p:
        await db.delete(p)
        await db.commit()
    return {"ok": True}


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _file(body: bytes, name: str) -> Response:
    return Response(
        body, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@router.get("/kudir.xlsx")
async def kudir(_: AdminUser, db: DbSession, year: int | None = None) -> Response:
    """Книга учёта доходов: раздел I по кварталам с итогами и раздел IV о взносах."""
    sm = await service.summary(db, _year(year))
    rows, n = [], 0
    for q in range(1, 5):
        part = [e for e in sm["entries"] if (e.day.month - 1) // 3 + 1 == q]
        for e in part:
            n += 1
            rows.append([n, e.day.strftime("%d.%m.%Y"), e.doc, e.content, e.amount, ""])
        rows.append(["", "", "", f"Итого за {q} квартал", sum(e.amount for e in part), ""])
    rows.append(["", "", "", "Итого за год", sm["income"], ""])
    rows.append([])
    rows.append(["", "", "", "Раздел IV. Страховые взносы, уменьшающие налог", "", ""])
    for p in sorted(sm["payments"], key=lambda x: x.paid_on):
        if p.kind.startswith("contrib"):
            rows.append(
                ["", p.paid_on.strftime("%d.%m.%Y"), p.note or "", KINDS[p.kind], "", p.amount]
            )
    head = ["№", "Дата", "Первичный документ", "Содержание операции", "Доходы, ₽", "Взносы, ₽"]
    return _file(_xlsx("КУДиР", head, rows), f"kudir-{sm['year']}.xlsx")


@router.get("/declaration.xlsx")
async def declaration(_: AdminUser, db: DbSession, year: int | None = None) -> Response:
    """Цифры декларации УСН «доходы» по строкам формы: переносятся в личный кабинет ИП."""
    s = get_settings()
    sm = await service.summary(db, _year(year))
    q = {p.code: p for p in sm["periods"]}
    order = ["q1", "h1", "9m", "y"]
    rows = [
        ["Титульный лист", "ИНН", s.seller_inn or "укажите"],
        ["Титульный лист", "Налоговый период (код)", "34"],
        ["Титульный лист", "Отчётный год", sm["year"]],
        ["Раздел 1.1", "010 ОКТМО", s.oktmo or "укажите"],
        ["Раздел 1.1", "020 Аванс к уплате за I квартал", q["q1"].due],
        ["Раздел 1.1", "040 Аванс к уплате за полугодие", q["h1"].due],
        ["Раздел 1.1", "070 Аванс к уплате за 9 месяцев", q["9m"].due],
        ["Раздел 1.1", "100 Налог к доплате за год", q["y"].due],
        ["Раздел 2.1.1", "101 Ставка (признак)", f"{s.usn_rate:g}%"],
        ["Раздел 2.1.1", "102 Признак налогоплательщика", "2 (ИП без работников)"],
    ]
    for i, c in enumerate(order):
        rows.append(["Раздел 2.1.1", f"11{i} Доходы нарастающим итогом", q[c].income])
    for i, _c in enumerate(order):
        rows.append(["Раздел 2.1.1", f"12{i} Ставка, %", f"{s.usn_rate:g}"])
    for i, c in enumerate(order):
        rows.append(["Раздел 2.1.1", f"13{i} Исчисленный налог", q[c].tax])
    for i, c in enumerate(order):
        rows.append(["Раздел 2.1.1", f"14{i} Взносы, уменьшающие налог", q[c].deduction])
    return _file(
        _xlsx("Декларация УСН", ["Где", "Строка", "Значение"], rows),
        f"usn-declaration-{sm['year']}.xlsx",
    )
