# Round 3 — corrective release and independent acceptance
Synthetic staging only. Based on the 29 December 2026 report for 46a5459.
The detailed Round 2 matrix had seven passes, three partials, one deferral (QA-07), one blocked (QA-12).
Do not treat an automated pass as field acceptance. Do not send patient information, passwords, OTPs,
MFA secrets, provider keys or identifiable screenshots in reports.

## Corrective changes and retest criteria

| Finding | Required independent retest |
| --- | --- |
| QA-13 | Doctor: reject tomorrow/far-future DOB and completed visits beyond 15-minute tolerance. Confirm today's DOB and valid historical visits work; repeat via API and offline queue, including past and future vaccinations and lab results. Failed nested intake must create no encounter or child records. Check French errors and Cameroon calendar date. Server validates regardless of HTML max. |
| QA-16 | Verify provider balance first. Franck (STAGE-SMS-001, FR) and Ariane (STAGE-SMS-002, EN) each test signup/OTP, incorrect and expired OTP, cooldown, login, reset. No repeated attempts after provider failure; verify localized unavailable message. No genuine clinical information in SMS. |
| QA-02 | Admin patient list and detail expose no clinical write action; direct GET/POST registration/visit/consent rejected. “View in Django admin” is read-only. |
| QA-06 | 390px and desktop dashboard, patient, staff and facility lists: horizontal scroll confined to tables, readable columns, usable wrapping filters, no broken patient heading glyph. |
| QA-11 | Review Chromium console on admin dashboard/list/detail, staff home, patient detail, visit intake, offline device and patient signup. Tested common layouts use external CSS. Record any remaining style or script violations. CSP stays report-only until all supported routes/scripts and offline behavior are verified; do not weaken policy. |
| QA-14/15 | French consent reads “Consentement enregistré le …”; device page and queue feedback respect chosen language and use standard card controls. Verify request/approve/revoke, retry unchanged, and lock behavior. |

## Outstanding QA-12 release gates (Franck + Ariane)
- Complete approved owner personal profile, facility application, administrator approval/rejection and staff invitation lifecycle. Test manager scope, pending/suspended/expired credential denial; reserved lab/pharmacist roles unavailable.
- Create/verify a dedicated synthetic receptionist account using the established approval workflow, not a shared administrator login. Test limited registration and denial of clinical actions.
- After patient portal activation, test authorized history grant then revoke/expiry across Clinic A/B. Verify browser, API and offline isolation.
- On both real mobile and desktop, approve a test device, queue patient and clinical records offline, reconnect, reconcile server counts for all five record kinds, replay the same operation and verify no loss/duplicate. Test permission revocation, locked vault, failed queue retention, interrupted sync, two distinct staff accounts. Do not clear browser data with pending records.
- Verify French/English patient and operational workflows, English-only administration, accessibility/overflow, QR and applicable security headers.
- Report device/browser, role, language, synthetic code, expected/actual, PASS/FAIL, reproducible steps and sanitized screenshots. No live patient use prior to acceptance, governance and pilot sign-off.

## Legacy invalid synthetic data
After a verified encrypted staging backup, inspect only the reported synthetic patient CM-2026-12046 and the specific future encounter on STAGE-A-01. Confirm synthetic flags on patient, facility, encounter and linked objects and inspect receipts/audit references before any targeted remediation. Preserve audit evidence; do not reseed, delete all future records, alter valid records or modify production. Existing invalid records are not automatically rewritten by the validator migrations. Operator-approved cleanup requires the exact record IDs and relationships.

## Deployment gate
Review branch / PR only. Run full CI with PostgreSQL and disposable staging workflow; do not promote until both pass. On persistent staging, reconcile pending offline submissions, record old commit/image for rollback, run encrypted backup with checksum and off-VM upload, fetch and pin the approved new commit, build, migrate, check, recreate only staging web and verify health. No database reseed, provider switches, credential reset or Caddy changes. Confirm SMS still restricted to the two authorized recipients without sending a message. Then schedule Round 3 field tests.
