# Carnet Numérique: encrypted backup and recovery runbook (staging first)

**Status:** implementation for the synthetic staging stack; permanent VM setup and cloud upload/restore require operator verification. Never run against production, copy a production database to staging, or use real patient records in QA. This does not certify legal compliance or production disaster recovery.

## What the workflow does

- The existing Compose wrapper pins project `carnet-staging`, database `carnet_demo`, user `carnet_staging` and service `db`. Refuses backup when a non-test patient is detected. The application and database remain running for a PostgreSQL consistent snapshot.
- Streams PostgreSQL custom-format dump directly into GnuPG encryption using a pinned full recovery public-key fingerprint. No new plaintext dump is written on the backup VM. Private recovery key must never be installed there.
- Uses a private local folder, file lock, unique archive names and atomic directory publication. SHA-256 covers ciphertext; it detects corruption but is not a signature proving who created an archive. Failed dump/encryption never publishes an archive; failed cloud upload keeps the encrypted local copy and returns a failure.
- Optional Cloud Storage upload uses creation-only generation preconditions. Uploads ciphertext first and checksum last, so a complete cloud backup is a pair. The uploader cannot delete or overwrite under its intended IAM policy.
- Restore script checks the exact archive checksum, decrypts and restores into a uniquely named temporary database, verifies key tables and synthetic patient isolation, emits only counts and drops that temporary database. No production restore commands are included.
- Existing offline browser queues are not part of a server database backup. Reconcile queues before recovery cutover. Recovery also needs the matching application revision and private environment/secret configuration: retain these separately, encrypted, with the recovery key custodian. The application secret is essential for encrypted MFA secrets and signed tokens. Never rotate it merely to restore data.

## 1. VM preflight — no changes

On the authorized VM terminal:

```bash
cd /opt/carnet-staging
hostname
git rev-parse HEAD
bash scripts/staging_compose.sh ps
df -h /
command -v gpg
command -v gcloud
```

Expected: `carnet-prod-vm`, verified commit, staging database healthy, adequate free space, paths for `gpg` and (only for off-VM upload) `gcloud`. A missing CLI must be installed by an authorized operator before enabling the corresponding function. Do not change the VM service account, production firewall, Docker project or production checkout merely to enable staging backups.

## 2. Recovery key (trusted recovery workstation, not the VM)

Use a trusted Linux workstation or separately controlled recovery host; install GnuPG if needed. Create a passphrase-protected recovery key using the interactive wizard:

```bash
gpg --full-generate-key
```

Expected: prompts for key type (choose RSA and RSA or a signing primary with encryption subkey), key size (3072 or stronger RSA), expiry, name/email and strong passphrase; confirmation of key creation. Use a staging-specific identity, not a clinician account. List only public fingerprints:

```bash
gpg --list-keys --fingerprint
```

Expected: public primary fingerprint (40 or 64 hex digits) and encryption-capable subkey. Record the entire fingerprint, verify it through a separate trusted channel. Export ONLY the public key (replace the uppercase placeholder):

```bash
gpg --armor --export FULL_RECOVERY_FINGERPRINT > carnet-staging-recovery-public.asc
```

Expected: no console output; a public ASCII-armored key file is created. Securely transfer this public file to the VM home directory; do not export or transfer the private key to the VM. Preserve the private key and its passphrase independently in controlled offline recovery storage, with at least two authorized custodians/recovery arrangements. Test recovery before depending on it. Set a calendar reminder well before key expiration; preserve old keys for older archives.

On the VM:

```bash
install -d -m 700 "$HOME/.gnupg-carnet-staging"
gpg --homedir "$HOME/.gnupg-carnet-staging" --import "$HOME/carnet-staging-recovery-public.asc"
gpg --homedir "$HOME/.gnupg-carnet-staging" --list-keys --fingerprint
```

Expected: one public key imported and the exact verified fingerprint. Compare manually. Do not proceed if different.

## 3. First local encrypted backup (no cloud prerequisites)

```bash
cd /opt/carnet-staging
export BACKUP_RECIPIENT=FULL_RECOVERY_FINGERPRINT
bash scripts/staging_backup.sh
```

Expected: checksum OK, `PASS: encrypted local staging backup: ...`, and `NOTICE: local encrypted backup only; off-VM upload is not configured.` A nonzero exit means failure. Do not interpret checksum alone as proof of restoration. Verify that the archive and its `.sha256` sibling exist in a mode-700 subdirectory of `$HOME/carnet-staging-backups/encrypted`. No automated local deletion is enabled initially; monitor storage. No real patient records or credentials printed.

Also export the exact Git revision and encrypt the staging-only environment separately (not printed and not in Git):

```bash
git rev-parse HEAD
gpg --homedir "$HOME/.gnupg-carnet-staging" --batch --trust-model always \
  --recipient "$BACKUP_RECIPIENT" --encrypt \
  --output "$HOME/carnet-staging-backups/staging-config-$(date -u +%Y%m%dT%H%M%SZ).env.gpg" .env.staging
```

Expected: revision and no plaintext environment output. Securely store the encrypted environment off-VM with the matching database/revision and restrict retrieval; repeat whenever environment changes. Do not use production secrets. Preserve older configuration versions until their corresponding backups expire.

## 4. Cloud Storage (separate authorization and cost review)

Use a NEW dedicated staging-only bucket in a region approved by the project owner; do not choose a production data jurisdiction by inference. Enable uniform bucket-level access and enforced public access prevention. Use Google-managed at-rest encryption in addition to client-side GPG, no public grants and a separately controlled recovery identity. Proposed 30-day minimum backup history; review retention, soft-delete settings and costs before any deletion policy. Never lock an irreversible retention policy without approval.

Use keyless, dedicated upload service identity. Confirm the VM's authorized existing service-account and access scopes; do not replace it or grant project-wide privileges. Prefer creation-only rights; the gcloud CLI also documents object get/list requirements, so if required grant a bucket-scoped dedicated custom role containing only storage.objects.create/get/list (no delete, no IAM admin); only ciphertext is readable. No service-account JSON key files or personal account credentials on the VM. Verify the uploader cannot delete/overwrite and a separate recovery operator can download. The script requires an explicitly configured service-account email and a bucket's /staging prefix. If gcloud needs permissions beyond these, stop, investigate and do not grant broad roles. Set up and test IAM/cloud billing separately before enabling.

Set `BACKUP_GCS_URI=gs://YOUR_DEDICATED_BUCKET/staging` and `BACKUP_GCS_ACCOUNT=YOUR_UPLOAD_SERVICE_ACCOUNT` in the service environment file below. Actual cloud bucket creation, permission checks, upload, download and restore are not performed by CI. An archive without its checksum is incomplete; do not treat as a recovery point. Keep failed-upload local artifacts; investigate and retry with a fresh backup, not overwrites.

References: https://cloud.google.com/storage/docs/uploading-objects ; https://cloud.google.com/storage/docs/access-control/iam-roles ; https://cloud.google.com/storage/docs/request-preconditions ; https://cloud.google.com/storage/docs/lifecycle

## 5. Schedule only after successful manual backup and recovery test

Install per-user units, not a root cron job. Configure the environment in a mode-600 file.

```bash
install -d -m 700 "$HOME/.config/carnet" "$HOME/.config/systemd/user"
install -m 644 deploy/systemd/carnet-staging-backup.service "$HOME/.config/systemd/user/"
install -m 644 deploy/systemd/carnet-staging-backup.timer "$HOME/.config/systemd/user/"
nano "$HOME/.config/carnet/staging-backup.env"
chmod 600 "$HOME/.config/carnet/staging-backup.env"
```

Expected: files installed; editor opens and no secrets output. Set the following (replace placeholders, use absolute paths; omit both cloud lines until GCS is approved and ready):

```text
BACKUP_DIR=/home/cameroondata/carnet-staging-backups/encrypted
BACKUP_GPG_HOME=/home/cameroondata/.gnupg-carnet-staging
BACKUP_RECIPIENT=FULL_RECOVERY_FINGERPRINT
# BACKUP_GCS_URI=gs://YOUR_DEDICATED_BUCKET/staging
# BACKUP_GCS_ACCOUNT=YOUR_UPLOAD_SERVICE_ACCOUNT
```

Enable persistent user service only with authorized operator confirmation:

```bash
sudo loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user start carnet-staging-backup.service
systemctl --user enable --now carnet-staging-backup.timer
systemctl --user list-timers carnet-staging-backup.timer
```

Expected: manual service succeeds, timer enabled and next run near 02:15 UTC (up to five-minute jitter). If user services are unavailable, stop rather than setting a root workaround. Check status and journals:

```bash
systemctl --user status carnet-staging-backup.service --no-pager
journalctl --user -u carnet-staging-backup.service -n 30 --no-pager
```

Expected: completed successfully (oneshot becomes inactive/dead), local PASS and optional cloud PASS, no secrets or patient values. A failed service requires investigation; monitoring alert delivery is a separate step. Stop timer if maintenance requires:

```bash
systemctl --user disable --now carnet-staging-backup.timer
```

Expected: timer stopped and symlink removed; archives remain.

## 6. Recovery drill (weekly, on independent recovery host)

Use a separate trusted recovery environment with staging checkout, Compose wrapper and dedicated staging database. Download/copy one exact encrypted pair using the separate recovery identity. Do not install the private key on the normal VM. Do not reuse production configuration. Ensure the recovery host's GPG home contains the corresponding protected private key and that the isolated db service is healthy. Execute:

```bash
BACKUP_GPG_HOME=/absolute/path/to/recovery-keyring \
  bash scripts/staging_backup_restore.sh /absolute/path/to/archive.pgdump.gpg
```

Expected: ciphertext checksum PASS, key passphrase prompt if required, restored counts and `PASS: restored exact encrypted archive`. The script drops only the unique temporary restore database. Check cleanup warnings; a corrupt/missing archive or wrong key must fail. For a full recovery drill, also test app boot in separate synthetic environment using the matching encrypted configuration and commit, login/MFA, sample authorized record and sync. That full recovery is not claimed by the automated table-count test.

## 7. Due diligence evidence and operational boundaries

Record UTC backup/restore timestamps, commit, archive ciphertext checksum, archive bytes, backup destination category (local/cloud), success/failure, restored aggregate counts, measured restore duration and operator initials. Keep credentials, key fingerprint sharing details, patient identifiers and private infrastructure details out of external funding materials. Store signed-off evidence in a restricted project register. A daily successful backup suggests up to 24 h (plus jitter/delay/failure) of potential loss; actual recovery point and recovery time must be measured. No PITR, remote alert delivery, automatic local deletion, or production rollout is included. Off-VM archive, key escrow, retrieval, full app restore and monitoring are required before claiming disaster readiness. Review local disk usage weekly.
