"""Seed explicit fictional records only in the dedicated staging database."""
from datetime import date, timedelta
import os
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from common.seed_guard import require_isolated_database
from accounts.models import Staff, UserProfile
from facilities.models import Facility, Region
from patients.models import Patient, PatientAccess
from visits.models import Visit
from labs.models import LabResult
from prescriptions.models import Prescription
from vaccinations.models import Vaccination

CLINICS = (("A", "STAGE-YDE", "Fictional Clinic A — Yaoundé", Region.CENTRE, "Yaoundé"),
           ("B", "STAGE-DLA", "Fictional Clinic B — Douala", Region.LITTORAL, "Douala"))
ROLES = (Staff.Role.NURSE, Staff.Role.DOCTOR, Staff.Role.MANAGER)


class Command(BaseCommand):
    help = "Create ten clearly marked synthetic patients in isolated staging, five per clinic."

    @transaction.atomic
    def handle(self, *args, **options):
        if settings.CARNET_ENV != "staging":
            raise CommandError("This command requires the explicit staging environment.")
        require_isolated_database(allow_staging=True)
        required = ["ADMIN"] + [f"{role.value.upper()}_{letter}" for letter, *_ in CLINICS for role in ROLES]
        passwords = {key: os.getenv(f"STAGING_{key}_PASSWORD", "") for key in required}
        if any(len(value) < 20 for value in passwords.values()) or len(set(passwords.values())) != len(passwords):
            raise CommandError("Provide unique staging-only passwords of at least 20 characters.")
        User = get_user_model()
        def account(username, key, *, admin=False):
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": "Synthetic", "last_name": username, "is_active": True,
                "is_superuser": admin, "is_staff": admin,
            })
            if created:
                user.set_password(passwords[key])
                user.save(update_fields=["password"])
                UserProfile.objects.create(user=user, test_mode=True)
            elif (not UserProfile.objects.filter(user=user, test_mode=True).exists()
                  or user.is_superuser != admin or user.is_staff != admin
                  or not user.is_active or not user.check_password(passwords[key])):
                raise CommandError(f"Existing staging account {username} differs; refusing to overwrite.")
            return user
        admin = account("staging_admin", "ADMIN", admin=True)
        for letter, code, name, region, city in CLINICS:
            clinic, _ = Facility.objects.get_or_create(code=code, defaults={
                "name": name, "city": city, "region": region, "is_test_data": True,
                "is_active": True, "approved_at": timezone.now(), "approved_by": admin,
            })
            if not clinic.is_test_data or not clinic.is_active or not clinic.approved_at:
                raise CommandError(f"Staging clinic {code} is not an active synthetic clinic.")
            users = {}
            for role in ROLES:
                key = f"{role.value.upper()}_{letter}"
                user = account(f"staging_{role.value}_{letter.lower()}", key)
                profile, _ = Staff.objects.get_or_create(user=user, defaults={
                    "full_name": f"Synthetic {role.label} {letter}", "facility": clinic,
                    "role": role, "is_test_data": True,
                })
                if not profile.is_test_data or profile.facility_id != clinic.pk or profile.role != role:
                    raise CommandError("Existing synthetic staff scope differs.")
                users[role] = user
            for idx in range(1, 6):
                patient, _ = Patient.objects.get_or_create(patient_code=f"STAGE-{letter}-{idx:02}", defaults={
                    "first_name": f"Synthetic {letter}{idx:02}", "last_name": "TEST PATIENT",
                    "date_of_birth": date(1990 + idx, 1, 1), "sex": Patient.Sex.OTHER,
                    "phone": "", "national_id": "", "city": city, "region": region,
                    "consent_status": Patient.ConsentStatus.GIVEN, "consent_date": timezone.localdate(),
                    "is_test_data": True, "address_notes": "Fictional record. Not for clinical use.",
                })
                if not patient.is_test_data:
                    raise CommandError("Non-synthetic patient collision.")
                PatientAccess.objects.get_or_create(patient=patient, facility=clinic)
                visit, _ = Visit.objects.get_or_create(patient=patient, facility=clinic,
                    notes="STAGING baseline encounter — fictional",
                    defaults={"staff":users[Staff.Role.DOCTOR], "visit_date":timezone.now()-timedelta(days=idx),
                              "diagnosis":"Synthetic diagnosis placeholder", "is_test_data":True})
                LabResult.objects.get_or_create(visit=visit, test_name="Synthetic lab test",
                    defaults={"result_value":"TEST", "is_test_data":True})
                Prescription.objects.get_or_create(visit=visit, drug_name="Synthetic medication — not a real drug",
                    defaults={"dosage":"NOT FOR USE", "is_test_data":True})
                Vaccination.objects.get_or_create(visit=visit, patient=patient, vaccine_name="Synthetic vaccination",
                    defaults={"date_given":timezone.localdate(), "dose_number":1, "is_test_data":True})
        self.stdout.write(self.style.SUCCESS("Seeded: 2 clinics, 10 patients, 10 linked encounters and 7 test logins."))
