#!/usr/bin/env bash
set -euo pipefail
cd /opt/carnet-numerique
BACKUP_DIR="/opt/carnet-numerique/backups"
BUCKET="gs://carnet-numerique-2026-carnet-backups"
STAMP="$(date +%Y%m%d_%H%M%S)"
DB_USER="$(grep -E '^POSTGRES_USER=' .env | cut -d= -f2-)"
DB_NAME="$(grep -E '^POSTGRES_DB=' .env | cut -d= -f2-)"
OUT="$BACKUP_DIR/carnet_${STAMP}.sql.gz"
mkdir -p "$BACKUP_DIR"
docker compose exec -T db pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "$OUT"
find "$BACKUP_DIR" -name 'carnet_*.sql.gz' -mtime +14 -delete
echo "backup ok: $OUT"
if command -v gcloud >/dev/null 2>&1; then
  if gcloud storage cp "$OUT" "$BUCKET/" >/dev/null 2>&1; then
    echo "upload ok: $BUCKET/$(basename "$OUT")"
  else
    echo "upload failed (will retry next run)"
  fi
fi
