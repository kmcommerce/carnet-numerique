#!/usr/bin/env bash
# Synthetic staging database only. Stream the dump into public-key encryption.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
compose=(bash scripts/staging_compose.sh)
dir="${BACKUP_DIR:-$HOME/carnet-staging-backups/encrypted}"
gpg_home="${BACKUP_GPG_HOME:-$HOME/.gnupg-carnet-staging}"
recipient="${BACKUP_RECIPIENT:?Set BACKUP_RECIPIENT to the verified full recovery-key fingerprint}"
cloud="${BACKUP_GCS_URI:-}"
account="${BACKUP_GCS_ACCOUNT:-}"
die() { echo "ERROR: $*" >&2; exit 1; }
[[ "$recipient" =~ ^([0-9a-fA-F]{40}|[0-9a-fA-F]{64})$ ]] || die "Use a complete recovery-key fingerprint."
[[ "$dir" == /* && "$gpg_home" == /* ]] || die "Backup and GPG paths must be absolute."
[[ -d "$gpg_home" ]] || die "Import the recovery public key first."
[[ -O "$gpg_home" && ! -L "$gpg_home" && "$(stat -c %a "$gpg_home")" == 700 ]] || die "GPG directory must be owned by the operator and mode 700."
mkdir -p -m 700 "$dir"
[[ -O "$dir" && ! -L "$dir" && "$(stat -c %a "$dir")" == 700 ]] || die "Backup directory must be owned by the operator and mode 700."
if [[ -n "$cloud" ]]; then
  [[ "$cloud" =~ ^gs://[a-z0-9][a-z0-9._-]+/staging$ ]] || die "Use a dedicated bucket's /staging prefix."
  [[ "$account" =~ ^[a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+\.gserviceaccount\.com$ ]] || die "Specify the dedicated upload service account."
  command -v gcloud >/dev/null || die "Install gcloud CLI for cloud upload."
fi
command -v gpg >/dev/null || die "Install GnuPG."
# Validate that the primary fingerprint, not merely a short key ID, is pinned.
gpg --homedir "$gpg_home" --batch --with-colons --fingerprint --list-keys "$recipient" |
  awk -F: -v expected="$(printf '%s' "$recipient" | tr '[:lower:]' '[:upper:]')" '$1=="pub"{primary=1;next} $1=="fpr" && primary{if($10==expected)ok=1;primary=0} END{exit !ok}' ||
  die "Recovery public key fingerprint not found."
exec 9>"$dir/.backup.lock"
flock -n 9 || die "Another backup is running."
# Fail closed before uploading anything if a non-synthetic record appears in staging.
real=$("${compose[@]}" exec -T db psql -X -v ON_ERROR_STOP=1 -U carnet_staging -d carnet_demo -Atc "SELECT count(*) FROM patients_patient WHERE NOT is_test_data;")
[[ "$real" == 0 ]] || die "Staging contains non-synthetic patients; investigate without uploading."
work=$(mktemp -d "$dir/.pending.XXXXXXXX")
cleanup() { rm -rf -- "$work"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
name="carnet-demo-$(date -u +%Y%m%dT%H%M%SZ)-${work##*.}.pgdump.gpg"
# A failed pg_dump (even after writing some bytes) or failed encryption must not publish anything.
"${compose[@]}" exec -T db pg_dump -U carnet_staging -d carnet_demo -Fc |
  gpg --homedir "$gpg_home" --batch --no-tty --trust-model always --recipient "$recipient" --output "$work/$name" --encrypt
[[ -s "$work/$name" ]] || die "Empty encrypted output."
(cd "$work" && sha256sum "$name" > "$name.sha256" && sha256sum --check "$name.sha256")
# Move the complete directory atomically; no partial dump is reported as a successful local backup.
final="$dir/${name%.pgdump.gpg}"
[[ ! -e "$final" ]] || die "Backup name already exists."
mv -T -- "$work" "$final"
echo "PASS: encrypted local staging backup: $final/$name"
if [[ -n "$cloud" ]]; then
  # Random, unique name and creation-only generation precondition. Checksum is uploaded last.
  # Do not delete the local copy even if upload succeeds or fails.
  if ! gcloud --account="$account" storage cp --if-generation-match=0 "$final/$name" "$cloud/$name"; then
    die "Cloud archive upload failed; encrypted local copy retained at $final"
  fi
  if ! gcloud --account="$account" storage cp --if-generation-match=0 "$final/$name.sha256" "$cloud/$name.sha256"; then
    die "Cloud checksum upload failed; encrypted local copy retained at $final"
  fi
  echo "PASS: encrypted backup and checksum uploaded to $cloud"
else
  echo "NOTICE: local encrypted backup only; off-VM upload is not configured."
fi
