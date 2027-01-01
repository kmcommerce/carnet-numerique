# Carnet Numérique — Monitoring, Evaluation and Financial Sustainability (MEFS)

## Scope and release
This is an additive pilot module in the existing analytics app. One new table,
`analytics_evaluationentry`, stores structured nonclinical evaluation evidence;
no patient, visit, prescription, laboratory, vaccination or audit schema is
duplicated. KPI reports are calculated on demand. No new cloud service or dependency.
The clinical application remains unchanged apart from a read-only patient medication
record and its navigation. It is not an e-prescription service, billing system or
offline evaluation editor. It does not introduce lab ordering.

Deploy only after independent acceptance, CI, disposable staging migration, encrypted
backup and pinned release procedure. Existing CSP-corrective staging is still the
reference for Franck's ongoing testing. No seed changes or production rollout required.
The migration is additive; do not reverse it after recording evidence without a
verified backup and an authorized retention decision.

## Access and governance
Use `/admin-portal/mefs/` after authenticating at `/admin-portal/login/`.
Platform superusers may use it. A separate active nonclinical evaluator account may
be delegated only the Django permission `analytics.access_mefs`, with is_staff=True,
is_superuser=False, no Staff profile, no other permissions/groups, and existing
operator-enrolled MFA on staging/production. This is a **project-wide** evaluator
role, not a facility manager role. Do not grant it to ordinary facility owners or
clinical staff. Do not reuse clinical accounts. Ariane needs her own approved account
and gateway credentials; no accounts/passwords/MFA secrets are created by this
release. An authorized operator should verify identity, set a strong personal
password privately, enroll MFA using the existing trusted command, and validate
the permissions before use. Never share Franck's credentials. Test mode and staging
always use synthetic data; production real and test-mode records are separate.
No patient identifiers, free-text case notes, images, receipts with patient details,
phone numbers, names or national IDs should be entered in MEFS. The structured
forms discard unrecognized fields. Evaluate privacy/consent and ethics with clinic
leadership before collecting real information. Clinical activity counts exclude
nonconsenting patients and are internal only. Small-cell counts and facility details
are not suitable for external publication without disclosure review.
Entry creation, void and export are audited. Void and re-enter mistakes; voiding
excludes the record without erasing it. Evaluators may void their own submissions;
superusers can void within their environment. Entries are online-only. Use
stopwatch and paper tally sheets during connectivity gaps, then capture aggregate
evidence online. No third-party analytics or patient session recording.

## Measurement plan (six-week proposed pilot; 1–2 facilities, about 50 patients)
- Ariane: secure facility agreement and applicable approvals; collect baseline
  observations for 5–10 working days before digital introduction; interview 10–15
  purchasing decision-makers without recording identities; monitor costs.
- Week 2: training and familiarization; do not mix training times with mature workflow.
- Weeks 3–5: repeat measurements using comparable cases/staff/time of day.
  Aim for 20–30 observations per frequent workflow per phase when feasible; disclose
  smaller samples. Count failed attempts, and do not discard slow observations.
- Week 6: reconcile expense records, observe follow-up, repeat pricing interviews,
  analyze and review with the clinic. Extend if too few observations.
- Franck: verify data entry, security boundaries, reports, no JS/CSP violation, mobile
  record access and offline recovery using synthetic fixtures first.
- Edgar: validate accounting assumptions, cloud and SMS costs, approved legal/ethics
  process and final report. Use actual invoices, distinguish donated labor and
  uncollected revenue. Estimates are explicitly marked; no evidence implies unknown.
- Aggregate and sample sizes are not representative nationally; no claims about
  health outcomes, causation, security guarantees or realized profit without evidence.

## Built-in forms, reporting and definitions
| Form | Capture | Report |
|---|---|---|
| Time and motion | Facility, phase, workflow, date, seconds, success | Attempts, completed counts, median, mean, time difference and percent |
| Clinical indicator count | Nonoverlapping daily batch, metric, numerator/denominator | Observed rates, counts and missing/failed counts |
| Satisfaction survey | Anonymous staff/patient response, phase, three 1–5 ratings | Sample count and mean usefulness, ease, willingness to continue |
| Facility purchasing interview | Purchasing authority, pre/post, category, fee, volumes, current costs, budget, max price, payment frequency, commitment | Price thresholds, medians, commitment counts |
| Project expense | Date, category, fixed/variable/setup/expansion, cash paid, distinct in-kind cost, evidence | Cash and economic cost by category/type, estimates separate |
| Facility savings comparison | Equal-length nonoverlapping periods, costs by category, actual consultation volumes, additional digital costs and paid/proposed subscription | Actual and modeled net cash savings, unit cost, separate productivity value |
| Project financial period totals | Period dates, all consultation and active patient/facility counts, new facilities, acquisition spend already in ledger, earned revenue, cash receipts, reconciliation confirmation | Cost per consultation/patient/facility, contribution, acquisition cost, cash burn, operating surplus |

Application activity: selected facility + date range, consented visits, distinct
patients seen, prescription lines, lab result records, visit-linked vaccinations,
patients with verified portal, and current eligible clinicians. A verified portal does
not prove use. Do not interpret records as eligible visits or available labs without
a denominator. The report intentionally does not compute a synchronization success
percentage from operation receipts alone (receipts do not establish all attempted
offline submissions or prove offline origin). Collect offline queue reconciliation,
retrieval attempts, clinical completeness, authorized cross-facility retrieval,
record loss and access review counts in the clinical count form. No recorded incident
does not establish security. Review safety events immediately via existing channels.

Proposed indicators: availability 90%, retrieval 95%, documentation completeness
95%, visit documentation 95%, cross-facility authorized retrieval 95%, correct lab
linkage 95%, reconciliation 99%; zero known lost records/confirmed unauthorized
access, staff/patient satisfaction at least 4/5. These are hypotheses, not achieved
results or permission to tolerate patient data loss. Report failures separately.
For time study start/stop:
- Registration: start identification, end ready for consultation.
- Retrieval: start record search, end relevant record available.
- Documentation: start recording, end completion; clinical encounter time excluded.
- Lab result recording: result ready, to linked record; lab request is a separate
  workflow and must not be fabricated.
- Waiting: arrival to consult begins (not staff minutes).
- Daily reporting: report preparation start to completion.
Do not combine overlapping times or extrapolate partial observations to all visits
without stating assumptions. Failed observations remain in the attempt count.
Use same facility, comparable case mix and time window. Filter one facility when
comparing baseline vs digital; pooled timing is descriptive only.

Expense dates are cash/payment or review dates. Enter one source document line once;
do not count SMS top-up and consumption both as cash. Use FCFA and retain source
invoice, currency conversion and receipt reference privately outside this system.
Only an explicitly reconciled matching financial period permits financial KPIs.
Operating surplus is a planning estimate (earned revenue minus documented recurring
economic costs); not audited accrual profit; excludes setup, expansion and tax.
A free pilot has actual subscription 0; model proposed subscription separately.
For cash savings use actual invoices for equal-length periods, include new
connectivity/equipment/support expense, compare costs per visit for volume differences.
Productivity value is non-overlapping minutes released times loaded hourly cost,
not cash and not additive to avoided overtime. One savings comparison per facility
and pair of periods; do not sum overlapping comparisons. Internal CSV is aggregate,
contains facility codes where appropriate, and must not be sent to funders unreviewed.
No monthly fee or medical commission has been implemented.

## Interview prompts (English / français)
Ask the open budget question before suggesting prices. Do not imply a commitment
or collect names; one interview per purchasing decision-maker per stage where possible.
- What is your usual consultation fee and monthly volume? / Quel est le tarif
  habituel de consultation et le nombre mensuel de consultations ?
- What do you spend monthly on paper, notebooks, printing, photocopying and software?
  / Combien dépensez-vous par mois en papier, cahiers, impressions, photocopies et logiciels ?
- What budget would you allocate to a service like this before seeing our prices?
  / Quel budget mensuel consacreriez-vous à un service de ce type avant de connaître nos tarifs ?
- At what maximum monthly subscription would your facility be willing to subscribe?
  / Quel montant mensuel maximal votre structure accepterait-elle de payer ?
- What might prevent adoption? / Quels obstacles pourraient empêcher l'adoption ?
- Is there interest, conditional acceptance, written interest or a verified paid
  invoice? / S'agit-il d'un intérêt, d'un accord conditionnel, d'une manifestation
  écrite ou d'une facture effectivement payée ?
- Would you prefer monthly, quarterly or annual payments? / Préférez-vous un paiement
  mensuel, trimestriel ou annuel ?
Satisfaction (1 strongly disagree / pas du tout d'accord, 5 strongly agree / tout à fait d'accord):
- Carnet is useful to me / Le Carnet m'est utile.
- The application is easy to use / L'application est facile à utiliser.
- I would like to continue using it / Je souhaite continuer à l'utiliser.

## Android and paper reduction
The existing verified patient session can display medications grouped by individual
visit in English/French on Android via the patient portal (no separate Android app,
no PDF stored, no public link). The screen is for review/reference; visit staff
is labeled as recorder, not necessarily the legal prescriber. The old prescription
line model does not guarantee a signed complete lawful prescription or include
all dispensing requirements. Keep signed/stamped original where required; do not
treat a screenshot, SMS or QR patient identifier as a valid prescription. The new
screen has no-store headers; it cannot be retrieved offline from the service worker.
Patients with no phone, low connectivity, poor literacy or a paper preference must
retain access to printed documents. Record actual printouts avoided, not every
digital view. Do not send diagnoses or medication lists by SMS.
Cameroon MINSANTE pharmacy SOP (2024), reception and prescription validation:
https://cdnss-minsante.cm/doc/563/manuel-sop-gestion-des-produits-pharmaceutiques-cameroun-2024
requires checking authorized prescriber, signature, stamp and prescription content.
Validate regulatory acceptance and partner workflows before relying on electronic
prescriptions. Laboratory request/order is distinct from LabResult; it requires
authorized issuance, requested tests, order lifecycle, identity, cancellation,
verification, facility scope and audit. A proper clinical order model and
migration are justified only once that workflow is implemented and reviewed.
Do not use an empty lab result as a request. Pharmacist/lab technician workspaces
remain inactive for pilot. Paper requests stay in place. Secure electronic
prescriptions/orders and cross-facility verification are a separate future review.

## QA before deployment
1. Validate forms for future dates, invalid denominators, mismatched periods, negative
   expenses, duplicate UUID and changed-payload retry. Verify correction audit and
   CSV download. Compare 8-minute paper vs 4-minute digital registration: 50%.
2. Test explicit evaluator login with MFA, admin-only patient/staff pages return 403,
   non-evaluator denied, no CSRF bypass; void other evaluator's record denied.
3. Test baseline/post interview; test expense actual vs estimated and donated cost.
   Match the project totals to the exact report window and reconcile ledger before
   financial metrics. Confirm unknown samples leave empty values, not zero.
4. Test facility and synthetic/real isolation. Inspect CSV for patient information.
   Do not use real patient data on staging; no live SMS required.
5. Android and desktop: patient sees only their own visit medications, English/French,
   other visit IDs return 404, expired/invalidated sessions redirect to login, cache
   policy no-store; offline fallback must not expose the medication record.
6. Test CSP/report-only console and mobile layout; run all three workflows. Back up
   staging, pin the approved SHA, review migration plan (one new table), migrate,
   run database checks/recreate web, verify staging health. Keep production unchanged.
