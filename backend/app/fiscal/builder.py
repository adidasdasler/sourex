"""Состав чека по 54-ФЗ для схемы «агент покупателя».

- Подписка, подбор, подарок, корпоративные места: услуга ИП, полный расчёт.
- Заказ деталей: каждая деталь — товар с признаком агента («агент»), в чеке
  данные поставщика (название, ИНН). При оплате — «предоплата 100 %»,
  при выдаче — второй чек «полный расчёт» с зачётом предоплаты.
- Доставка: тоже позиция агента (перевозчик — поставщик услуги).
- Отдельное агентское вознаграждение (если включено): услуга ИП.
Налог: УСН, без НДС."""

from dataclasses import asdict, dataclass, field

from app.core.config import get_settings

CARRIERS = {
    "yandex": {"name": "ООО «Яндекс Доставка»"},
    "cdek": {"name": "ООО «СДЭК-Глобал»"},
}


@dataclass
class Item:
    name: str
    price: int  # ₽ за единицу
    qty: int
    payment_object: str  # commodity / service
    payment_method: str  # full_prepayment / full_payment
    vat: str = "none"
    agent: bool = False
    supplier: dict = field(default_factory=dict)  # name, inn, phone

    @property
    def amount(self) -> int:
        return self.price * self.qty


@dataclass
class Draft:
    stage: str
    items: list[Item]
    warnings: list[str]

    @property
    def total(self) -> int:
        return sum(i.amount for i in self.items)

    def items_json(self) -> list[dict]:
        return [{**asdict(i), "amount": i.amount} for i in self.items]


def _supplier(code: str, warnings: list[str]) -> dict:
    info = dict(get_settings().supplier_info.get(code, {}))
    if not info.get("inn"):
        warnings.append(f"Нет ИНН поставщика «{code}»: заполните SOUREX_SUPPLIER_INFO")
    return info


def service_receipt(title: str, amount: int) -> Draft:
    return Draft("full", [Item(title, amount, 1, "service", "full_payment")], [])


def order_receipt(order, stage: str) -> Draft:
    """stage: prepayment (при оплате) или settlement (при выдаче)."""
    method = "full_prepayment" if stage == "prepayment" else "full_payment"
    agent = order.money_scheme == "agent"
    warnings: list[str] = []
    items = []
    for oi in order.items:
        items.append(
            Item(
                f"{oi.brand} {oi.code} {oi.name}"[:128],
                oi.price,
                oi.qty,
                "commodity",
                method,
                agent=agent,
                supplier=_supplier(oi.supplier, warnings) if agent else {},
            )
        )
    if order.delivery_price:
        carrier = CARRIERS.get(order.delivery_provider, {"name": order.delivery_provider})
        items.append(
            Item(
                "Доставка",
                order.delivery_price,
                1,
                "service",
                method,
                agent=agent,
                supplier=dict(carrier) if agent else {},
            )
        )
    if order.service_fee:
        items.append(Item("Агентское вознаграждение", order.service_fee, 1, "service", method))
    if agent and not get_settings().seller_inn:
        warnings.append("Не заполнен ИНН продавца: SOUREX_SELLER_INN")
    return Draft(stage, items, warnings)
