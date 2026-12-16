
# Security & Compliance — Carnet Numérique

cat > SECURITY.md << 'MARKER_SECURITY_END'
# Security & Compliance — Carnet Numérique

## Data Protection

- HTTPS everywhere (Let's Encrypt SSL, auto-renewing)
- HSTS (1 year, includeSubDomains, preload)
- Secure cookies (SESSION_COOKIE_SECURE, CSRF_COOKIE_SECURE)
- CSRF protection on all POST forms
- SQL injection protection (Django ORM)
- XSS protection (Django autoescape)
- Clickjacking protection (X-Frame-Options: DENY)

## Authentication

- Web portals: Django session cookies (HttpOnly, SameSite=Lax)
- API: JWT (60-min access, 7-day refresh)
- Password hashing: PBKDF2 (600k iterations)
- Patient portal OTP: 6-digit, hashed, 10-min expiry

## Audit Logging

Every patient access logged to `audit_auditlog`:

- VIEW — patient detail opened
- CREATE — patient, visit created
- UPDATE — consent, data recorded
- SEARCH — patient search returned results
- DELETE — record deleted
- LOGIN — staff logged in

## Compliance (Cameroon Data Protection)

- Informed consent (required for medical data)
- Data sharing consent (separate opt-in)
- Anonymization for exports (10 tests verify PII removal)
- Right to access (patients can view their record)
- Right to correct (staff can update records)

## Responsible Disclosure

- Email: cameroondata@gmail.com
- Subject: "Carnet Numérique Security Issue"
- Response: 48h acknowledgment, 7d assessment, 30d fix, 90d disclosure

## Security Posture Summary

| Category | Status |
|---|---|
| HTTPS | Active (Let's Encrypt) |
| HSTS | 1 year, preload |
| Secure cookies | Session + CSRF |
| CSRF protection | All POST |
| SQL injection | Django ORM |
| XSS protection | Autoescape |
| Clickjacking | DENY |
| Password hashing | PBKDF2 (600k) |
| Audit logging | 6 actions |
| Backups | Daily, 30-day |
| Firewall | SSH admin-only |
| PII anonymization | 10 tests |

## Secret Rotation

- DJANGO_SECRET_KEY: every 6 months or if compromised
- POSTGRES_PASSWORD: every 6 months or if compromised
- TWILIO_AUTH_TOKEN: every 6 months or if compromised

See DEPLOYMENT.md for commands.

## Threat Model

### In scope

- Unauthorized access to patient records
- Data loss or corruption
- PII leakage in exports
- Session hijacking
- API abuse

### Mitigations

- Authentication + session security + firewall + audit logging
- Daily backups + PostgreSQL ACID
- `assert_anonymized()` + 10 unit tests + `FORBIDDEN_KEYS` set
- HTTPS-only + HttpOnly cookies + HSTS
- JWT auth + rate limiting + audit logging

### Out of scope (pilot phase)

- Nation-state actors
- Physical security of clinic computers
- Compromised staff with valid credentials
- DDoS (Caddy handles basics; GCP absorbs)
