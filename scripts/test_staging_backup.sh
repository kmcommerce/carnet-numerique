#!/usr/bin/env bash
# Local safety tests with real GnuPG and mocked Docker/GCS (no production or cloud access).
set -euo pipefail
umask 077
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/repo/scripts" "$root/bin" "$root/key"
cp "$(dirname "$0")"/staging_{backup,backup_restore,compose}.sh "$root/repo/scripts/"
touch "$root/repo/.env.staging"
export BACKUP_DIR="$root/backups" BACKUP_GPG_HOME="$root/key"
export PATH="$root/bin:$PATH" MOCK_LOG="$root/mock.log"
unset BACKUP_GCS_URI BACKUP_GCS_ACCOUNT
if [[ "${MOCK_GPG:-0}" == 1 ]]; then
  echo "NOTICE: mocked GPG for shell-control-flow tests only; no cryptographic verification."
  export BACKUP_RECIPIENT=0123456789ABCDEF0123456789ABCDEF01234567
  cat > "$root/bin/gpg" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
case " $* " in
  *" --list-keys "*) printf 'pub::::::::::\nfpr:::::::::%s:\n' "$BACKUP_RECIPIENT";;
  *" --encrypt "*) while [[ "$1" != --output ]]; do shift; done; cat > "$2";;
  *" --decrypt "*) cat "${@: -1}";;
  *) exit 1;;
esac
MOCK
  chmod +x "$root/bin/gpg"
else
  gpg --homedir "$BACKUP_GPG_HOME" --batch --pinentry-mode loopback --passphrase "" --quick-generate-key "Synthetic backup test" default default 1d
  export BACKUP_RECIPIENT="$(gpg --homedir "$BACKUP_GPG_HOME" --batch --with-colons --fingerprint --list-keys | awk -F: '$1=="fpr"{print $10;exit}')"
fi
cat > "$root/bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
[[ "$*" == *'--project-name carnet-staging --env-file .env.staging -f compose.staging.yml exec -T db'* ]]
case " $* " in
  *" pg_dump "*) printf 'SYNTHETIC MOCK DUMP'; [[ "${FAIL_DUMP:-0}" != 1 ]];;
  *" createdb "*) echo create >> "$MOCK_LOG";;
  *" pg_restore "*) [[ "$(cat)" == 'SYNTHETIC MOCK DUMP' ]];;
  *" dropdb "*) echo drop >> "$MOCK_LOG";;
  *" psql "*) if [[ "$*" == *'WHERE NOT is_test_data'* ]]; then echo "${MOCK_REAL:-0}"; else echo '2|10|10|10|10|10|0|10'; fi;;
  *) exit 1;;
esac
MOCK
cat > "$root/bin/gcloud" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
[[ "$*" == *'storage cp --if-generation-match=0'* ]]
[[ "$*" == *'gs://dedicated-test-bucket/staging/'* ]]
echo upload >> "$MOCK_LOG"
[[ "${FAIL_UPLOAD:-0}" != 1 ]]
MOCK
chmod +x "$root/bin/"*
script="$root/repo/scripts/staging_backup.sh"
restore="$root/repo/scripts/staging_backup_restore.sh"
bash "$script"
archive=$(find "$BACKUP_DIR" -name '*.pgdump.gpg' -print -quit)
bash "$restore" "$archive"
[[ "$(cat "$MOCK_LOG")" == $'create\ndrop' ]]
echo "PASS: encrypted artifact can be restored; isolated DB created and dropped"
before=$(find "$BACKUP_DIR" -name '*.pgdump.gpg' | wc -l)
if FAIL_DUMP=1 bash "$script"; then exit 1; fi
if MOCK_REAL=1 bash "$script"; then exit 1; fi
[[ "$(find "$BACKUP_DIR" -name '*.pgdump.gpg' | wc -l)" == "$before" ]]
echo "PASS: failed dump and non-synthetic records do not publish backups"
export BACKUP_GCS_URI=gs://dedicated-test-bucket/staging BACKUP_GCS_ACCOUNT=backup@test.iam.gserviceaccount.com
if FAIL_UPLOAD=1 bash "$script"; then exit 1; fi
[[ "$(find "$BACKUP_DIR" -name '*.pgdump.gpg' | wc -l)" == "$((before+1))" ]]
bash "$script"
[[ "$(find "$BACKUP_DIR" -name '*.pgdump.gpg' | wc -l)" == "$((before+2))" ]]
[[ "$(grep -c upload "$MOCK_LOG")" == 3 ]]
echo "PASS: upload failure preserves local archive; successful upload sends archive and checksum"
printf 'tamper' >> "$archive"
if bash "$restore" "$archive"; then exit 1; fi
[[ "$(grep -c create "$MOCK_LOG")" == 1 ]]
echo "PASS: checksum mismatch is rejected before database creation"
