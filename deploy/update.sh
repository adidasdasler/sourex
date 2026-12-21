#!/usr/bin/env bash
# Выкладка новой версии: бэкап, свежий код из main, пересборка. Миграции базы API делает сам при старте.
set -euo pipefail
cd "$(dirname "$0")/.."
./deploy/backup.sh
git pull --ff-only origin main
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker image prune -f >/dev/null
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
