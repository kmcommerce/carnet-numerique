# Carnet Numérique — isolated staging on the existing GCP VM
**Test records only. Do not point staging at production or restore a real patient database.**
The GitHub Actions staging workflow uses a disposable Docker Compose deployment. It does not provision the VM or change DNS/Caddy.

## Architecture
| | Production (unchanged) | Staging |
|---|---|---|
| Hostname | carnetnumerique.com | staging.carnetnumerique.com (proposed) |
| Checkout | /opt/carnet-numerique | /opt/carnet-staging |
| Compose project | existing production project | carnet-staging |
| PostgreSQL | existing production DB | carnet_demo, user carnet_staging, separate project volume |
| Web port | existing port 8000 | 127.0.0.1:8001 |
| Process | existing deployment | Gunicorn, two workers |
| Data | never accessed by staging | ten synthetic records / two synthetic facilities |
| Communications | existing providers | SMS disabled, email in memory |

## 1. Preflight on the VM
Connect to the existing GCP VM through Compute Engine SSH. Verify its identity against your inventory and that you have authority. Do not run these commands in the production checkout.
```bash
hostname
df -h /
free -h
docker compose version
docker ps --format 'table {{.Names}}\t{{.Ports}}\t{{.Status}}'
sudo ss -ltnp | grep ':8001 ' || true
sudo caddy validate --config /etc/caddy/Caddyfile
```
On the documented e2-medium (2 vCPU / 4 GB RAM, 30 GB disk), check actual free disk and memory before building another image. If insufficient, stop and use a separate VM. Do not prune production images or volumes to make space. Never change the production DNS or its Compose project.

## 2. Checkout and generate independent secrets
Choose the dedicated new directory; stop if it already exists and inspect it rather than replacing it.
```bash
sudo mkdir -p /opt/carnet-staging
sudo chown "$(id -u):$(id -g)" /opt/carnet-staging
git clone --branch review/offline-sync-hardening --single-branch https://github.com/kmcommerce/carnet-numerique.git /opt/carnet-staging
cd /opt/carnet-staging
git rev-parse HEAD
python3 scripts/init_staging_env.py --host staging.carnetnumerique.com --port 8001
```
Use your existing GitHub access method if cloning requires authentication; do not paste access tokens into chat or a shell command. The script creates mode-0600 .env.staging with new credentials; never copy or source the production .env. Never commit .env.staging or print its contents in support logs.

## 3. Build, migrate, seed and start
```bash
cd /opt/carnet-staging
bash scripts/staging_compose.sh build web
bash scripts/staging_compose.sh up -d --wait db
bash scripts/staging_compose.sh run --rm web python manage.py migrate --noinput
bash scripts/staging_compose.sh run --rm web python manage.py check
bash scripts/staging_compose.sh run --rm web python manage.py makemigrations --check --dry-run
bash scripts/staging_compose.sh run --rm seed
bash scripts/staging_compose.sh up -d --wait web
bash scripts/staging_compose.sh ps
curl -fsS -H 'X-Forwarded-Proto: https' http://127.0.0.1:8001/healthz/
```
These commands use an explicitly named Compose project and separate database, not the default docker-compose.yml. No database port is published. The data is fictional and identifiable by the STAGE- patient codes. Seed creates five patients per clinic, one encounter and one lab/prescription/vaccination per patient. Seed is idempotent before device enrollment; it will refuse to overwrite misconfigured users or non-test records. Do not reseed or remove the browser enrollment after testers create pending submissions.

## 4. Hostname and access
After confirming the VM IP in the Cloud Console, add **only** an A record for staging at your DNS provider, targeting the VM's existing IP. Leave @ and www unchanged. Restrict staging to approved tester public IPs at Caddy; do not open TCP 8001 in GCP. Back up the current Caddyfile to a new root-only file, then append a *new* site block, keeping the existing production block unchanged:

```caddyfile
staging.carnetnumerique.com {
    @outside not remote_ip REPLACE_WITH_APPROVED_TESTER_IP_CIDR
    respond @outside "Staging access restricted" 403
    reverse_proxy 127.0.0.1:8001
}
```
Replace the placeholder with the confirmed approved IP/CIDR(s). Test with an SSH tunnel instead if DNS/HTTPS/access control is not ready; the default staging configuration redirects HTTP and uses secure cookies, so a browser needs the dedicated HTTPS origin for full offline tests. Do not disable secure cookies on a public host. Before reloading, validate and review the diff; if validation fails, stop. After reload check both hostnames, without signing into production or querying production records.
```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
curl -fsS https://staging.carnetnumerique.com/healthz/
curl -sS -o /dev/null -w '%{http_code}\n' https://carnetnumerique.com/
```
Run staging smoke from an allowed IP with a secure copy of the staging-only environment (or authorize the VM itself for the staging route), then remove copied credentials:
```bash
python3 scripts/staging_smoke.py --url https://staging.carnetnumerique.com
bash scripts/staging_restore_check.sh
```
Do not use --write on the VM: the disposable CI runs that option to add an extra synthetic encounter and verify replay. The read-only baseline smoke expects the initial ten records and their original visits, so run it before clinic test writes. Reads create audit entries as designed.

## 5. Test logins
Read individual credentials only in your private VM terminal, e.g. `grep '^STAGING_NURSE_A_PASSWORD=' .env.staging` (never share the output publicly). Passwords are independent and randomly generated; no production password is used.

| Username | Role |
|---|---|
| staging_admin | platform administrator (test mode) |
| staging_nurse_a / staging_doctor_a / staging_manager_a | Clinic A |
| staging_nurse_b / staging_doctor_b / staging_manager_b | Clinic B |

Approve individual staging browser enrollments with staging_admin. Connect devices only to the staging origin. Keep real SMS/email off for ordinary synthetic testing; no valid patient phone numbers are seeded. For a separately authorized, allowlisted AvlyText OTP test see SMS_INTEGRATION.md. Live OTP delivery and real-device offline behavior require controlled tests. Do not treat the older dependency pins or this synthetic deployment as production approval.

## 6. Stop and rollback
```bash
cd /opt/carnet-staging
bash scripts/staging_compose.sh down
```
This keeps the staging volume. Remove only the newly added staging Caddy block if necessary, validate, reload, and remove only the staging DNS record. Never use down -v on the production project. After any staging tests, preserve pending encrypted browser queues until reconciled. Use the fresh restore-check database, not production, for backup integrity testing.

## Acceptance evidence
- GitHub Actions staging run: Docker build, PostgreSQL migrations and seed (run twice), Gunicorn startup and health, HTTP scope/snapshot checks, all five sync record kinds and repeated request handling, pg_dump/pg_restore counts. It destroys the disposable stack after the run.
- GCP staging: record separately the VM checkout revision, resource capacity, Caddy validation and distinct hostname, actual health response, synthetic counts, restore results, and manual Android/desktop tests. Until checked, the persistent VM deployment is **not verified**.

## Mandatory administrator MFA and role security
Follow [ROLE_SECURITY.md](ROLE_SECURITY.md) before upgrading: back up, reconcile queued offline work, migrate, enroll each staging administrator via trusted terminal, then restart. Administrator bearer-token access is intentionally disabled; use the MFA browser session. Do not reseed persistent QA data.

## Scheduled encrypted backup (staging only)

See [BACKUP_RECOVERY.md](BACKUP_RECOVERY.md) for public-key-encrypted snapshots, optional dedicated Cloud Storage upload, operator-approved timer, exact-archive restore verification and recovery evidence. The disposable CI checks the encrypted path; real cloud permissions and VM scheduling need independent verification. Do not use production credentials or install the recovery private key on the usual VM.
