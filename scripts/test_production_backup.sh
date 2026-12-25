#!/usr/bin/env bash
# Real GPG encryption, fake Docker and GCS; no live database or cloud access.
set -euo pipefail
umask 077
script="$(cd "$(dirname "$0")" && pwd)/production_backup.sh"
mode="${1:-mock}"
[[ "$mode" == mock || "$mode" == --postgres ]] || exit 2
if [[ "$mode" == --postgres ]]; then
  [[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]] || { echo 'Disposable hosted CI only' >&2; exit 1; }
fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/home"
mkdir -p "$HOME" "$tmp/bin" "$tmp/recovery" "$HOME/.gnupg-carnet-production" "$tmp/cloud"
chmod 700 "$tmp/recovery" "$HOME/.gnupg-carnet-production"
gpg --homedir "$tmp/recovery" --batch --pinentry-mode loopback --passphrase '' --quick-generate-key 'Disposable production backup tests' default default 1d
export PRODUCTION_BACKUP_RECIPIENT
PRODUCTION_BACKUP_RECIPIENT=$(gpg --homedir "$tmp/recovery" --batch --with-colons --fingerprint --list-keys | awk -F: '$1=="fpr" && !seen{print $10;seen=1}')
gpg --homedir "$tmp/recovery" --batch --export "$PRODUCTION_BACKUP_RECIPIENT" |
  gpg --homedir "$HOME/.gnupg-carnet-production" --batch --import
export TEST_CLOUD="$tmp/cloud"
if [[ "$mode" == mock ]]; then
cat > "$tmp/bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -eu
[[ "$1 $2" == '--host unix:///var/run/docker.sock' ]]
shift 2
case "$*" in
  'compose --project-directory /opt/carnet-numerique --env-file /opt/carnet-numerique/.env -f /opt/carnet-numerique/docker-compose.yml --project-name carnet-numerique ps -q db')
    echo abcdef123456 ;;
  "inspect --format "*)
    echo "${TEST_IDENTITY:-carnet-numerique|db|/opt/carnet-numerique|true}" ;;
  'exec abcdef123456 sh -ec '*)
    echo "${TEST_DB:-carnet|carnet}" ;;
  'exec abcdef123456 pg_dump --no-password -U carnet -d carnet -Fc')
    printf 'synthetic pg_dump stream\n'
    [[ "${TEST_DUMP_FAIL:-0}" == 0 ]] ;;
  *) echo "Unexpected docker command" >&2; exit 99 ;;
esac
MOCK
fi
cat > "$tmp/bin/gcloud" <<'MOCK'
#!/usr/bin/env bash
set -eu
[[ "$1 $2 $3 $4" == '--account=656718532530-compute@developer.gserviceaccount.com storage cp --if-generation-match=0' ]]
[[ "$6" == gs://carnet-numerique-2026-carnet-backups/production/* ]]
[[ "${TEST_UPLOAD_FAIL:-0}" == 0 ]]
[[ ! -e "$TEST_CLOUD/${6##*/}" ]]
cp "$5" "$TEST_CLOUD/${6##*/}"
MOCK
chmod +x "$tmp/bin/"*
export PATH="$tmp/bin:$PATH"
root="$HOME/carnet-production-backups/encrypted"
count_pairs() { find "$root" -name '*.pgdump.gpg' -type f | wc -l; }
expect_failure() {
  if "$@"; then echo 'FAIL: unexpected success' >&2; exit 1; fi
}
bash "$script"
[[ "$(count_pairs)" == 1 ]]
archive=$(find "$root" -type f -name '*.pgdump.gpg' -print -quit)
(cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256")
cmp "$archive" "$TEST_CLOUD/$(basename "$archive")"
cmp "$archive.sha256" "$TEST_CLOUD/$(basename "$archive").sha256"
if [[ "$mode" == --postgres ]]; then
  # Only run on the disposable GitHub-hosted fixture, never the production VM.
  [[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
  docker exec carnet-numerique-db-1 createdb -U carnet restore_fixture
  gpg --homedir "$tmp/recovery" --batch --decrypt "$archive" |
    docker exec -i carnet-numerique-db-1 pg_restore --exit-on-error -U carnet -d restore_fixture
  [[ "$(docker exec carnet-numerique-db-1 psql -X -U carnet -d restore_fixture -Atc 'SELECT count(*) FROM synthetic_fixture')" == 2 ]]
  echo 'PASS: exact encrypted PostgreSQL archive restored into disposable database'
  exit 0
fi
gpg --homedir "$tmp/recovery" --batch --decrypt "$archive" | cmp - <(printf 'synthetic pg_dump stream\n')
expect_failure env TEST_IDENTITY='carnet-staging|db|/opt/carnet-staging|true' bash "$script"
expect_failure env TEST_DB='carnet_demo|carnet_staging' bash "$script"
expect_failure env TEST_DUMP_FAIL=1 bash "$script"
[[ "$(count_pairs)" == 1 ]]
[[ -z "$(find "$root" -type d -name '.pending.*' -print -quit)" ]]
expect_failure env TEST_UPLOAD_FAIL=1 bash "$script"
[[ "$(count_pairs)" == 2 ]]
[[ "$(find "$TEST_CLOUD" -type f | wc -l)" == 2 ]]
echo 'PASS: production backup encryption, target guards, partial-dump cleanup, upload failure and recovery tests'
