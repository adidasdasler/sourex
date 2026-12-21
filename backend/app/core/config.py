from functools import lru_cache

from pydantic import model_validator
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
    site_url: str = "https://sourex.ru"  # адрес сайта для ссылок в письмах и QR

    # АвтоЕвро. Без ключа работает тестовый поставщик с выдуманными данными.
    autoeuro_api_key: str = ""
    autoeuro_delivery_key: str = ""
    autoeuro_payer_key: str = ""
    autoeuro_daily_search_limit: int = 3000
    # Поставщики для поиска. Пусто: АвтоЕвро, если есть ключ, иначе тестовые данные.
    # Несколько: ищем у всех параллельно, например ["autoeuro", "shate"].
    suppliers: list[str] = []

    # Каталог
    offers_cache_seconds: int = 900
    brands_cache_seconds: int = 86400
    # Наценка к закупочной цене для подписчиков, %. 0 = чистая оптовая цена.
    subscriber_markup_percent: float = 0.0
    # Примерная наценка розничных магазинов к оптовой цене, %: для счётчика экономии
    retail_markup_percent: float = 30.0
    # подбор под ключ: цена для тех, у кого нет годового или бизнес-тарифа (предварительно)
    selection_price: int = 290

    # Заказы: правила ручной проверки
    review_first_order: bool = True
    review_total_over: int = 30000  # ₽
    review_price_up_percent: float = 5.0  # подорожание у поставщика после оплаты
    review_rejects_over: float = 30.0  # % отказов поставщика
    review_non_returnable: bool = True

    # Сменные модули, ждут ответа АвтоЕвро
    # agent: ИП — агент покупателя по оферте (решено 2026-12-17); resale / direct — запасные
    money_scheme: str = "agent"
    agent_fee_percent: float = (
        0  # отдельное агентское вознаграждение, % от деталей (ждём бухгалтера)
    )
    # Онлайн-касса (54-ФЗ). log — ничего не отправляет, только пишет чеки в базу.
    fiscal_provider: str = "log"
    seller_inn: str = ""
    tax_system: str = "usn_income"  # УСН «доходы» 6 %
    # Поставщики для чека агента: {"autoeuro": {"name": "...", "inn": "...", "phone": "+7..."}}
    supplier_info: dict[str, dict[str, str]] = {}
    delivery_provider: str = "stub"  # stub: ПВЗ с фиксированной ценой; позже cdek / yandex
    stub_delivery_price: int = 350
    # Курьер Яндекс Доставки. Токен — только в переменной окружения.
    yandex_delivery_token: str = ""
    # Откуда забирает курьер: {"Пермь": "адрес склада AutoEuro", "Москва": "наш адрес"}
    delivery_origins: dict[str, str] = {}
    courier_stub_prices: dict[str, int] = {"Пермь": 400, "Москва": 600}  # без ключа: оценка
    courier_buffer: int = 0  # ₽ сверху к цене Яндекса (на ожидание, перезаказ)
    # Контакт отправителя для курьера: {"name": "...", "phone": "+7..."}
    courier_sender: dict[str, str] = {}

    # Заморозка подписки
    freeze_min_days: int = 7
    freeze_max_days: int = 30
    freeze_days_per_year: int = 60

    # Фоновый обработчик и слежение за ценой
    worker_interval_minutes: int = 30
    watch_interval_hours: int = 12  # одну деталь проверяем не чаще
    watch_daily_budget: int = 500  # запросов к поставщику в сутки на слежение
    watch_stop_at_share: float = 0.7  # не проверять, если общий лимит израсходован на 70%
    watch_min_drop_percent: float = 3.0  # о снижении цены меньше этого не пишем

    # Telegram-бот: без токена выключен
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""  # без @, для ссылки t.me/<имя>
    telegram_webhook_secret: str = ""  # часть адреса вебхука, чтобы его не дёргали чужие
    telegram_channel_id: str = ""  # канал с горячими ценами, например @sourex_prices

    # Файлы пользователей (фото к отзывам). В продакшене — постоянный том.
    media_dir: str = "media"
    # Кэшбэк баллами: 1 балл = 1 ₽ при оплате подписки (предварительно)
    points_for_review: int = 50
    points_for_photo: int = 100
    # Правила возврата по поставщику заказа (app/returns/rules.py). Пусто: правила АвтоЕвро.
    # Можно переопределить поля для поставщика, например {"shate": {...}}.
    return_policies: dict[str, dict] = {}
    # Учёт ИП на УСН «доходы»: ставка, ОКТМО для уведомлений и декларации, взносы «за себя».
    # Сверено 2026-12-18 (Контур, ОСН): фикс 2026 — 57 390 ₽, 2027 — 61 154 ₽; 1% свыше 300 000 ₽,
    # потолок 1% на 2027 — 342 923 ₽. Новые годы дописывать сюда.
    usn_rate: float = 6
    oktmo: str = ""
    contrib_fixed: dict[int, int] = {2026: 57390, 2027: 61154}
    contrib_1pct_cap: dict[int, int] = {2027: 342923}
    corporate_seat_price: int = 390  # ₽ за место в месяц (предложение, ждёт подтверждения)
    installments: str = "demo"  # demo / none; банк подключим отдельно

    # Push-уведомления в браузере и в приложении (PWA): ключи VAPID, без них выключены
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:support@sourex.ru"

    @model_validator(mode="after")
    def _prod_secrets(self) -> "Settings":
        if self.env in ("dev", "test"):
            return self
        if self.secret_key == "dev-secret-change-me" or len(self.secret_key) < 32:
            raise ValueError("SOUREX_SECRET_KEY: задайте случайную строку от 32 символов")
        if "sourex:sourex@" in self.database_url:
            raise ValueError("SOUREX_DATABASE_URL: пароль базы по умолчанию на сервере нельзя")
        return self

    @property
    def cookie_secure(self) -> bool:
        return self.env != "dev" and self.env != "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
