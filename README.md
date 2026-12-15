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

Фронтенд (Nuxt, тема «Графит»), во втором терминале:

```bash
cd frontend
npm install
npm run dev
```

Сайт: <http://localhost:3000>. Запросы к `/api` проксируются на бэкенд
(`SOUREX_API_URL`, по умолчанию `http://localhost:8000`). Код входа в режиме разработки
печатается в лог бэкенда. Чтобы зайти в админку, добавьте свою почту в `SOUREX_ADMIN_EMAILS`.

## Тесты и линтер

```bash
cd backend
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Тестам нужны запущенные PostgreSQL и Redis (см. `docker compose up -d postgres redis`).

## Структура

- `backend/app/core` — настройки, подключение к БД и Redis
- `backend/app/auth` — вход по одноразовому коду на почту, сессии в httpOnly cookie, профиль
- `backend/app/suppliers` — поставщики: клиент API АвтоЕвро и тестовый поставщик
- `backend/app/catalog` — поиск по артикулу, кэш в Redis, скрытие цен без подписки
- `backend/app/billing` — тарифы, подписки, платёжные провайдеры (пока тестовый)
- `backend/app/garage` — гараж и расшифровка VIN
- `backend/app/orders` — корзина, заказы, правила ручной проверки, схема денег (`money.py`)
- `backend/app/delivery` — доставка (пока заглушка с тестовыми ПВЗ)
- `backend/app/admin` — API админки: заказы, пользователи, подписки, платежи, тарифы
- `backend/migrations` — миграции Alembic (тарифы заводятся миграцией)
- `frontend/app/pages` — страницы: главная, поиск, тарифы, вход, кабинет, админка
- `frontend/app/assets/main.css` — тема «Графит» (цвета, кнопки, таблицы)

## Настройки

Все через переменные окружения с префиксом `SOUREX_` (см. `backend/app/core/config.py`).
Главные:

- `SOUREX_AUTOEURO_API_KEY`, `SOUREX_AUTOEURO_DELIVERY_KEY` — ключ API и способ доставки
  АвтоЕвро. Без ключа поиск работает на тестовых данных.
- `SOUREX_ADMIN_EMAILS` — почты администраторов, например `["me@example.ru"]`.
- `SOUREX_MAIL_BACKEND=smtp` и `SOUREX_SMTP_*` — отправка кодов входа. По умолчанию код
  печатается в лог.
- `SOUREX_SUBSCRIBER_MARKUP_PERCENT` — наценка к оптовой цене для подписчиков (по умолчанию 0).
- `SOUREX_AUTOEURO_PAYER_KEY` — плательщик в АвтоЕвро для создания заказов.
- `SOUREX_REVIEW_*` — правила ручной проверки заказов (первый заказ, сумма, подорожание, отказы, без возврата).
- `SOUREX_MONEY_SCHEME` (`resale` / `agent` / `direct`) и `SOUREX_DELIVERY_PROVIDER` — сменные модули,
  ждут решения по АвтоЕвро.

В режиме разработки оплата подписки тестовая: ссылка на оплату сразу её подтверждает.
