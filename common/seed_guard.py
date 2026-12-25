"""Destructive commands must never operate on a real clinical database."""
import os
from django.conf import settings
from django.core.management.base import CommandError


def require_isolated_database(*, allow_staging=False):
    name = str(settings.DATABASES["default"]["NAME"])
    allowed = ("test", "development", "staging") if allow_staging else ("test", "development")
    if (settings.CARNET_ENV not in allowed
            or os.getenv("SEED_MODE", "").lower() not in ("true", "1", "yes")
            or name not in ("carnet_demo", "carnet_test", ":memory:")):
        raise CommandError("Requires nonproduction CARNET_ENV, SEED_MODE=true and isolated carnet_demo/carnet_test database.")
    from patients.models import Patient
    from visits.models import Visit
    from facilities.models import Facility
    from accounts.models import Staff
    from labs.models import LabResult
    from prescriptions.models import Prescription
    from vaccinations.models import Vaccination
    for model in (Patient, Visit, Facility, Staff, LabResult, Prescription, Vaccination):
        if model.objects.filter(is_test_data=False).exists():
            raise CommandError("Database contains non-test records; refusing operation.")

    from common.models import OfflineDevice
    if OfflineDevice.objects.exists():
        raise CommandError("Offline device enrollments present; reconcile and retire the isolated database instead.")
