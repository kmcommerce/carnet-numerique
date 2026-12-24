import uuid

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Staff
from audit.models import AuditLog
from facilities.models import Facility
from labs.models import LabResult
from patients.models import Patient, PatientAccess
from prescriptions.models import Prescription
from vaccinations.models import Vaccination
from visits.models import Visit


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class ClinicalSyncTests(APITestCase):
    def setUp(self):
        self.facility = Facility.objects.create(name="Clinic A", code="A", is_active=True, approved_at=timezone.now())
        self.other_facility = Facility.objects.create(name="Clinic B", code="B", is_active=True, approved_at=timezone.now())
        self.user = get_user_model().objects.create_user(username="clinician")
        Staff.objects.create(user=self.user, facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(first_name="Synthetic", last_name="Patient")
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)
        self.visit = Visit.objects.create(patient=self.patient, facility=self.facility,
                                         staff=self.user, visit_date=timezone.now())
        self.other_visit = Visit.objects.create(patient=self.patient, facility=self.other_facility,
                                               visit_date=timezone.now(), client_uuid=uuid.uuid4())
        self.client.force_authenticate(self.user)

    def item(self, kind, **payload):
        return {"type": kind, "client_uuid": str(uuid.uuid4()),
                "payload": {"visit_id": self.visit.id, **payload}}

    def batch(self, *items):
        response = self.client.post("/api/v1/sync/", {"items": items}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["results"]

    def test_independent_records_and_replays(self):
        items = [self.item("lab_result", test_name="Example", result_value="5"),
                 self.item("prescription", drug_name="Example", dosage="As directed"),
                 self.item("vaccination", vaccine_name="Example", date_given="2026-01-01")]
        first = self.batch(*items)
        second = self.batch(*items)
        self.assertEqual([r["status"] for r in first], ["created"] * 3)
        self.assertEqual([r["status"] for r in second], ["replayed"] * 3)
        self.assertEqual([r["id"] for r in first], [r["id"] for r in second])
        for model in (LabResult, Prescription, Vaccination):
            self.assertEqual(model.objects.filter(visit=self.visit).count(), 1)
        self.assertEqual(AuditLog.objects.filter(actor=self.user, action="create").count(), 3)

    def test_conflict_does_not_overwrite(self):
        item = self.item("lab_result", test_name="Example", result_value="5")
        self.batch(item)
        item["payload"]["result_value"] = "8"
        result = self.batch(item)[0]
        self.assertEqual(result["status"], "error")
        self.assertIn("client_uuid", result["errors"])
        self.assertEqual(LabResult.objects.get().result_value, "5")

    def test_nonstaff_and_inactive_facility_denied(self):
        outsider = get_user_model().objects.create_user(username="outsider")
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.post("/api/v1/sync/", {"items": []}, format="json").status_code, 403)
        self.client.force_authenticate(self.user)
        self.facility.is_active = False
        self.facility.save()
        self.assertEqual(self.client.post("/api/v1/sync/", {"items": []}, format="json").status_code, 403)

    def test_other_facility_records_denied(self):
        result = self.batch(self.item("prescription", visit_id=self.other_visit.id, drug_name="Example"))[0]
        self.assertEqual(result["status"], "error")
        self.assertEqual(Prescription.objects.count(), 0)
        replay = {"type": "visit", "client_uuid": str(self.other_visit.client_uuid), "payload": {}}
        self.assertEqual(self.batch(replay)[0]["status"], "error")
        self.assertEqual(self.client.get(f"/api/v1/visits/{self.other_visit.id}/").status_code, 404)

    def test_visit_delete_disallowed(self):
        self.assertEqual(self.client.delete(f"/api/v1/visits/{self.visit.id}/").status_code, 405)
        self.assertTrue(Visit.objects.filter(pk=self.visit.id).exists())

    def test_vaccine_patient_must_match(self):
        result = self.batch(self.item("vaccination", patient_id=self.patient.id + 1,
                                      vaccine_name="Example", date_given="2026-01-01"))[0]
        self.assertEqual(result["status"], "error")
        self.assertEqual(Vaccination.objects.count(), 0)

    def test_malformed_batch_does_not_abort_valid_items(self):
        malformed = self.item(["lab_result"], test_name="Example")
        good = self.item("lab_result", test_name="Example")
        results = self.batch(malformed, good)
        self.assertEqual([r["status"] for r in results], ["error", "created"])
        response = self.client.post("/api/v1/sync/", [good], format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/v1/sync/", {"items": [good] * 101}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_consent_requires_login(self):
        self.client.force_authenticate(None)
        self.client.cookies["django_language"] = "en"
        result = self.client.post(f"/patients/{self.patient.id}/consent/")
        self.assertEqual(result.status_code, 302)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.consent_status, "pending")
