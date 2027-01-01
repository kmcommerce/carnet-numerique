# Carnet Numérique — technical review and staging gate

Status: first remediation draft; **not approved for production**.

## Scope and findings

Repository inventory includes 235 tracked files: Django apps, models, migrations,
API views and serializers, templates, service worker, browser outbox/cache,
automated tests, configuration, Docker files, CI and backup script. The first
pass concentrated on sync, record writes, permissions, offline storage and
deployment configuration; it is not a completed line-by-line review of every
file or a penetration test.

| Area | First-pass changes | Remaining release gate |
|---|---|---|
| Sync | Five item types, bounded batch, independent visit-linked children, validated replay and facility authorization on child records, creation audit events | Patient/visit conflict and replay semantics across all entry points; durable operation ownership; offline-created parent/child dependency mapping; standalone vaccinations; tested concurrency on PostgreSQL |
| Offline | Transaction completion before acknowledgement, same-tab drain guard, reply validation, retry preservation, safer shell caching and logout warning | Actual browser airplane-mode and restart testing; cold-start offline forms; offline access control, account/facility isolation, local encryption and expiry; recovery UI for failed records |
| Security | Active staff check for batch and visit API, visit facility scoping, append-only visit API, consent authentication | Confirm patient ownership/access rules with clinic operator; apply to staff web views, patient API, snapshots and other routes; audit all access consistently, secure device policy, OTP/login throttling and session revocation, strong secrets, supported dependencies |
| Test/deployment | Whole Django suite and JavaScript unit tests; CI now runs both | PostgreSQL CI result, real staging deploy; replace development server with production WSGI stack; validate reverse proxy, TLS, secrets, static assets, logging, migrations, backup restore |
| Backup | Private file permissions, temporary dump, archive validation, visible upload failure | Verify IAM and retention, encryption, monitoring, isolated restoration and recovery objectives |

Patient records currently do not have an explicit registering-facility
relationship. Decide the legitimate care-team and cross-facility access policy
before applying a blanket filter that could hide newly registered patients.
An authentication check alone does not finish object-level authorization.
Offline record storage is not yet suitable for shared/unmanaged workstations.

## Local test procedure

Use synthetic fixtures only. With development PostgreSQL running:

```sh
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py test -v 1
node --test tests/offline-sync.test.js
```

The first-pass local run used Python 3.12 and an in-memory SQLite override:
80 Django tests passed, system check passed, no migration drift detected.
Three Node unit tests passed. These are not PostgreSQL concurrency tests or
browser integration tests. Existing analytics fixtures emit naive-datetime
warnings; resolve before production.

## Staging and release

1. Provision isolated PostgreSQL, credentials, hostname, HTTPS and secrets.
   Use a dedicated staging backup destination and synthetic data only.
2. Build the draft PR revision and run Django checks and migrations. The
   checked-in Docker Compose uses the development server; configure a
   supported production WSGI server separately before releasing.
3. Verify HTTPS, health check, static assets, authentication, user roles,
   facility blocking, patient/visit detail, audit logs and access-denied paths.
4. On a dedicated test browser, open a form online, disconnect, submit,
   verify queued data survives a reload, reconnect and ensure each item reaches
   the server only once. Simulate session expiration, lost response, two tabs,
   duplicate UUIDs and invalid records. Test both French and English.
5. Test offline access after logout, session expiration and account switching.
   Do not allow real patient data until local records cannot leak to another
   account and a device-loss protocol is approved.
6. Run and restore a staging backup into a new isolated database; verify
   representative synthetic counts and clinical relationships.
7. Review all remaining gates in the table, capture evidence and obtain clinic
   owner approval before merging/releasing or performing any production action.

## Backup and recovery

The repository script defaults to `/opt/carnet-numerique/backups`. It requires
a configured cloud CLI and remote destination; a failed upload returns nonzero
and retains the local copy. Set `CARNET_APP_DIR`, `CARNET_BACKUP_DIR` and
`CARNET_BACKUP_BUCKET` for staging. Restrict access to the backup directory
and bucket, enforce appropriate encryption and alert on unsuccessful runs.
Never restore by piping a dump into the active production database. Restore
into a newly provisioned isolated database with authorized access, verify
integrity and have the incident lead approve any cutover.

## Instructions for clinic staff (staging pilot)

- Use only a clinic-approved, locked device with a dedicated browser profile.
- Before losing connectivity, open the patient and form while online.
- After submission, check the queue status; keep the browser profile and
  reconnect as soon as practical. Do not delete browser data.
- If an item is failed, tell the supervisor before submitting it again.
- Do not sign out until all queued and failed items have been reconciled.
  Signing out can discard pending records after confirmation.
- Never include identifiable patient data in screenshots, GitHub issues or
  support messages.
- In the current version, offline records are not approved for real patient
  data on shared devices.
