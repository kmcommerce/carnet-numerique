#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "${CARNET_APP_DIR:-/opt/carnet-numerique}"
BACKUP_DIR="${CARNET_BACKUP_DIR:-/opt/carnet-numerique/backups}"
BUCKET="${CARNET_BACKUP_BUCKET:-gs://carnet-numerique-2026-carnet-backups}"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
DB_USER="$(grep -E '^POSTGRES_USER=' .env | cut -d= -f2-)"
DB_NAME="$(grep -E '^POSTGRES_DB=' .env | cut -d= -f2-)"
OUT="$BACKUP_DIR/carnet_${STAMP}.sql.gz"
mkdir -p -m 700 "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
TMP="$(mktemp "$BACKUP_DIR/.carnet.XXXXXXXX")"
trap 'rm -f "$TMP"' EXIT
docker compose exec -T db pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "$TMP"
gzip -t "$TMP"
mv "$TMP" "$OUT"
echo "local backup ok: $OUT"
if ! command -v gcloud >/dev/null 2>&1; then
  echo "remote backup not attempted: gcloud unavailable" >&2
  exit 1
fi
if ! gcloud storage cp "$OUT" "$BUCKET/"; then
  echo "remote backup failed; local copy retained" >&2
  exit 1
fi
echo "upload ok: $BUCKET/$(basename "$OUT")"
find "$BACKUP_DIR" -name 'carnet_*.sql.gz' -mtime +14 -delete
