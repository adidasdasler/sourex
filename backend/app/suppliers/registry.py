from app.core.config import get_settings
from app.suppliers.base import SupplierClient

# Как показывать поставщиков клиенту
TITLES = {
    "autoeuro": "АвтоЕвро",
    "mock": "Поставщик А",
    "mock2": "Поставщик Б",
    "shate": "Шате-М",
    "armtek": "Армтек",
}

_clients: dict[str, SupplierClient] = {}
_main: SupplierClient | None = None


def supplier_names() -> list[str]:
    s = get_settings()
    if s.suppliers:
        return s.suppliers
    return ["autoeuro"] if s.autoeuro_api_key else ["mock"]


def get_supplier_by_name(name: str) -> SupplierClient:
    if name not in _clients:
        s = get_settings()
        if name == "autoeuro":
            from app.suppliers.autoeuro import AutoEuroClient

            _clients[name] = AutoEuroClient(
                s.autoeuro_api_key, s.autoeuro_delivery_key, s.autoeuro_payer_key
            )
        elif name == "mock":
            from app.suppliers.mock import MockSupplier

            _clients[name] = MockSupplier()
        elif name == "mock2":
            from app.suppliers.mock import MockSupplierB

            _clients[name] = MockSupplierB()
        else:
            # Шате-М, Армтек и другие подключаются здесь, когда будет доступ к их API
            raise ValueError(f"Неизвестный поставщик: {name}")
    return _clients[name]


def get_supplier() -> SupplierClient:
    """Поставщик для поиска: один или сразу несколько (MultiSupplier)."""
    global _main
    if _main is None:
        names = supplier_names()
        if len(names) == 1:
            _main = get_supplier_by_name(names[0])
        else:
            from app.suppliers.multi import MultiSupplier

            _main = MultiSupplier([get_supplier_by_name(n) for n in names])
    return _main


def reset() -> None:
    """Для тестов: заново прочитать настройки."""
    global _main
    _main = None
    _clients.clear()
