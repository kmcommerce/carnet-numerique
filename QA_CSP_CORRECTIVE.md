# QA-11 corrective release — December 30, 2026

**Staging only.** Follow-up to the independent desktop/mobile report for
`b021afa`. The tester reported 1 administrator and 19 staff CSP reports after
the previous release; these are event counts, not a proven inventory of unique
defects. Five other reported corrections passed their targeted retests.

## Changes
- External same-origin styles for all remaining application-owned inline CSS,
  including admin reports/import, patient OTP/QR/history, print card, owner
  pages, contact honeypot, and both offline shells.
- External JavaScript for service worker registration, vault lock on logout,
  staff recent-record and patient snapshot capture, clinical formsets, facility
  status and filtering, consent and facility deactivation confirmations, staff
  invitation fragment handling, print and retry. Translated/dynamic values
  use escaped HTML data attributes, not executable interpolation.
- Shell cache v9 precaches styles and scripts for **both** generic offline
  pages. Same-origin credentials permit staging gateway authentication; only
  explicitly marked generic HTML and expected CSS/JS types are accepted.
  A redirect or failed dependency prevents installation/activation; authenticated
  patient HTML is not cached. Existing IndexedDB/outbox contents are untouched.
- CSP remains report-only with the existing same-origin script/style directives.
  No unsafe-inline, unsafe-eval, relaxed origin or enforcement switch.

## Automated checks
Run the full Django suite, Node test suite and disposable staging workflow.
New source/rendered-template checks cover public, clinical and administrator
HTML, both languages and static asset references. Node tests cover explicit
generic shell markers, offline assets, blocked redirects/HTML substitutions,
confirmation cancellation, region filter and invitation fragment removal.

## Independent acceptance (Franck)
Use synthetic data and an approved dedicated test device only. Do not clear
browser storage or unregister the service worker while unsynchronized records
remain. First reconcile pending items online and close/reopen staging tabs
after the release. Confirm the worker version and cache `carnet-shell-v9`.
Record sanitized console violations with route, role, viewport, directive,
blocked URI category and source file/line (no secrets, patient data or tokens).

- Admin in English: dashboard, patients list/detail, staff list (region
  change), facility list (cancel deactivation and confirm only on a disposable
  synthetic facility if authorized), reports/import and Django admin views.
- Doctor/nurse: FR/EN home, patient detail (snapshot, consent cancel/confirm),
  add visit (all permitted child formsets, offline and online), print card,
  device page (approve/lock/reconcile) and logout vault lock.
- Owner/personnel: pending/blocked facility notices, login, invitation
  activation and personnel forms; tokens must disappear from address bar.
- Patient: FR/EN signup/login/OTP/reset/QR/history UI. Do not initiate another
  live SMS until the project manager/provider has resolved the outstanding
  delivery investigation. Use controlled authorized recipients only afterward.
- Disconnect after shell installation, navigate to generic and cached-patient
  fallback, check styles, retry/reconnect, pending queue and no loss/duplicate.
  Repeat with physical mobile/desktop and in both authorized clinic accounts.
- Check ordinary app pages for zero violations in a clean browser profile,
  including conditional/error states. Record third-party Django admin/DRF
  routes separately; no browser-wide zero-violation claim until verified.

Remain in report-only until real-device tests, full route coverage, offline
acceptance and approval of enforcement. No production promotion, SMS changes
or billing tests in this release. Existing QA-12 gates remain open.
