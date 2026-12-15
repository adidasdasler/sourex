from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения. Читаются из переменных окружения с префиксом SOUREX_."""

    model_config = SettingsConfigDict(env_prefix="SOUREX_", env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+asyncpg://sourex:sourex@localhost:5432/sourex"
    redis_url: str = "redis://localhost:6379/0"
    # Секрет для подписи кодов. В проде обязательно задать свой.
    secret_key: str = "dev-secret-change-me"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Вход по одноразовому коду
    otp_ttl_seconds: int = 600
    otp_resend_seconds: int = 60
    otp_max_attempts: int = 5
    session_days: int = 30
    session_cookie: str = "sourex_session"
    # Почты, которые при регистрации сразу получают права администратора
    admin_emails: list[str] = []

    # Отправка писем: "console" (печать в лог) или "smtp"
    mail_backend: str = "console"
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Sourex <no-reply@sourex.ru>"

    # АвтоЕвро. Без ключа работает тестовый поставщик с выдуманными данными.
    autoeuro_api_key: str = ""
    autoeuro_delivery_key: str = ""
    autoeuro_payer_key: str = ""
    autoeuro_daily_search_limit: int = 3000

    # Каталог
    offers_cache_seconds: int = 900
    brands_cache_seconds: int = 86400
    # Наценка к закупочной цене для подписчиков, %. 0 = чистая оптовая цена.
    subscriber_markup_percent: float = 0.0

    # Заказы: правила ручной проверки
    review_first_order: bool = True
    review_total_over: int = 30000  # ₽
    review_price_up_percent: float = 5.0  # подорожание у поставщика после оплаты
    review_rejects_over: float = 30.0  # % отказов поставщика
    review_non_returnable: bool = True

    # Сменные модули, ждут ответа АвтоЕвро
    money_scheme: str = "resale"  # resale: продаёт ИП; позже direct / agent
    delivery_provider: str = "stub"  # stub: ПВЗ с фиксированной ценой; позже cdek / yandex
    stub_delivery_price: int = 350

    @property
    def cookie_secure(self) -> bool:
        return self.env != "dev" and self.env != "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
