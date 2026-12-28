# Critical security hardening — staging handover

This branch addresses the seven critical findings from the December 2026 review. It is a draft, not a production approval. Use synthetic data only until all gates below pass.

## F01 / F03 — clinical access and administration

* Nurses and doctors require an active account and an active, explicitly approved facility; advisors require a test facility, test staff profile and test mode. Platform superusers remain trusted global operators; normal facility staff cannot access platform-wide reports or administration.
* A PatientAccess row authorizes a facility to access a patient. Registration creates the row automatically. Migration 0010 backfills existing visit-to-facility relationships, but does **not** authorize unrelated facilities or share their history. Patients without an existing care relationship must be reviewed by a platform administrator.
* After confirming the patient's identity and documenting authorization, a platform administrator can add a PatientAccess grant through Django admin. Leave share_history off unless the patient has authorized sharing; use expiry when appropriate. Remove the grant on withdrawal. Audit the approval using Django admin's change history and clinic consent records. Historical standalone vaccinations without a visit are restricted to platform administrators pending reconciliation.
* Owners/managers manage nurses and doctors at their own approved facility only. Deactivation retains medical records. Platform-wide administration and CSV exports require superuser. Existing managers/advisors must use appropriate scoped workflows, not elevated privileges.

## F02 / F05 — authentication and configuration

* Patient OTPs activate the account only after successful verification bound to the initiating signup challenge, are purpose-bound (signup/reset), expire after ten minutes, are consumed once, allow five guesses, impose a one-minute resend cooldown and at most five challenges per hour. Password reset revokes existing portal sessions and bearer tokens. Existing patient portal accounts must reset/verify their registered phone once after migration: historical verification cannot be established safely from old password hashes.
* Production startup refuses fallback/short secrets, insecure cookies/HTTP, missing database password, unconfigured SMS provider (AvlyText or Twilio) and non-SMTP email. Set CARNET_ENV=production, fill all fields in .env.production.example, and configure real SMS delivery and SMTP. Development uses CARNET_ENV=development; CI uses CARNET_ENV=test. SMS disabled or unsupported returns failure and never prints codes/phone numbers. See SMS_INTEGRATION.md for the restricted staging opt-in and provider configuration.
* Staff passwords and identity providers remain separate from patient authentication. Provision individual staff accounts with strong passwords, access review, and device lock.

## F04 — managed-device offline vault

* Offline storage is **disabled by default**. Enable OFFLINE_MANAGED_DEVICES=true only in a controlled staging environment or on a deployment restricted to managed, individually assigned devices with full-disk encryption, browser updates, device lock, and remote-wipe policy. The flag also requires individual device approval: an eligible staff member visits /offline-device/, requests approval with a device label, and a platform administrator checks the physical device and approves the OfflineDevice row through Django admin. Revoke approval to deny future leases. The token is a browser enrollment identifier, not hardware attestation.
* Only eligible clinical staff may obtain an authenticated, no-store offline lease, valid for four hours. AES-GCM encrypts record payloads before IndexedDB persistence (opaque submission IDs, numeric cache keys and queue status remain storage metadata), with account/facility/device/test-mode specific stores. The lease key is held in sessionStorage, not in the database. It is not protection against XSS, an unlocked browser profile, a privileged local attacker, or compromised server secrets. Never cache live authenticated HTML.
* Logout locks the key, does not discard encrypted pending records; online sign-in to the same account/facility/approved browser restores access. Record snapshots older than four hours are not displayed. Revocation cannot be delivered to a disconnected device until it reconnects or its lease expires. Do not share browser profiles.
* **Legacy plaintext outbox:** before deploying, on every old device reconnect, sign in as its original operator, synchronize and resolve failed submissions; verify against server records. Back up/reconcile any outstanding records under clinic supervision. Only after documented reconciliation remove the old origin-wide carnet-outbox IndexedDB and legacy caches using browser developer tools. The new vault deliberately never opens or silently assigns the old database to a user. Do not clear it before reconciliation.
* The vault key is derived from the server secret and scope (including enrollment ID); clearing the browser enrollment cookie can orphan its pending outbox; do not remove the browser profile before reconciliation. drain all managed devices and reconcile outstanding entries before secret rotation, facility transfer, or account removal. Keep protected backups of configuration and use a documented recovery procedure. Failed items remain encrypted; staff must contact their clinic administrator to reconcile discrepancies. Never blindly retry with a new UUID.

## F06 — synchronization

Use a stable client UUID for each submission: direct API via Idempotency-Key or client_uuid, HTML via hidden submission UUID, batch via item client_uuid. The receipt is created atomically with the record and audit entry. It binds actor, facility/test scope, record kind and exact JSON request digest; same actor/scope and same payload replays, changed payload or different actor fails. Legacy UUIDs without receipts require human reconciliation. The data model remains append-only for visits and independent clinical children. Patient API update/delete is disabled pending a scoped amendment workflow.

Batch parents can be referenced by patient_client_uuid (visit) or visit_client_uuid (independent lab/prescription/vaccination); submit parent first. Parent receipts must belong to the same actor and scope. A failed parent means dependent operations must be reconciled/retried after the parent succeeds. The current clinic UI still creates labs, prescriptions and vaccinations within a visit; independent entries are supported in the API.

## F07 — seed and cleanup

Never run these commands against the clinic database. They require CARNET_ENV=development or test, SEED_MODE=true and an isolated database named carnet_demo or carnet_test (or in-memory SQLite), and reject any non-test clinical/staff data. Demo staff accounts have unusable passwords after any seed run; assign individual passwords only on the isolated deployment. Cleanup defaults to a no-op unless --confirm is passed. Use cleanup_test_data --confirm or seed_test_data --clean --confirm, after a verified backup; cleanup deactivates associated test staff. The Airflow DAG is manual (schedule=None).

## Staging acceptance checklist (not yet executed here)

1. Back up PostgreSQL and configuration. Restore into an isolated staging database; verify restore counts and check for prior duplicate phone numbers, existing care relationships and legacy UUIDs.
2. Configure a separate staging hostname/credentials, follow DEPLOYMENT.md, and run:
   ```bash
   docker compose exec web python manage.py check --deploy
   docker compose exec web python manage.py migrate --plan
   docker compose exec web python manage.py migrate
   docker compose exec web python manage.py test -v 1
   ```
   CI must pass against PostgreSQL; the local check used SQLite, which does not validate PostgreSQL locking/concurrent transactions.
3. Test two approved clinics, an unapproved clinic, a manager, an advisor, and a regular user: patient list, search, card, consent, snapshot, visit, API, reports, admin and replay. Confirm cross-facility history is unavailable unless explicitly granted.
4. Test signup, SMS delivery failure, invalid code limit, expiration, resend, wrong-purpose OTP, concurrent OTP use, reset, and invalidation of prior patient sessions.
5. With synthetic records and controlled Android/desktop browsers, enable offline storage, open patient/visit forms, disconnect, queue, reconnect, verify a single server record, then test account switching, logout, expired leases, restart, multiple tabs, duplicate UUID conflicts, parent mapping and device/facility revocation. Inspect IndexedDB for absence of plaintext PHI and confirm the legacy store has been reconciled. Offline navigation uses public shells; forms must already be open when connectivity is lost.
6. Confirm encrypted records can be recovered on reauthentication, failed records are visible on the offline-device page and can be retried unchanged, and no protected patient responses appear in browser cache. Test backups and secret-rotation procedure before allowing real patient records.
7. Only after all gates pass, review and approve the PR, schedule deployment, and obtain signoff from clinic management and data protection reviewers. Do not merge or deploy this branch solely because local tests pass.

## Staging stack
See [STAGING_DEPLOYMENT.md](STAGING_DEPLOYMENT.md) for the separate Compose/Gunicorn deployment, isolated PostgreSQL seed of two clinics and ten synthetic patients, HTTP smoke tests and restore rehearsal. The workflow is disposable; the persistent GCP deployment is a separate verification gate.
