# Role security, credential revalidation, invitations and administrator MFA

## Policy for the Cameroon pilot (validate clinical scope locally)

| Role | Workspace / allowed actions |
|---|---|
| Facility owner | Verified personal profile; submit facilities and personnel, including managers; suspend assigned staff. No clinical record access. |
| Clinic manager | Manage personnel of own approved facility, excluding other managers; no clinical record access. |
| Doctor | Authorized patient records, diagnosis/visit, prescriptions, laboratory results and vaccinations. Approved managed device offline. |
| Nurse | Authorized patient records, registration, nursing notes, vaccinations and transcription of existing lab results within intake (result and source required); no formal diagnosis, prescription or independent laboratory-result creation. Approved managed device offline. |
| Receptionist | Online patient registration and limited facility-scoped identity lookup; no clinical history, snapshots, generic API or offline vault. |
| Laboratory technician (reserved) | Future online exact patient-code search of authorized encounters at assigned facility, view/write lab results; no full history or prescriptions. |
| Pharmacist (reserved) | Future online exact patient-code search of existing prescriptions at assigned facility; one completed dispensing record per prescription, no prescription creation/edit. |
| Platform administrator | MFA-protected oversight, facility/owner/personnel verification, credential review history, reports and grant/device governance; no clinical write operations through the application. |
| Legacy test adviser | Only synthetic test-mode access, not a production clinical role. |

These are conservative MVP permissions, not an assertion of Cameroon professional scope law. Confirm with local clinical/regulatory reviewers. Pharmacy dispensing is not inventory, billing, partial supply or substitution; lab workflow is result entry, not full order/specimen tracking. Reception is online-only; lab and pharmacy workspaces remain in code but are inaccessible during the pilot. A privileged infrastructure operator remains a trusted party; database administrators must be separately controlled.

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
- Doctor can write five record types; nurse can write notes and vaccinations and transcribe existing lab results only within their own new encounter with a nonblank result and source; reject missing source, diagnoses, prescriptions and standalone lab writes.
- Pilot: pharmacist and laboratory technician cannot be nominated, approved, invited, log in to personnel workspaces, obtain JWTs or access records, including previously approved accounts. Their retained workspace tests run with an explicit test-only settings override; enabling them is a future reviewed release.
- Test invalid/expired credentials, review deadline, history, suspension, reapproval and duplicate credential numbers.
- Test invitation email, single-use, expiry, staff-selected password, account inactive until accepted, reset and resend. Use synthetic stage links only.
- Verify administrator MFA, wrong/reused OTP, throttling, operator rotation, admin session revocation and JWT denial. Confirm no token or MFA secret appears in logs. Password-only admin login may establish an authentication session but all privileged routes are blocked until MFA.
- Verify clinic isolation, offline encrypted device enrollment and recovery; repeat in French and on mobile. Do not use real staff or patient credentials on staging.

## Pilot scope and intake

The setting `ENABLE_SPECIALIST_WORKSPACES` defaults to false and is not exposed as an environment toggle. Role definitions, existing lab entry and pharmacy dispensing workspaces, and any existing records remain intact. The pilot blocks role assignment, approval, activation/invitations, clinical access and JWT issuance/refresh/use even if an old account is already active. Admin listings mark reserved roles explicitly. A later reviewed release can enable the retained workspaces; re-review any historical accounts first.

Doctors and nurses are prompted immediately after notes to enter available lab results or leave the section empty. Nurses transcribe an existing result, not validate it as a laboratory professional: the reported value and source/report reference are mandatory for each result; the new visit records the authenticated nurse as its author. The source text is provenance, not verified evidence, and is displayed as a reported result in patient and clinical record views and offline read snapshots. No document uploads or independent lab validation are introduced. Nurse diagnosis and prescribing remain blocked. Existing results retain their original data and blank source rather than assigning invented provenance.

Test the new field in English and French, online and on a managed-device form opened before going offline, then sync using the original account. Never copy patient data into tickets. Verify the patient portal displays the patient's own lab results and prescriptions, not another patient's records. Confirm mobile layouts, contrast and no hidden clinical data in the patient record.
