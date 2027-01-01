# Language-first onboarding and staff approval (staging acceptance)
Use only staging and synthetic records. Accounts migration 0008 separates owner identity and adds clinician verification metadata; facilities migration 0004 adds facility authorization metadata. Existing synthetic clinical accounts can retain their staged access for QA; production access now requires current credential verification. Existing owner accounts are migrated to pending identity review; their facility data and ownership links are preserved. No seed reset is needed.
- Open the root in a fresh browser profile: choose English or Français; the choice persists in the language cookie and can be changed at any time.
- The next page offers patient, facility owner, and clinical personnel directly. Platform administration remains a separate utility link.
- Owner: create a personal profile (name, email, phone, city and password), with no facility at signup. Log out and back in; the pending owner can see their status only. Try a direct POST to add a facility or personnel; it must be denied. As platform administrator, open Facility owners and verify identity/contact information, recording an internal review reference before approval. The approved owner can then add their first facility. Owners and managers cannot clinically access patients by virtue of their management role.
- From the owner dashboard, choose Add facility to register a fictional facility under the same account. Supply a synthetic authorization reference and issuing authority. It must be inactive and pending platform approval. Check that duplicate submissions are rejected and another owner cannot access it.
- Select the intended facility in My facilities and submit fictional nurses/doctors using Add personnel, including their synthetic professional registration number and issuing authority. Personnel may be submitted while that facility is pending. The user is inactive and the staff profile pending. Owners cannot approve personnel or activate pending accounts. Name, email, role and credential changes by owners require reapproval; reactivation also requires approval. Deactivation takes effect immediately. Suspended facilities are blocked. Managers cannot add facilities and can manage personnel only at their assigned approved facility.
- As a platform superuser, use Admin portal → Facilities to verify the facility authorization and enter a review reference, then Admin portal → Staff → Approve personnel after independent credential verification and a review reference. A missing review confirmation or reference must prevent approval. Approving a facility alone must not activate staff. The staff list now includes normal clinical accounts without Django admin privilege. Approval is audited; it does not grant Django admin permissions.
- Sign in using the new staff account at the correct facility. Check that the greeting uses Staff.full_name, or for an admin without a staff profile the Django account name/username. Verify French text.
- Staff dashboard: today’s visits, authorized patient count, pending consent count (all scoped to authorized records). Select pending consent to filter the patient list. The default recent list displays 10; search displays up to 50 and indicates total matching records. A visit is created from an authorized patient record, not from an unscoped shortcut.
- Confirm owner/manager cannot approve personnel, change someone at a different clinic, or use clinical endpoints. Verify pending staff cannot log in or use patient API; facility approval does not bypass individual approval.
- Test mobile widths, language switch, patient search, consent filter, and offline device approval, patient/visit queuing and sync. Do not clear encrypted browser storage while queues are pending.
- These changes add migrations and change the static shell cache version, not the encrypted vault. Reconcile pending writes before rebuilding staging. Do not reseed staging after QA starts.

See [ROLE_SECURITY.md](ROLE_SECURITY.md) for updated role restrictions, invitations, credential deadlines, MFA enrollment and acceptance tests. This supersedes any earlier temporary-password or immediate account activation instructions.

## Credential verification policy before production

- Registration numbers are claims, not proof of licensure. A designated platform administrator independently verifies identity, qualification, current authorization and scope with the relevant professional body and competent health authority. For doctors, consult the Ordre National des Médecins du Cameroun (https://onmc.cm/documents/); for nurses, confirm the appropriate professional register and current procedure locally. Confirm facility authorization with the competent authorities. A qualified Cameroon-based reviewer should validate the applicable rules; platform approval is not a substitute for legal authorization to practice.
- Record a short internal review reference, verifier, and date; never place actual identity documents or patient data in the reference. Do not upload identity cards, diplomas or license scans into general patient storage or public folders. Protected evidence storage remains deferred. Expiry/revalidation and staff-selected invitation activation are now implemented.
- Do not approve an applicant with unverifiable details, suspected impersonation, duplicate credential identity, suspension, or an inappropriate professional scope.
- Use synthetic credentials exclusively on staging. Admin-created and CSV-imported users must also remain inactive pending review; edit their professional credentials in the admin staff form before approval. Staff cannot receive Django admin access through these registration workflows.
- Review **every previously active production clinician and previously approved facility** before rollout. Production policy now blocks unverified clinicians at request time; plan a controlled credential review and deployment, not an unrestricted release. Deactivate unverified accounts using an agreed operational plan. Legacy pending owner facilities must have authorization details entered in the admin facility-edit form.
- The pilot historically combined nurse/receptionist roles. Receptionist is now a separate least-privilege role; do not approve unlicensed receptionists as nurses. Reclassify existing accounts individually.
- A revoked account cannot sync online. Existing offline access to previously cached data may last until the local device locks/expires; follow the managed-device revocation procedure and reconcile queues before migrations.

## Pilot scope update
- Owner and manager can nominate doctors, nurses and receptionists; owners may nominate managers. Pharmacist and laboratory technician are reserved; their workspaces are maintained but unavailable.
- Doctor/nurse intake asks about available laboratory results immediately after notes. Nursing intake requires the existing result and reported source; nurses cannot diagnose, prescribe or independently validate a laboratory result.
- Patient and clinical record portals show recorded results and their reported source, alongside prescriptions and visits; do not assume a source is verified evidence.

## Public social channels

The language chooser, role-selection landing page, About and Contact pages include
ordinary outbound links to the project’s Facebook and Instagram profiles. No
Meta SDK, social login, embedded feeds, pixel, tracking or patient-data sharing
is included. The links open in a new tab with no referrer; the destination may
still apply its own privacy policy. Do not use social messages for medical
records, individual care or OTPs. Confirm both destinations on phone and desktop
and verify the links are absent from clinical, patient-account, owner and admin
workspaces. Page ownership and access at the destination are operator checks.
