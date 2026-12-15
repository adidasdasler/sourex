from app.core.config import get_settings
from app.suppliers.base import SupplierClient

_client: SupplierClient | None = None


def get_supplier() -> SupplierClient:
    """Сейчас один поставщик. Позже здесь будет список и параллельный поиск по всем."""
    global _client
    if _client is None:
        s = get_settings()
        if s.autoeuro_api_key:
            from app.suppliers.autoeuro import AutoEuroClient

            _client = AutoEuroClient(
                s.autoeuro_api_key, s.autoeuro_delivery_key, s.autoeuro_payer_key
            )
        else:
            from app.suppliers.mock import MockSupplier

            _client = MockSupplier()
    return _client
