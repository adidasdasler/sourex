#!/usr/bin/env bash
# Ежедневный бэкап: база (pg_dump) и файлы пользователей (фото возвратов и отзывов).
# Хранит 14 дней в /var/backups/sourex. Запуск из cron, см. deploy/DEPLOY.md.
set -euo pipefail
cd "$(dirname "$0")/.."
DIR=${BACKUP_DIR:-/var/backups/sourex}
KEEP_DAYS=14
STAMP=$(date +%F_%H%M)
mkdir -p "$DIR"
C="docker compose -f docker-compose.prod.yml --env-file .env.prod"

$C exec -T postgres pg_dump -U sourex -Fc sourex > "$DIR/db_$STAMP.dump.tmp"
mv "$DIR/db_$STAMP.dump.tmp" "$DIR/db_$STAMP.dump"
$C exec -T api tar -C /app -czf - media > "$DIR/media_$STAMP.tar.gz"

find "$DIR" -name 'db_*.dump' -mtime +$KEEP_DAYS -delete
find "$DIR" -name 'media_*.tar.gz' -mtime +$KEEP_DAYS -delete
echo "ok $STAMP $(du -sh "$DIR" | cut -f1)"
