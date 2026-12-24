"""
Delete all test data (is_test_data=True) across every flagged model.

Deletion order respects PROTECT FKs:
  Vaccination -> LabResult -> Prescription -> Visit -> Patient -> Staff -> Facility
"""
from common.seed_guard import require_isolated_database
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Staff
from facilities.models import Facility
from labs.models import LabResult
from patients.models import Patient
from prescriptions.models import Prescription
from vaccinations.models import Vaccination
from visits.models import Visit


class Command(BaseCommand):
    help = "Delete all test data (is_test_data=True)"

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **options):
        require_isolated_database()
        if not options["confirm"]:
            self.stdout.write("Dry run: no records removed. Re-run with --confirm.")
            return
        self.stdout.write("Cleaning up test data...")

        with transaction.atomic():
            # Leaf-level records first (may PROTECT visit/patient)
            n_vaccinations = Vaccination.objects.filter(is_test_data=True).delete()[0]
            n_labs         = LabResult.objects.filter(is_test_data=True).delete()[0]
            n_prescriptions = Prescription.objects.filter(is_test_data=True).delete()[0]

            # Visits (PROTECT FK to Patient/Facility; CASCADE also catches any
            # prescription/lab attached to a test visit that wasn't flag-set)
            n_visits = Visit.objects.filter(is_test_data=True).delete()[0]

            # Patients, then staff, then facilities
            n_patients = Patient.objects.filter(is_test_data=True).delete()[0]
            from django.contrib.auth import get_user_model
            get_user_model().objects.filter(staff_profile__is_test_data=True).update(is_active=False)
            n_staff    = Staff.objects.filter(is_test_data=True).delete()[0]
            n_facilities = Facility.objects.filter(is_test_data=True).delete()[0]

        self.stdout.write(self.style.SUCCESS(
            f"Deleted: {n_vaccinations} vaccinations, {n_labs} labs, "
            f"{n_prescriptions} prescriptions, {n_visits} visits, "
            f"{n_patients} patients, {n_staff} staff, {n_facilities} facilities"
        ))
