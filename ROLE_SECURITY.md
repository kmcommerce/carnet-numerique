# Role security, credential revalidation, invitations and administrator MFA

## Policy for the Cameroon pilot (validate clinical scope locally)

| Role | Workspace / allowed actions |
|---|---|
| Facility owner | Verified personal profile; submit facilities and personnel, including managers; suspend assigned staff. No clinical record access. |
| Clinic manager | Manage personnel of own approved facility, excluding other managers; no clinical record access. |
| Doctor | Authorized patient records, diagnosis/visit, prescriptions, laboratory results and vaccinations. Approved managed device offline. |
| Nurse | Authorized patient records, registration, nursing notes and vaccinations; no formal diagnosis, prescription or laboratory-result creation. Approved managed device offline. |
| Receptionist | Online patient registration and limited facility-scoped identity lookup; no clinical history, snapshots, generic API or offline vault. |
| Laboratory technician | Online exact patient-code search of authorized encounters at assigned facility, view/write lab results; no full history or prescriptions. |
| Pharmacist | Online exact patient-code search of existing prescriptions at assigned facility; one completed dispensing record per prescription, no prescription creation/edit. |
| Platform administrator | MFA-protected oversight, facility/owner/personnel verification, credential review history, reports and grant/device governance; no clinical write operations through the application. |
| Legacy test adviser | Only synthetic test-mode access, not a production clinical role. |

These are conservative MVP permissions, not an assertion of Cameroon professional scope law. Confirm with local clinical/regulatory reviewers. Pharmacy dispensing is not inventory, billing, partial supply or substitution; lab workflow is result entry, not full order/specimen tracking. Reception/lab/pharmacy intentionally online-only. A privileged infrastructure operator remains a trusted party; database administrators must be separately controlled.

## Credential review and invitations

1. Owner/manager submits staff with personal email. Regulated roles require registration number and issuing authority; manager and receptionist do not need a clinical registration number. Owners may nominate managers, assigned managers may not.
2. Administrator independently verifies legal identity, personal mailbox/contact, professional qualifications, applicable scope and present authorization. Confirm with the competent issuing bodies, not the number alone. Record an internal reference (not confidential document contents), decision reason and applicable expiry date. Next review defaults to 365 days and cannot exceed expiry or one year.
3. Approval unlocks an invitation, not the new account. The link expires after 24 hours, is single-use, and mails only to the approved address; staff choose their own validated password. The token is in a URL fragment, submitted in a POST body, never in a server URL. Verify their mailbox and identity independently; possession of an invitation does not prove professional licensing.
4. Staging only: a synthetic staff invitation is shown to the MFA-authenticated administrator. Copy it to an incognito/private window during synthetic testing. Staging does not send real email. Production requires working SMTP and sender configuration; test delivery and avoid logging request bodies, tokens, OTPs or passwords. An invitation delivery error leaves the account inactive; use Resend invitation. If the email changes or password recovery is requested, prior password is invalidated and the account must activate again. Privileged administrator password recovery is an operator procedure, not the staff reset workflow.
5. Staff list shows current status, expiration, review due and credential history. Filter Credential review required; review regularly. Expiry / overdue review denies subsequent web, clinical API and sync operations; no scheduled reminder email is included. Approve renewed credentials with a new review reference. Suspension records reason and immediately denies online access. An owner may request reapproval, not activate. Existing pending accounts from earlier versions are migrated to invitation-required with unusable temporary passwords, and non-superuser clinic personnel lose accidental Django admin flags.
6. Document upload is deliberately **not implemented**. Retain only non-sensitive verification references; follow a separate secure evidence-handling process, never patient storage.

Credential review events record date, reviewer, reason, reference, role, registration identity and applicable deadlines. They are read-only in ordinary admin UI. Existing credentials that have no new periodic deadline require revalidation. In production unverified regulated clinicians are blocked by default, including historical nurse/receptionist accounts. Stage and development preserve synthetic legacy seed login for QA. Plan credential reviews and account reclassification before production deployment, during a controlled maintenance window. Do not relabel a receptionist as a nurse.

## MFA setup and recovery (staging VM)

MFA is mandatory for Django privileged staff/superusers in both staging and production. Password-only administrator JWT issuance, refresh and authentication are denied (including existing bearer tokens); admin reports can still be accessed through an MFA-verified browser session. Standard clinician JWTs remain unchanged subject to role and credential checks. Admin browser session requires a six-digit TOTP from a provisioned authenticator, expires after eight hours, disallows replay, and locks after five failed attempts for five minutes. Secrets are encrypted with a key derived from DJANGO_SECRET_KEY. Rotate/re-enroll if the application key is rotated. No self-enrollment, email OTP, recovery codes or MFA bypass. Operator recovery requires independently verified identity.

After database backup, build, stop web and migrate the staging stack, **before restarting web**, run from /opt/carnet-staging:
    bash scripts/staging_compose.sh run --rm --no-deps web python manage.py enroll_admin_mfa franck_staging_admin

Use the actual username; if the staging admin is also needed, enroll staging_admin separately. Input confidential setup key to a time-based authenticator (6 digits, 30 seconds). Never paste keys in tickets, chat, screenshots, logs or commits. Securely hand individual setup keys to the corresponding administrator only after identity verification, preferably through direct trusted enrollment. Verify administrator sign-in, correct TOTP access, and that other accounts cannot use admin tools. To replace a lost device the trusted VM operator verifies identity and runs the same command with --rotate; prior codes and verified sessions are invalidated. Keep VM console/SSH recovery guarded, not shared broadly.

Do not deploy to production until administrators are enrolled, email delivery tested, legacy clinicians reviewed, and queues reconciled. Database migration does not change encrypted vault scope or discard queued entries. Offline access already leased on a disconnected approved device may persist until its earlier expiry (at most four hours; new leases also respect review due/credential expiry). Nurse queues containing now-forbidden diagnoses or prescriptions must be reconciled by authorized doctors, never replayed under a different identity or silently deleted.

## Acceptance
- Owner and manager submit each relevant role; try forged manager or administrator roles and another facility.
- Verify receptionist cannot use patient detail/snapshot or offline vault; search and register scoped patients.
- Doctor can write five record types; nurse can write notes and vaccination but not diagnoses, prescriptions or labs, including nested and direct sync payloads.
- Lab technician can record and view results only for authorized own-facility visit; pharmacist can see prescriptions and record completed dispensing once, not prescribe or access another facility.
- Test invalid/expired credentials, review deadline, history, suspension, reapproval and duplicate credential numbers.
- Test invitation email, single-use, expiry, staff-selected password, account inactive until accepted, reset and resend. Use synthetic stage links only.
- Verify administrator MFA, wrong/reused OTP, throttling, operator rotation, admin session revocation and JWT denial. Confirm no token or MFA secret appears in logs. Password-only admin login may establish an authentication session but all privileged routes are blocked until MFA.
- Verify clinic isolation, offline encrypted device enrollment and recovery; repeat in French and on mobile. Do not use real staff or patient credentials on staging.
