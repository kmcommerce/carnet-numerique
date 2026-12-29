# Staging QA follow-up — 28 December 2026
Internal acceptance checklist. Synthetic data only. No live SMS until the operator
explicitly enables the staging allowlist and credits are available. Do not copy
credentials, MFA codes, or patient data into reports. Do not re-seed existing
staging data.

| Finding | Change / acceptance |
| --- | --- |
| QA-01 | Doctor and nurse see complete untruncated notes and diagnoses, attributed to recorded author; test another clinic without history grant and after granting/revoking history. |
| QA-02 | Platform administrator's staff view is read-only; registration, visits and consent actions hidden while direct writes remain denied. Receptionists use their restricted workspace. |
| QA-03 | Only approved clinical devices load sync/cache scripts; denied lease stops repeated requests on that page. Reload after approval. Test offline form, reconnect, duplicate submissions, revocation, and no deletion of pending encrypted data. |
| QA-04 | Existing visit intake is the entry point for labs and vaccinations; prescription/vaccine notes and lab provenance displayed in record sections. Latest bounded records only. New structured vital-sign model deferred to a separately reviewed change. |
| QA-05 | English platform administration, Django admin and MFA by product decision; patient, staff and facility management remain bilingual. Language preference is not overwritten. |
| QA-06 | Responsive administrator dashboard with wrapping navigation, smaller KPI grid and stacked panels; verify 390px and desktop; wide tables scroll independently. |
| QA-07 | API.md retained; interactive or public schema deferred. |
| QA-08 | q/search alias and precedence checked for both list endpoints. |
| QA-09 | Generic localized HTML 403/404/500, API error JSON retained; no technical details. |
| QA-10 | Language cookie Secure follows HTTPS cookie configuration and SameSite=Lax. |
| QA-11 | CSP report-only (not enforcement); check browser violations during normal flows, especially offline forms and QR. Microphone, geolocation and payment restricted; camera not disabled. Verify audit trail, credential approval, login throttling, consent and SMS privacy before production. |
| QA-12 | Independent end-to-end acceptance still outstanding; test with distinct owner, manager, doctor, nurse, receptionist, second clinic and patient accounts, never grant admin clinical write permissions. |

Franck: record browser/device, role, synthetic patient code, expected/actual
result, pass/fail and reproducible steps. Test both English/French for non-admin
portals, mobile and desktop. Report offline sync and authorization failures
without including any personal details. Test live SMS only after explicit
authorization and only for allowlisted consenting test recipients.
