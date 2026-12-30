#!/usr/bin/env bash
# Production database backup only; this script never starts, stops, restores,
# migrates, or prunes a database. It requires an independently held public key.
set -euo pipefail
umask 077
die() { echo "ERROR: $*" >&2; exit 1; }
readonly app=/opt/carnet-numerique
readonly cloud=gs://carnet-numerique-2026-carnet-backups/production
readonly account=656718532530-compute@developer.gserviceaccount.com
readonly dir="$HOME/carnet-production-backups/encrypted"
readonly gpg_home="$HOME/.gnupg-carnet-production"
recipient="${PRODUCTION_BACKUP_RECIPIENT:?Set the separately verified production recovery fingerprint}"
[[ "$recipient" =~ ^([0-9a-fA-F]{40}|[0-9a-fA-F]{64})$ ]] || die "Use a full primary fingerprint."
recipient="${recipient^^}"
for cmd in docker gpg gcloud flock sha256sum; do
  command -v "$cmd" >/dev/null || die "Required command missing: $cmd"
done
private_dir() {
  [[ -d "$1" && -O "$1" && ! -L "$1" && "$(stat -c %a "$1")" == 700 ]] ||
    die "Expected operator-owned mode-700 directory: $1"
}
private_dir "$gpg_home"
mkdir -p -m 700 "$HOME/carnet-production-backups" "$dir"
private_dir "$HOME/carnet-production-backups"
private_dir "$dir"
gpg --homedir "$gpg_home" --batch --with-colons --fingerprint --list-keys "$recipient" |
  awk -F: -v expected="$recipient" '$1=="pub"{p=1;next} $1=="fpr" && p{if($10==expected)ok=1;p=0} END{exit !ok}' ||
  die "Production primary fingerprint not found."
secret_keys=$(gpg --homedir "$gpg_home" --batch --with-colons --list-secret-keys)
if grep -q '^sec:' <<< "$secret_keys"; then
  die "The backup VM must not hold a production private recovery key."
fi
exec 9>"$dir/.backup.lock"
flock -n 9 || die "Another production backup is running."
# Explicit local Docker socket, Compose project and config. Ignore ambient Docker
# context/host selection. The existing production project must already be running.
unset DOCKER_CONTEXT DOCKER_HOST
compose=(docker --host unix:///var/run/docker.sock compose --project-directory "$app" --env-file "$app/.env" -f "$app/docker-compose.yml" --project-name carnet-numerique)
cid=$("${compose[@]}" ps -q db)
[[ "$cid" =~ ^[a-f0-9]{12,64}$ ]] || die "Expected exactly one running production database."
identity=$(docker --host unix:///var/run/docker.sock inspect --format '{{index .Config.Labels "com.docker.compose.project"}}|{{index .Config.Labels "com.docker.compose.service"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}|{{.State.Running}}' "$cid")
[[ "$identity" == "carnet-numerique|db|$app|true" ]] || die "Unexpected database container identity."
# Assert the exact production database and role against a read-only SQL query.
db_identity=$(docker --host unix:///var/run/docker.sock exec "$cid" sh -ec '
  test "$POSTGRES_DB" = carnet && test "$POSTGRES_USER" = carnet
  exec psql -X -v ON_ERROR_STOP=1 -U carnet -d carnet -Atc "SELECT current_database(), current_user"
')
[[ "$db_identity" == 'carnet|carnet' ]] || die "Unexpected production database or role."
work=$(mktemp -d "$dir/.pending.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
name="carnet-production-$(date -u +%Y%m%dT%H%M%SZ)-${work##*.}.pgdump.gpg"
# Pin the same inspected container. No plaintext archive is written to the VM.
docker --host unix:///var/run/docker.sock exec "$cid" pg_dump --no-password -U carnet -d carnet -Fc |
  gpg --homedir "$gpg_home" --batch --no-tty --trust-model always --recipient "$recipient" --output "$work/$name" --encrypt
[[ -s "$work/$name" ]] || die "Empty encrypted archive."
(cd "$work" && sha256sum "$name" > "$name.sha256" && sha256sum -c "$name.sha256")
final="$dir/${name%.pgdump.gpg}"
[[ ! -e "$final" ]] || die "Backup path already exists."
mv -T -- "$work" "$final"
echo "PASS: encrypted local production backup: $final/$name"
# Upload archive first, checksum last; the checksum is the completion marker.
# Never overwrite, and keep the local pair even when the remote upload fails.
for file in "$name" "$name.sha256"; do
  gcloud --account="$account" storage cp --if-generation-match=0 "$final/$file" "$cloud/$file" ||
    die "Cloud upload failed; encrypted local pair retained at $final"
done
echo "PASS: encrypted production backup and checksum uploaded to $cloud"
