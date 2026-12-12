# Sourex

Подписка на оптовые цены автозапчастей. Модульный монолит: FastAPI + PostgreSQL + Redis, фронтенд (Nuxt) добавится позже.

## Запуск локально

Нужны Docker и [uv](https://docs.astral.sh/uv/).

```bash
docker compose up -d postgres redis
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Проверка: <http://localhost:8000/api/health>, документация API: <http://localhost:8000/docs>.

Всё сразу в контейнерах: `docker compose up --build`.

## Тесты и линтер

```bash
cd backend
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Тестам нужны запущенные PostgreSQL и Redis (см. `docker compose up -d postgres redis`).

## Структура

- `backend/app/core` — настройки, подключение к БД и Redis
- `backend/app/api` — HTTP-эндпоинты
- `backend/migrations` — миграции Alembic
