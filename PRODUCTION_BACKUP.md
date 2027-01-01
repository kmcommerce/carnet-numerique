# Production backup cutover (pilot)
Status: candidate; do not install or switch schedules until the production backup
workflow passes and an operator has reviewed the live read-only preflight.

## Existing services
Production is /opt/carnet-numerique, Compose project carnet-numerique, database
carnet, role carnet. Staging is a different Compose project and database.
The existing root 02:00 local plaintext-compressed backup and the user 03:00
backup cron are legacy jobs. Do not remove the working local backup until the new
encrypted local and remote backup is independently verified. Do not manually run
the legacy unencrypted cloud uploader. Historical archives require restricted
permissions and a separate retention/disposal decision.

## New backup
Run scripts/production_backup.sh as cameroondata using a separately reviewed
copy of the script (no Django deployment or database restart is required). It
selects the local Docker socket, the existing production container and exact
database/role. It streams pg_dump custom format into GPG, never writes an
unencrypted dump, verifies SHA-256, atomically publishes a local pair, and
uploads the pair using the fixed production bucket /production prefix and
creation-only generation preconditions. The operation fails if either upload
fails, retaining the encrypted local pair for investigation. It does not
automatically delete any local or remote backups. Monitor disk/bucket growth.

* Generate a separate production encryption-capable recovery key on an
  authorized recovery device; back up the private key securely and keep the
  private key and passphrase off the VM. Never send them in chat or email.
* Import only the independently fingerprint-verified public key into
  ~/.gnupg-carnet-production (mode 700). Do not reuse the staging key.
* Set PRODUCTION_BACKUP_RECIPIENT to the full primary fingerprint, not a
  subkey ID. The script rejects a private key in its VM keyring.
* The production service account must be scoped to the backup bucket with
  create/get/list permissions and no overwrite/delete grant; note the shared VM
  identity also has staging bucket access during the pilot.
* The script expects the exact running Compose project, working-directory
  label, database, and role. If preflight differs, stop and review; do not
  weaken the guards simply to make it run.

## Cutover gates
1. GitHub workflow passes syntax, real GPG + mock failures, and exact archive
   restoration to a disposable PostgreSQL fixture. This is not a production
   restore test.
2. Verify live Compose labels and PostgreSQL identity read-only, check the
   production bucket public access prevention and IAM, and check free disk.
3. Install only the reviewed script from the pinned commit alongside (not over)
   the existing scripts. Generate/verify the separate recovery key first.
4. Manually run the encrypted backup, confirm both cloud objects and the local
   checksum, download the pair using an authorized recovery identity, and
   verify the checksum. Perform authorized recovery on a protected isolated
   environment with sufficient access controls; never restore production
   archives into staging or onto an ordinary developer machine.
5. Set up a separate systemd service/timer with a protected environment file,
   absolute script path, explicit PATH including /snap/bin, and persistent
   scheduling. Check manual service success and first unattended timer run.
6. Only after verification, disable the two legacy cron lines without removing
   unrelated jobs. Keep historical backups protected until a reviewed disposal
   decision. Monitor scheduled failures, disk usage and periodic recovery drills.

No actual production backup or production restore is performed by GitHub Actions.
The hosted test creates its own disposable PostgreSQL database with two
synthetic integer rows and never contacts GCS. Its test key is disposable.
