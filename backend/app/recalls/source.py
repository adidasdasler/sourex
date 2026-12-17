"""Отзывные кампании. Источник подключаемый: сейчас встроенная демо-заглушка,
настоящий реестр (Росстандарт или платный агрегатор) подключим через RecallSource."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Recall:
    id: str
    make: str
    title: str
    description: str
    models: list[str] = field(default_factory=list)  # пусто: все модели марки
    year_from: int | None = None
    year_to: int | None = None
    url: str | None = None


class RecallSource(Protocol):
    name: str

    async def find(self, make: str | None, model: str | None, year: int | None) -> list[Recall]: ...


def _match(r: Recall, make: str | None, model: str | None, year: int | None) -> bool:
    if not make or r.make.lower() not in make.lower():
        return False
    if r.models and not (model and any(m.lower() in model.lower() for m in r.models)):
        return False
    if year is not None:
        if r.year_from and year < r.year_from:
            return False
        if r.year_to and year > r.year_to:
            return False
    return True


class DemoRecallSource:
    """Демо-данные для проверки интерфейса и уведомлений. Не настоящие кампании."""

    name = "demo"

    def __init__(self, items: list[Recall] | None = None) -> None:
        self.items = (
            items
            if items is not None
            else [
                Recall(
                    "demo-1",
                    "Kia",
                    "Демо: проверка крепления топливного шланга",
                    "Пример отзывной кампании. Дилер бесплатно проверит и при необходимости "
                    "заменит деталь.",
                    ["Rio"],
                    2017,
                    2020,
                ),
                Recall(
                    "demo-2",
                    "Volkswagen",
                    "Демо: обновление ПО блока управления",
                    "Пример отзывной кампании: обновление прошивки у дилера, около часа.",
                    [],
                    2015,
                    2019,
                ),
            ]
        )

    async def find(self, make, model, year) -> list[Recall]:
        return [r for r in self.items if _match(r, make, model, year)]


_source: RecallSource | None = None


def get_recall_source() -> RecallSource:
    global _source
    if _source is None:
        _source = DemoRecallSource()
    return _source


def set_recall_source(src: RecallSource | None) -> None:
    global _source
    _source = src
