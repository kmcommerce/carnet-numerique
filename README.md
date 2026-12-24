
# Carnet Numérique

**Digital medical records system for Cameroon.**

Replacing the paper "carnet de santé" (health book) with a secure, accessible, and auditable digital platform for clinics and patients.

## Live URLs

| Portal | URL |
|---|---|
| Staff portal | https://carnetnumerique.com/ |
| Patient portal | https://carnetnumerique.com/patient/ |
| Admin portal | https://carnetnumerique.com/admin-portal/ |
| Django admin | https://carnetnumerique.com/admin/ |
| REST API | https://carnetnumerique.com/api/v1/ |

## Tech Stack

- Django 5.1 + Django REST Framework
- PostgreSQL 16
- Docker + Docker Compose
- Caddy (auto HTTPS via Let's Encrypt)
- GCP Compute Engine
- WhiteNoise (static files)

## Quick Start (local development)

```bash
git clone https://github.com/kmcommerce/carnet-numerique.git
cd carnet-numerique
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py seed_demo_data
```

Then open http://localhost:8000/ for the staff portal.

## Testing

```bash
docker compose exec web python manage.py test
docker compose exec web python manage.py test analytics -v 2
node --test tests/offline-sync.test.js
```

Data Pipeline
4 anonymized CSV reports (superuser-only):

Regional summary

Diagnosis trends

Vaccination coverage

Prescription patterns

See ANALYTICS.md for full guide.

Documentation
SECURITY.md — security posture

DEPLOYMENT.md — deployment runbook

ANALYTICS.md — data pipeline

Contact
Project Lead: Edgar Mbialeu
Email: cameroondata@gmail.com
GitHub: https://github.com/kmcommerce/carnet-numerique

## Review and staging readiness

See [REVIEW_AND_STAGING.md](REVIEW_AND_STAGING.md) for the technical review, remaining release gates, offline validation, backup recovery and clinic instructions.

## Critical security changes

See [CRITICAL_HARDENING.md](CRITICAL_HARDENING.md) for new clinic access rules, patient verification migration, production configuration, isolated seed safeguards and staged offline device acceptance.
