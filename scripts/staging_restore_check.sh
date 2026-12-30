#!/usr/bin/env bash
# Restore a staging-only dump to a separate temporary database. No production targets.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
compose=(bash scripts/staging_compose.sh)
dump="$(mktemp)"
restore="carnet_restore_$(date +%s)_$RANDOM"
cleanup() {
  "${compose[@]}" exec -T db dropdb -U carnet_staging --if-exists "$restore" >/dev/null 2>&1 || true
  rm -f "$dump"
}
trap cleanup EXIT
"${compose[@]}" exec -T db pg_dump -U carnet_staging -d carnet_demo -Fc > "$dump"
"${compose[@]}" exec -T db createdb -U carnet_staging "$restore"
"${compose[@]}" exec -T db pg_restore -U carnet_staging --exit-on-error -d "$restore" < "$dump"
query="SELECT (SELECT count(*) FROM facilities_facility), (SELECT count(*) FROM patients_patient), (SELECT count(*) FROM visits_visit), (SELECT count(*) FROM labs_labresult), (SELECT count(*) FROM prescriptions_prescription), (SELECT count(*) FROM vaccinations_vaccination), (SELECT count(*) FROM common_operationreceipt), (SELECT count(*) FROM patients_patientaccess);"
source_counts=$("${compose[@]}" exec -T db psql -U carnet_staging -d carnet_demo -Atc "$query")
restore_counts=$("${compose[@]}" exec -T db psql -U carnet_staging -d "$restore" -Atc "$query")
[[ "$source_counts" == "$restore_counts" ]]
echo "PASS: restored staging database; matching counts (facilities|patients|visits|labs|prescriptions|vaccinations|receipts|grants): $restore_counts"
