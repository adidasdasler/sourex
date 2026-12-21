# Запуск Sourex на сервере (Hostkey, Ubuntu 24.04)

Займёт около часа. Команды выполняются по SSH на сервере. Пароли и ключи вписываются
только в файл `.env.prod` на сервере, никуда их не пересылайте.

## 0. Что нужно заранее

- **Домен.** У регистратора домена создайте A-запись `sourex.ru` (и `www`), указывающую на IP сервера.
  DNS обновляется от 15 минут до нескольких часов, поэтому сделайте это первым делом.
- **Почта для кодов входа.** На сайт входят по коду из письма, поэтому без SMTP войти не получится.
  Подойдёт ящик `no-reply@ваш-домен` в Яндекс 360 с паролем приложения (smtp.yandex.ru, порт 465).
- Ключ API АвтоЕвро (необязательно: без ключа сайт покажет тестовые предложения).

## 1. Первый вход и защита сервера

```bash
ssh root@IP_СЕРВЕРА
apt update && apt -y upgrade
apt -y install git ufw
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
timedatectl set-timezone Europe/Moscow
```

## 2. Docker

```bash
apt -y install docker.io docker-compose-v2
systemctl enable --now docker
docker run --rm hello-world
```

Если загрузка образов падает с ошибкой 403 или 429 (Docker Hub ограничивает запросы из России),
подключите зеркало и повторите:

```bash
echo '{"registry-mirrors": ["https://mirror.gcr.io"]}' > /etc/docker/daemon.json
systemctl restart docker
```

## 3. Код и настройки

```bash
git clone https://github.com/adidasdasler/sourex.git /opt/sourex
cd /opt/sourex
cp deploy/env.prod.example .env.prod
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env.prod
sed -i "s/^SOUREX_SECRET_KEY=.*/SOUREX_SECRET_KEY=$(openssl rand -hex 32)/" .env.prod
chmod 600 .env.prod
nano .env.prod
```

В `nano` заполните: адрес сайта, свою почту в `SOUREX_ADMIN_EMAILS`, SMTP, ключи АвтоЕвро,
ИНН и ОКТМО. Сохранить: Ctrl+O, Enter, выйти: Ctrl+X.
Пароль базы после первого запуска не меняйте: база создаётся с ним.

## 4. Запуск

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
curl -s localhost:8080/api/health
```

Первая сборка идёт 5–10 минут. Должно быть `{"status":"ok","db":"ok","redis":"ok"}`,
а у всех пяти сервисов (postgres, redis, api, worker, web) статус Up.
Если API не стартует, посмотрите лог: `docker compose -f docker-compose.prod.yml logs api --tail 50`.
Строка про `SOUREX_SECRET_KEY` или `SOUREX_DATABASE_URL` значит, что не заполнен `.env.prod`.

## 5. Nginx и HTTPS

```bash
apt -y install nginx certbot python3-certbot-nginx
cp deploy/nginx-host.conf /etc/nginx/sites-available/sourex
sed -i 's/sourex.ru/ВАШ-ДОМЕН/g' /etc/nginx/sites-available/sourex   # если домен другой
ln -s /etc/nginx/sites-available/sourex /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx
certbot --nginx -d sourex.ru -d www.sourex.ru --redirect -m ВАША_ПОЧТА --agree-tos -n
```

Сертификат продлевается сам (таймер certbot). Проверка: `certbot renew --dry-run`.

## 6. Бэкапы

Каждую ночь в 03:30 сохраняются база и файлы пользователей в `/var/backups/sourex`, хранятся 14 дней.

```bash
/opt/sourex/deploy/backup.sh
(crontab -l 2>/dev/null; echo "30 3 * * * /opt/sourex/deploy/backup.sh >> /var/log/sourex-backup.log 2>&1") | crontab -
```

Бэкап на том же сервере не спасёт, если пропадёт сам сервер. Раз в неделю скачивайте свежий файл к себе:
`scp root@IP_СЕРВЕРА:/var/backups/sourex/db_*.dump .`, или позже настроим копирование в облачное хранилище.

Восстановление базы из бэкапа:

```bash
cd /opt/sourex
docker compose -f docker-compose.prod.yml --env-file .env.prod stop api worker
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T postgres \
  pg_restore -U sourex -d sourex --clean --if-exists < /var/backups/sourex/db_ДАТА.dump
docker compose -f docker-compose.prod.yml --env-file .env.prod start api worker
```

## 7. Проверка после запуска

1. Откройте `https://ваш-домен`: главная, поиск, тарифы.
2. Войдите своей почтой (из `SOUREX_ADMIN_EMAILS`): письмо с кодом должно прийти за минуту.
3. Откройте «Админку», вкладку «Учёт»: предупреждений про ИНН и ОКТМО быть не должно.
4. Кнопка оплаты пока отвечает «Онлайн-оплата подключается»: тестовая оплата на сервере выключена,
   пока не подключим платёжный сервис.

## Обновление

```bash
cd /opt/sourex && ./deploy/update.sh
```

Скрипт делает бэкап, забирает код из ветки main, пересобирает и перезапускает. Миграции базы
применяются сами при старте API.

## Полезные команды

```bash
cd /opt/sourex
C="docker compose -f docker-compose.prod.yml --env-file .env.prod"
$C ps                    # что запущено
$C logs -f api           # лог API (worker, web — аналогично)
$C restart api worker    # перезапуск после правки .env.prod
df -h; docker system df  # место на диске
```
