# REST API Reference — Carnet Numérique

Complete reference for the REST API at `/api/v1/`.

**Base URL:** `https://carnetnumerique.com/api/v1/`

---

## Authentication

### JWT Tokens

All API endpoints (except `/token/` and `/token/refresh/`) require a JWT in the `Authorization` header:


Authorization: Bearer <access_token>


### 1. Obtain tokens

```bash
POST /api/v1/token/
Content-Type: application/json

{
  "username": "admin",
  "password": "your_password"
}

Response:
{
  "access": "eyJhbGciOiJIUzI1NiIs...",
  "refresh": "eyJhbGciOiJIUzI1NiIs..."
}

Token lifetimes:

access — 60 minutes

refresh — 7 days

Refresh access token
POST /api/v1/token/refresh/
Content-Type: application/json

{
  "refresh": "eyJhbGciOiJIUzI1NiIs..."
}

Response:

json
{
  "access": "eyJhbGciOiJIUzI1NiIs..."
}

Example: full auth flow
bash
# Get tokens
TOKENS=$(curl -s -X POST https://carnetnumerique.com/api/v1/token/ \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"your_password"}')

ACCESS=$(echo "$TOKENS" | python -c "import sys,json; print(json.load(sys.stdin)['access'])")

# Use the token
curl -s https://carnetnumerique.com/api/v1/patients/?q=Marie \
  -H "Authorization: Bearer $ACCESS"

Patients
List / search patients
bash
GET /api/v1/patients/?q=<search term>

Query params:

q — search by patient code, national ID, phone, first name, or last name (prefix match)

Pagination: page=N (default 50 per page)

Example:

bash
curl -s "https://carnetnumerique.com/api/v1/patients/?q=677" \
  -H "Authorization: Bearer $ACCESS"

Response:

{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "patient_code": "CM-2026-49018",
      "qr_token": "c0d7975b-...",
      "national_id": "",
      "first_name": "Jean",
      "last_name": "Dupont",
      "full_name": "Jean Dupont",
      "date_of_birth": "1975-12-07",
      "sex": "M",
      "sex_display": "Male",
      "phone": "677112233",
      "phone_display": "677 11 22 33",
      "quartier": "",
      "city": "",
      "region": "CE",
      "region_display": "Centre",
      "consent_status": "given",
      "consent_status_display": "Given",
      "consent_label": "✓ Consent OK",
      "data_sharing_consent": true,
      "data_sharing_consent_date": "2026-12-10",
      "is_test_data": false,
      "created_at": "2026-12-10T04:27:11.110087+01:00",
      "updated_at": "2026-12-10T04:27:11.110097+01:00"
    }
  ]
}

Retrieve one patient
bash
GET /api/v1/patients/<id>/

Create a patient

POST /api/v1/patients/
Content-Type: application/json

{
  "first_name": "Jean",
  "last_name": "Dupont",
  "date_of_birth": "1975-12-07",
  "sex": "M",
  "phone": "677112233",
  "region": "CE",
  "consent_status": "given",
  "consent_cannot_reason": ""
}

Consent rules:

consent_status="given" → consent_date auto-set, consent_cannot_reason cleared

consent_status="pending" or "declined" → consent_cannot_reason is required (coma, minor, cognitive, emergency, language, refused, other)

Response: the full patient object (same as retrieve).

Visits
List / filter visits
bash
GET /api/v1/visits/
Query params:

patient_id=N — filter by patient

facility_id=N — filter by facility

q=<term> — search by patient code, name, or diagnosis

Example:

bash
curl -s "https://carnetnumerique.com/api/v1/visits/?patient_id=1" \
  -H "Authorization: Bearer $ACCESS"
Retrieve a visit (full detail)
bash
GET /api/v1/visits/<id>/
Response: includes nested patient, facility, staff, prescriptions, lab_results.

Create a visit (atomic with prescriptions)

POST /api/v1/visits/
Content-Type: application/json

{
  "patient_id": 1,
  "facility_id": 1,
  "visit_date": "2026-12-14T10:00:00+01:00",
  "notes": "Patient reports fever and headache",
  "diagnosis": "Suspected malaria",
  "prescriptions": [
    {"drug_name": "Paracetamol", "dosage": "500mg 3x/day", "duration_days": 5},
    {"drug_name": "Artemether-Lumefantrine", "dosage": "1 tab 2x/day", "duration_days": 3}
  ]
}

Rules:

patient_id and facility_id must exist

Facility must be is_active=True (otherwise 403)

Atomic: if any prescription is invalid, the whole visit is rolled back

staff is auto-set to the authenticated user

is_test_data inherits from patient/facility

Response: the created visit with full read detail (patient_name, facility_name, staff_name, prescriptions, lab_results

Visits are append-only
text
PATCH /api/v1/visits/<id>/  → 405 Method Not Allowed
PUT   /api/v1/visits/<id>/  → 405 Method Not Allowed
To correct a visit: create a new visit with the correction. Medical records should never be edited.



Patient Portal Authentication
Separate auth system for patients (session-based for web, JWT-scoped for mobile).

1. Sign up
bash
POST /api/v1/patients/auth/signup/
Content-Type: application/json

{
  "phone": "677123456",
  "password": "TestPass123",
  "patient_code": "CM-2026-12345"
}

Requirements:

Patient must exist (nurse-created)

phone must match the patient record

patient_code must match

Patient must not already have a portal password

Requests patient verification SMS OTP. Disabled environments do not simulate successful delivery. An accepted submission is not a handset delivery receipt. See SMS_INTEGRATION.md.

Response:

json
{
  "message": "Account created. Please enter the verification code sent to your phone.",
  "sms_sent": true,
  "phone_masked": "67****56"
}

Verify OTP
bash
POST /api/v1/patients/auth/verify-otp/
Content-Type: application/json

{
  "phone": "677123456",
  "otp": "384721"
}

Response:

json
{
  "message": "Account verified.",
  "token": "patient:1:...",
  "patient": {
    "patient_code": "CM-2026-12345",
    "first_name": "Marie",
    "last_name": "Ngono"
  }
}

Login
bash
POST /api/v1/patients/auth/login/
Content-Type: application/json

{
  "phone": "677123456",
  "password": "TestPass123"
}

Request password reset
bash
POST /api/v1/patients/auth/request-password-reset/
Content-Type: application/json

{
  "phone": "677123456"
}
Response (always same — no enumeration):

json
{
  "message": "If this phone is registered, you will receive a reset code by SMS."
}

Confirm password reset
bash
POST /api/v1/patients/auth/confirm-password-reset/
Content-Type: application/json

{
  "phone": "677123456",
  "otp": "882741",
  "new_password": "NewPass456"
}

Get own record (patient-scoped token)
bash
GET /api/v1/patients/me/
Authorization: Bearer <patient-token>
Response: the patient's own record (same shape as /api/v1/patients/<id>/).

7. Get own QR code
bash
GET /api/v1/patients/me/qr/
Authorization: Bearer <patient-token>

Response: PNG image (image/png).

Reports (superuser only)
All report endpoints require is_superuser=True. Non-superusers get 403.

List available reports
bash
GET /api/v1/reports/
Authorization: Bearer <admin-token>

Response:

json
{
  "reports": [
    {
      "slug": "regional_summary",
      "name": "Regional summary",
      "description": "Cases per region, per diagnosis, per month",
      "supports_date_filter": true,
      "download_url": "/api/v1/reports/regional_summary/"
    },
    ...
  ]
}

Download report CSV
bash
GET /api/v1/reports/regional_summary/?from=2026-01-01&to=2026-12-31
Authorization: Bearer <admin-token>
Available reports:

Slug	Description	Date filter
regional_summary	Cases per region/diagnosis/month	✅
diagnosis_trends	Diagnosis prevalence over time	✅
vaccination_coverage	Vaccination counts by vaccine + age group	❌
prescription_patterns	Drug usage trends over time	✅
Response: CSV file (text/csv, Content-Disposition: attachment).

Every download is audit-logged:

text
actor: admin
action: update
description: downloaded report 'regional_summary' (rows=5, from=2026-01-01, to=2026-12-31)
ip: 172.19.0.1

Error Responses
Status	Meaning	Example
400	Validation error	Missing required field
401	Not authenticated	No token, or expired token
403	Not authorized	Non-superuser trying to access reports
404	Not found	Invalid patient ID
405	Method not allowed	PATCH on /visits/<id>/
500	Server error	Should not happen in normal operation

Example error response:

json
{
  "detail": "This facility is not yet approved for visit recording. Please contact the administrator."
}

Rate Limits
Currently no explicit rate limits (pilot scale). Caddy provides basic connection limits. Future: per-token rate limiting.

Versioning
All endpoints are under /api/v1/. Future breaking changes will go under /api/v2/ with backward compatibility for /api/v1/.

Complete Example: Mobile App Flow

BASE="https://carnetnumerique.com/api/v1"

# 1. Staff logs in (mobile app: nurse)
TOKENS=$(curl -s -X POST "$BASE/token/" \
  -H "Content-Type: application/json" \
  -d '{"username":"demo.nurse.yde","password":"YOUR_INDIVIDUAL_TEST_PASSWORD"}')
ACCESS=$(echo "$TOKENS" | python -c "import sys,json; print(json.load(sys.stdin)['access'])")

# 2. Search for patient by name
curl -s "$BASE/patients/?q=Marie" -H "Authorization: Bearer $ACCESS" | \
  python -m json.tool | head -20

# 3. Retrieve patient detail
curl -s "$BASE/patients/1/" -H "Authorization: Bearer $ACCESS"

# 4. Create a visit with prescription
curl -s -X POST "$BASE/visits/" \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{
    "patient_id": 1,
    "facility_id": 1,
    "visit_date": "2026-12-15T10:00:00+01:00",
    "diagnosis": "Test consultation",
    "prescriptions": [
      {"drug_name": "Paracetamol", "dosage": "500mg 3x/day", "duration_days": 5}
    ]
  }' | python -m json.tool

# 5. List visits for that patient
curl -s "$BASE/visits/?patient_id=1" -H "Authorization: Bearer $ACCESS" | python -m json.tool

Security Notes
HTTPS only — HTTP requests are redirected to HTTPS (HSTS)

CSRF — required for browser-based POSTs (session auth)

PII in responses — the API returns patient PII (phone, national ID) to authenticated staff. Patient portal tokens only return the patient's own record.

Audit log — every patient access via API is logged (staff user, IP, action)

No PII in URLs — never use patient data in query strings if avoidable



Changelog
v1.0 (December 2026) — Initial API with JWT auth, patients, visits, patient portal auth, reports

For questions about the API, see the full Django code at https://github.com/kmcommerce/carnet-numerique

## Offline batch sync: independent clinical items

`POST /api/v1/sync/` accepts authenticated active clinical staff (or an active
superuser). Each request accepts at most 100 items. Each item contains a
client-generated UUID, a type, and a payload. Supported types are `patient`,
`visit`, `lab_result`, `prescription`, and `vaccination`. Existing nested
visit payloads remain supported.

For independent clinical items use an existing server-side visit ID. For
vaccinations an optional patient ID must match the visit's patient.
Standalone vaccinations without an encounter are not supported by this sync
path until their ownership and authorization policy is established.

Illustrative request (synthetic data only):

```json
{
  "items": [
    {
      "type": "lab_result",
      "client_uuid": "5685386f-1c25-4de4-aa42-d9cb50288251",
      "payload": {"visit_id": 42, "test_name": "Example test", "result_value": "5"}
    },
    {
      "type": "prescription",
      "client_uuid": "893a87fa-432b-4701-9b3a-987154e23628",
      "payload": {"visit_id": 42, "drug_name": "Example drug"}
    },
    {
      "type": "vaccination",
      "client_uuid": "4f811faf-1cf8-4e39-95cb-94d39271b781",
      "payload": {"visit_id": 42, "vaccine_name": "Example vaccine", "date_given": "2026-01-01"}
    }
  ]
}
```

A normal HTTP 200 response contains per-item results: `created`, `replayed`
or `error`. Only remove queued records after a matching positive
acknowledgment. Reuse the same UUID when retrying unchanged data after an
interruption. For independent clinical items, reuse with different data
returns an error rather than overwriting a record. Do not submit the same
clinical line both as a nested visit entry and as an independent item. Failed
items require review; do not silently retry with a newly generated UUID.

## Critical hardening contract

Patient and visit read/write requests require active clinical staff and scoped patient access; platform reports require superuser. Direct patient and visit writes and the five batch kinds use an actor-, scope- and request-bound UUID receipt. A changed payload or a different actor using the same UUID is rejected (direct API HTTP 409; batch item status error). Existing legacy UUIDs require reconciliation. Use the exact payload when retrying. For offline parent records send the parent first and use patient_client_uuid or visit_client_uuid instead of a numeric ID on the dependent record. The managed-device lease endpoint is opt-in and session-authenticated; offline batch clients send X-Carnet-Scope with their lease scope. Patient portal login requires OTP verification and password reset revokes old patient tokens. See CRITICAL_HARDENING.md.

Signup returns a challenge UUID; provide it with phone and otp when calling /api/v1/patients/auth/verify-otp/. Offline device enrollment is requested through /offline-device/ and approved by a platform administrator. The lease and scope are valid only for the individually approved browser enrollment.

Patient and encounter list searches also accept `search` as an alias for
`q` (including patient lookup). If both parameters are provided, explicit
`q` takes precedence, including an empty value. Existing clinic and patient
access filters apply before search. Interactive API schema/Swagger is not
exposed during the pilot.
