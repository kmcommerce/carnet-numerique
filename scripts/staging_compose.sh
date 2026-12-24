#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f .env.staging ]]; then
  echo "Missing .env.staging; run python3 scripts/init_staging_env.py first." >&2
  exit 1
fi
exec docker compose --project-name carnet-staging --env-file .env.staging -f compose.staging.yml "$@"
