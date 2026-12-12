from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения. Читаются из переменных окружения с префиксом SOUREX_."""

    model_config = SettingsConfigDict(env_prefix="SOUREX_", env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+asyncpg://sourex:sourex@localhost:5432/sourex"
    redis_url: str = "redis://localhost:6379/0"
    # Секрет для подписи сессий и кодов. В проде обязательно задать свой.
    secret_key: str = "dev-secret-change-me"
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
