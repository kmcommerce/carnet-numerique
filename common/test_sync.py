from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Staff
from facilities.models import Facility
from patients.models import Patient
from visits.models import Visit


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class SyncBatchTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="sync-user", password="x")
        self.facility = Facility.objects.create(
            name="Sync Clinic", code="SYNC-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="Sync User",
                             facility=self.facility, role="nurse")
        self.patient = Patient.objects.create(
            first_name="Sync", last_name="Patient", phone="699000111",
            consent_status="given",
        )

    def _item(self, client_uuid, notes="offline visit", facility_id=None):
        return {
            "type": "visit",
            "client_uuid": client_uuid,
            "payload": {
                "patient_id": self.patient.id,
                "facility_id": facility_id or self.facility.id,
                "visit_date": timezone.now().isoformat(),
                "notes": notes,
                "diagnosis": "Malaria",
                "prescriptions": [],
            },
        }

    def test_batch_creates_visit(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [self._item("11111111-1111-1111-1111-111111111111")]
        }, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["results"][0]["status"], "created")
        self.assertEqual(Visit.objects.count(), 1)

    def test_replay_returns_existing(self):
        self.client.force_authenticate(self.user)
        uid = "22222222-2222-2222-2222-222222222222"
        r1 = self.client.post("/api/v1/sync/", {"items": [self._item(uid)]}, format="json")
        r2 = self.client.post("/api/v1/sync/", {"items": [self._item(uid)]}, format="json")
        self.assertEqual(r1.data["results"][0]["status"], "created")
        self.assertEqual(r2.data["results"][0]["status"], "replayed")
        self.assertEqual(r1.data["results"][0]["id"], r2.data["results"][0]["id"])
        self.assertEqual(Visit.objects.count(), 1)

    def test_other_facility_rejected(self):
        other = Facility.objects.create(
            name="Other", code="OTHER-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [self._item("33333333-3333-3333-3333-333333333333", facility_id=other.id)]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")
        self.assertIn("facility_id", r.data["results"][0]["errors"])
        self.assertEqual(Visit.objects.count(), 0)

    def test_invalid_payload_reported(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [{"type": "visit",
                       "client_uuid": "44444444-4444-4444-4444-444444444444",
                       "payload": {"patient_id": 99999, "facility_id": self.facility.id,
                                   "visit_date": "not-a-date"}}]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")
        self.assertEqual(Visit.objects.count(), 0)

    def test_unsupported_type_returns_error(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [{"type": "unknown_thing",
                       "client_uuid": "55555555-5555-5555-5555-555555555555",
                       "payload": {}}]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")

    def test_missing_client_uuid_reported(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [{"type": "visit",
                       "payload": {"patient_id": self.patient.id,
                                   "facility_id": self.facility.id,
                                   "visit_date": timezone.now().isoformat()}}]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")
        self.assertIn("client_uuid", r.data["results"][0]["errors"])
