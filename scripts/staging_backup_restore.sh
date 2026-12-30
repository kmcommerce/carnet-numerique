#!/usr/bin/env bash
# Test one exact encrypted staging backup in a unique temporary database.
# Requires the recovery private key: run on an isolated recovery host or synthetic CI only.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
compose=(bash scripts/staging_compose.sh)
gpg_home="${BACKUP_GPG_HOME:-$HOME/.gnupg-carnet-staging}"
[[ $# == 1 && "$1" == /* && -f "$1" && "$1" == *.pgdump.gpg ]] || { echo "Usage: $0 /absolute/path/to/archive.pgdump.gpg" >&2; exit 2; }
archive="$1"
sidecar="$archive.sha256"
[[ -f "$sidecar" ]] || { echo "ERROR: checksum missing" >&2; exit 1; }
# Never interpret a downloaded checksum as arbitrary paths/commands.
expected=$(cat "$sidecar")
name="${archive##*/}"
actual=$(sha256sum "$archive")
actual="${actual%% *}  $name"
[[ "$expected" == "$actual" ]] || { echo "ERROR: encrypted archive checksum mismatch" >&2; exit 1; }
echo "PASS: encrypted archive checksum"
restore="carnet_restore_$(date +%s)_${RANDOM}_${RANDOM}"
created=0
cleanup() {
  if (( created )); then
    "${compose[@]}" exec -T db dropdb -U carnet_staging --if-exists "$restore" >/dev/null 2>&1 ||
      echo "WARNING: temporary database $restore needs operator cleanup" >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"${compose[@]}" exec -T db createdb -U carnet_staging "$restore"
created=1
# The private key stays on the recovery host. A failed decryption or restore drops ONLY the temporary database.
gpg --homedir "$gpg_home" --decrypt "$archive" |
  "${compose[@]}" exec -T db pg_restore -U carnet_staging --no-owner --no-privileges --exit-on-error -d "$restore"
query="SELECT (SELECT count(*) FROM facilities_facility), (SELECT count(*) FROM patients_patient), (SELECT count(*) FROM visits_visit), (SELECT count(*) FROM labs_labresult), (SELECT count(*) FROM prescriptions_prescription), (SELECT count(*) FROM vaccinations_vaccination), (SELECT count(*) FROM common_operationreceipt), (SELECT count(*) FROM patients_patientaccess);"
counts=$("${compose[@]}" exec -T db psql -X -v ON_ERROR_STOP=1 -U carnet_staging -d "$restore" -Atc "$query")
# Guard the synthetic environment; no report rows or individual patient identifiers are emitted.
real=$("${compose[@]}" exec -T db psql -X -v ON_ERROR_STOP=1 -U carnet_staging -d "$restore" -Atc "SELECT count(*) FROM patients_patient WHERE NOT is_test_data;")
[[ "$real" == 0 ]] || { echo "ERROR: restored archive contains non-synthetic patients" >&2; exit 1; }
echo "PASS: restored exact encrypted archive (facilities|patients|visits|labs|prescriptions|vaccinations|receipts|grants): $counts"
