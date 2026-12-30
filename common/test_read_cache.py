from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Staff
from facilities.models import Facility
from patients.models import Patient, PatientAccess
from prescriptions.models import Prescription
from vaccinations.models import Vaccination
from visits.models import Visit


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class PatientSnapshotTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="snap-user", password="x")
        self.facility = Facility.objects.create(
            name="Snap Clinic", code="SNAP-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="Snap Staff",
                             facility=self.facility, role="nurse")
        self.patient = Patient.objects.create(
            first_name="Snap", last_name="Patient", phone="699000555",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)
        self.visit = Visit.objects.create(
            patient=self.patient, facility=self.facility, staff=self.user,
            visit_date=timezone.now(), notes="snap notes", diagnosis="Malaria",
        )
        Prescription.objects.create(visit=self.visit, drug_name="Paracetamol",
                                    dosage="500mg", duration_days=3)
        Vaccination.objects.create(patient=self.patient, visit=self.visit, vaccine_name="BCG",
                                   date_given=timezone.now().date(), dose_number=1)

    def test_snapshot_requires_auth(self):
        r = self.client.get(f"/api/v1/patients/{self.patient.id}/snapshot/")
        self.assertIn(r.status_code, (401, 403))

    def test_snapshot_returns_patient_visits_vaccinations(self):
        self.client.force_authenticate(self.user)
        r = self.client.get(f"/api/v1/patients/{self.patient.id}/snapshot/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["patient"]["patient_code"], self.patient.patient_code)
        self.assertEqual(len(r.data["visits"]), 1)
        self.assertEqual(r.data["visits"][0]["diagnosis"], "Malaria")
        self.assertEqual(len(r.data["visits"][0]["prescriptions"]), 1)
        self.assertEqual(len(r.data["vaccinations"]), 1)
        self.assertEqual(r.data["vaccinations"][0]["vaccine_name"], "BCG")


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class OfflineReadShellTests(TestCase):
    def test_offline_patient_shell_public(self):
        r = self.client.get("/offline/patient/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "offline-reader")
        self.assertContains(r, "read-cache")

    def test_sw_precaches_offline_patient_shell(self):
        r = self.client.get("/sw.js")
        body = r.content.decode()
        self.assertIn("/offline/patient/", body)
        self.assertIn("carnet-shell-v9", body)
        self.assertIn("X-Carnet-Offline-Shell", body)
        self.assertIn("SHELL_PATHS.map", body)

    @override_settings(OFFLINE_MANAGED_DEVICES=True)
    def test_pages_include_capture_hooks_and_cache_script(self):
        user = get_user_model().objects.create_user(username="cap-user", password="x")
        facility = Facility.objects.create(
            name="Cap Clinic", code="CAP-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=user, full_name="Cap Staff",
                             facility=facility, role="nurse")
        patient = Patient.objects.create(
            first_name="Cap", last_name="Patient", phone="699000666",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=patient, facility=facility)
        self.client.cookies["django_language"] = "en"
        self.client.force_login(user)

        from common.models import OfflineDevice
        from common.vault import device_digest
        self.client.cookies["carnet_device"] = "synthetic-cache-device"
        OfflineDevice.objects.create(user=user, facility=facility, label="QA",
            token_digest=device_digest("synthetic-cache-device"), approved=True)
        r = self.client.get("/home/")
        home_body = r.content.decode()
        self.assertIn("js/read-cache", home_body)
        self.assertIn("js/staff-home.js", home_body)

        r = self.client.get(f"/patients/{patient.id}/")
        detail_body = r.content.decode()
        self.assertIn("js/patient-detail.js", detail_body)
        self.assertIn(f'data-cache-patient-id="{patient.id}"', detail_body)
