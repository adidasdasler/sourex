"""На рабочем сервере тестовая оплата выключена, а слабые секреты не дают запуститься."""

import pytest

from app.billing.providers import PaymentsUnavailable, get_provider
from app.core.config import Settings, get_settings
from app.installments.provider import get_installments

STRONG = "x" * 40
DB = "postgresql+asyncpg://sourex:Long-Pass@postgres:5432/sourex"


def test_prod_refuses_weak_secrets():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(env="prod", database_url=DB)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(env="prod", secret_key=STRONG)
    assert Settings(env="prod", secret_key=STRONG, database_url=DB).cookie_secure


def test_prod_has_no_fake_payments(monkeypatch):
    monkeypatch.setenv("SOUREX_ENV", "prod")
    monkeypatch.setenv("SOUREX_SECRET_KEY", STRONG)
    monkeypatch.setenv("SOUREX_DATABASE_URL", DB)
    get_settings.cache_clear()
    try:
        with pytest.raises(PaymentsUnavailable):
            get_provider()
        assert get_installments() is None
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
