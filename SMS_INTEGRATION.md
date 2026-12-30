# Transactional SMS: AvlyText (controlled pilot)

## Scope

The existing patient signup, resend and password-reset flows use
`common.sms.send_sms(phone, message)`. The adapter selects AvlyText or the
existing Twilio provider; no new patient-facing endpoint or dependency is
required. Administrator MFA remains authenticator-based TOTP, not SMS.
This is not a bulk-messaging or medical-notification service.

AvlyText documentation:
https://documenter.getpostman.com/view/5030929/TzRX85Be?version=latest

The adapter makes a TLS-verified POST to the fixed /v1/sms endpoint with the
API key in the required query parameter and sender, recipient and text in JSON.
HTTP 2xx means submission accepted, not confirmed delivery to a phone.
Non-2xx, timeout and network failures return False. No automatic retries or
failover (the provider might already have accepted a timed-out request).
The public documentation lists HTTP errors including authentication and balance;
confirm actual response and delivery status through the provider during testing.
No delivery receipt/webhook, balance polling or provider-side idempotency has
been implemented.

Only reviewed six-digit OTP templates pass the adapter. Existing web templates
are English/French; the existing API messages retain their English wording.
The adapter rejects unrecognized or medically sensitive/free-form messages,
non-GSM-7 basic ASCII, and 160 characters or more; it does not truncate.
Numbers are normalized to +2376XXXXXXXX; other destinations and malformed
numbers are rejected. It never records the phone, OTP, key, URL or response
in its logs. Keep HTTP client/proxy/APM tracing disabled or redacted for this
endpoint (the upstream requires a query-string credential). A provider still
receives the phone and the verification code, so review provider privacy and
retention before real-patient use.

## Default isolation

Development, CI and seed operations cannot send live messages. Ordinary
staging remains disabled. Only a deliberate staging opt-in with AvlyText
credentials and an exact allowlist of consenting test mobile numbers can send
real SMS; all entries must be valid. The seed container receives neither the
key nor the allowlist and explicitly disables SMS. Production requires a
configured provider and SMS enabled; SMTP and other security requirements
are unchanged. No direct production deployment is part of this change.

## Operator steps on staging (after code review and green CI)

Run on the VM in /opt/carnet-staging, using the reviewed deployment procedure.
Obtain a newly generated, preferably staging-only AvlyText key; revoke any
key previously pasted in chat or shared outside the secrets store. Confirm
CARNET is provisioned for the intended network and the account has sufficient
test credit. Do not paste keys or OTPs into chat, PRs or logs.

```bash
cd /opt/carnet-staging
chmod 600 .env.staging
git check-ignore .env.staging
nano .env.staging
```

Expected: git check-ignore prints .env.staging; nano opens the private file.
Preserve original settings, replace any existing values for these variables
(no duplicate assignments). Save with Ctrl+O, Enter and Ctrl+X:

```dotenv
STAGING_SMS_ENABLED=True
STAGING_SMS_TEST_ENABLED=True
AVLYTEXT_API_KEY=REPLACE_LOCALLY_WITH_ROTATED_KEY
SMS_SENDER_ID=CARNET
STAGING_SMS_ALLOWED_PHONES=+2376XXXXXXXX
```

Replace the phone placeholder with a real, consenting tester's Cameroon mobile
number; for more than one tester use comma-separated numbers, no real patient
numbers. The placeholder itself intentionally fails validation.
Keep staging access restricted. Never run 'docker compose config' or inspect
container environment in a shared terminal: output can include secrets.
Keep unrelated backups encrypted; do not put the key in documentation.

```bash
bash scripts/staging_compose.sh run --rm --no-deps web python manage.py check
bash scripts/staging_compose.sh up -d --wait --force-recreate web
curl -fsS -H 'X-Forwarded-Proto: https' http://127.0.0.1:8001/healthz/
```

Expected: Django check reports no issues, the staging web container is healthy,
and the health endpoint prints ok. These checks do not send SMS.

In staging, select a synthetic record using only the allowlisted test
number (with the tester's consent). Test both French and English via the web
portal; use test data only. Never reuse this record or credentials in
production.

| Case | Expected result |
|---|---|
| Signup | One verification SMS labeled CARNET (carrier may vary), six digits, valid 10 minutes |
| Wrong OTP | Rejected; attempt restrictions stay enforced |
| Valid OTP | Patient account verified; can sign in |
| Resend | Existing cooldown/rate limits apply; current code works, old code rejected |
| Password reset | Generic response; valid code resets password, prior sessions revoked |
| Non-allowlisted number | No external submission even if a synthetic record exists |
| Expired code | Rejected |
| Provider unavailable/low balance | Signup fails safely; reset remains generic; no application retry |

Check provider dashboard for accepted/delivered status, actual sender and
one-segment billing, and ask the tester to confirm receipt. A single HTTP
success alone is not delivery validation. Do not exhaust balance by
intentionally provoking live failure; use mocked tests for errors.
Record only pass/fail, language, carrier (if volunteered), and timing; no
number, key or OTP. Existing OTP limits remain unchanged. If outcome is
uncertain, do not immediately repeat a request.

After the controlled test, return to staging default:
edit .env.staging, set STAGING_SMS_ENABLED=False and
STAGING_SMS_TEST_ENABLED=False, remove AVLYTEXT_API_KEY and empty
STAGING_SMS_ALLOWED_PHONES. Recreate web and check health again.
No SMS should leave staging after that. Obtain a separate production secret
when the application and policy are approved for go-live.

## Tests

```bash
python -m unittest common.test_sms common.test_sms_settings -v
python manage.py test common.test_sms common.test_sms_settings common.test_sms_flows patient_portal common.test_critical_hardening
```

Expected: adapter tests use a fake key and mocked HTTP; no billable sends.
Run full CI and disposable staging workflow before deployment. Provider
acceptance and handset receipt are separate controlled live tests.
