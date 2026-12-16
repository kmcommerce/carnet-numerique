# Contributing to Carnet Numérique

Thank you for your interest in contributing. This guide covers the development workflow.

---

## Development Setup

### Prerequisites

- Docker Desktop
- Git
- Python 3.10+ (optional, for local test runs)
- A text editor

### 5-minute setup

```bash
# 1. Clone
git clone https://github.com/kmcommerce/carnet-numerique.git
cd carnet-numerique

# 2. Create .env from example
cp .env.example .env
# Edit .env:
#   DJANGO_DEBUG=True
#   DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
#   POSTGRES_PASSWORD=devpassword (or any)

# 3. Start stack
docker compose up -d --build

# 4. Migrate
docker compose exec web python manage.py migrate

# 5. Create superuser
docker compose exec web python manage.py createsuperuser

# 6. Seed demo data (optional)
docker compose exec web python manage.py seed_demo_data

Access:

Staff portal: http://localhost:8000/

Patient portal: http://localhost:8000/patient/

Admin portal: http://localhost:8000/admin-portal/

Django admin: http://localhost:8000/admin/

Code Style
Python
Black for formatting (88 char line length)

isort for import sorting

Django conventions — follow existing patterns in the codebase

# Before committing, format
pip install black isort
black .
isort .

Templates
2-space indentation for HTML

Follow existing patterns in templates/

Commits
Use semantic prefixes:

Prefix	When
feat:	New feature
fix:	Bug fix
docs:	Documentation only
refactor:	Code restructure, no behavior change
test:	Adding or updating tests
chore:	Maintenance (deps, config)

Examples:

text
feat: add bulk staff import via CSV
fix: logout link uses POST on Django 5
docs: add API reference
chore: update requirements.txt

Testing
Run all tests
bash
docker compose exec web python manage.py test

Run analytics tests specifically
bash
docker compose exec web python manage.py test analytics -v 2
Django check (system diagnostics)
bash
docker compose exec web python manage.py check

Writing tests
Tests live in each app:

app/tests.py — main tests

app/tests_reports.py — report-specific tests (analytics)

Example test:
from django.test import TestCase
from patients.models import Patient

class PatientTests(TestCase):
    def test_patient_code_generates(self):
        p = Patient.objects.create(
            first_name="Test", last_name="Patient",
            phone="677000000", consent_status="given",
        )
        self.assertTrue(p.patient_code.startswith("CM-"))

    def test_consent_required_for_creation(self):
        # consent_status defaults to pending — that's allowed
        # but consent_cannot_reason is required for pending
        # ... test the validation

Important: Every PR must include tests for new behavior.

Branching Strategy
main — always deployable. Never force-push.

Feature branches — feature/<short-name>, e.g. feature/bulk-staff-import

Bugfix branches — fix/<short-name>

Docs branches — docs/<short-name>

Workflow:

# Start from main
git checkout main
git pull

# Create a branch
git checkout -b feature/my-new-feature

# Make changes, test, commit
git add .
git commit -m "feat: my new feature"

# Push branch
git push -u origin feature/my-new-feature

# Open PR on GitHub → main branch

Pull Request Process
Create the PR with a clear title and description

Tests must pass — CI will check (or manual manage.py test)

One reviewer approves

Squash merge to main

Delete the feature branch after merge

PR description template:

## What
Short description of what changed.

## Why
The reason for the change.

## How tested
- [ ] Unit tests added for new behavior
- [ ] Tested manually on local dev
- [ ] Verified existing tests still pass

Deploying Changes
Local → GitHub
bash
git add .
git commit -m "feat: description"
git push

GitHub → Production VM
On the VM (GCP SSH):

bash
cd /opt/carnet-numerique
git pull
docker compose up -d --build --force-recreate web
If a migration was added:

bash
docker compose exec web python manage.py migrate

Verify:

bash
curl -I https://carnetnumerique.com/
Emergency rollback
If a deploy breaks production:

cd /opt/carnet-numerique
git checkout <previous-commit-hash>
docker compose up -d --build --force-recreate web
Then fix the issue on a branch and re-deploy properly.

Adding a New Model
Edit app/models.py — add the model class

Generate migration:

bash
docker compose exec web python manage.py makemigrations <app>

Apply migration:

bash
docker compose exec web python manage.py migrate

Register in admin — app/admin.py

Add to serializers — app/serializers.py (if API-exposed)

Add tests — app/tests.py

Commit + push

Migration naming
Auto-generated names are fine (e.g., 0006_patient_data_sharing_consent_and_more.py)

If you need a custom name: makemigrations <app> --name descriptive_name

Data migrations
If you're changing existing data (not just adding columns), use a RunPython operation:

from django.db import migrations

def backfill_data(apps, schema_editor):
    MyModel = apps.get_model("app", "MyModel")
    MyModel.objects.filter(old_field=True).update(new_field="value")

class Migration(migrations.Migration):
    dependencies = [("app", "0001_initial")]
    operations = [migrations.RunPython(backfill_data, migrations.RunPython.noop)]

Adding a New Endpoint
Define the view — app/views.py or app/api_views.py

Define the serializer — app/serializers.py (if needed)

Wire the URL — config/urls.py or app/urls.py

Add tests — app/tests.py

Update API.md — document the endpoint

Commit + push

Example ViewSet endpoint:

python
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

class MyModelViewSet(viewsets.ModelViewSet):
    queryset = MyModel.objects.all()
    serializer_class = MyModelSerializer
    permission_classes = [IsAuthenticated]
Always add IsAuthenticated (or stricter) permission. Never expose endpoints without auth.


Common Issues
ModuleNotFoundError: No module named 'whitenoise'
Fix: rebuild Docker image:

bash
docker compose up -d --build --force-recreate web
pip install runs during build — you need --build to install new dependencies.

FieldError: Cannot resolve keyword 'x' into field

Cause: querying on a field that doesn't exist on the model.

Fix: check app/models.py — is the field defined? If you added it in code, did you makemigrations + migrate?

Static files not loading (404 on /static/css/app.css)
Cause: WhiteNoise middleware not loaded (usually after a dependency change).

Fix: rebuild image, then collectstatic:

docker compose up -d --build --force-recreate web
docker compose exec web python manage.py collectstatic --noinput
Logout returns 405
Cause: Django 5 requires POST for logout.

Fix: ensure logout forms use <form method="post"> with {% csrf_token %}, and config/urls.py points to logout_view (not LogoutView).

Security Guidelines
When contributing code:

Never commit secrets — use .env (gitignored)

Never log PII — patient names, phones, IDs should not appear in logs

Always require authentication — IsAuthenticated on all API views

Always require superuser for reports — is_superuser check

Never edit patient data without audit — use audit() helper

Test anonymization — if you add a field to a model, verify it's excluded from reports



Code Review Checklist
Before approving a PR:

□ Tests pass
□ No secrets committed
□ No PII in logs
□ Auth is required on new endpoints
□ Admin/serializers updated for new fields
□ Migrations are clean
□ No debug print statements
□ Commit messages follow convention
□ New behavior has tests

Questions?
GitHub Issues: https://github.com/kmcommerce/carnet-numerique/issues

Project Lead: Edgar Mbialeu (cameroondata@gmail.com)

Thank you for contributing to Carnet Numérique. 🇨🇲
