from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Staff
from facilities.models import Facility
from patients.models import Patient, PatientAccess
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
                             facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(
            first_name="Sync", last_name="Patient", phone="699000111",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)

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
        item = self._item(uid)
        r1 = self.client.post("/api/v1/sync/", {"items": [item]}, format="json")
        r2 = self.client.post("/api/v1/sync/", {"items": [item]}, format="json")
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


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class HeaderIdempotencyTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="hdr-user", password="x")
        self.facility = Facility.objects.create(
            name="HDR Clinic", code="HDR-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="HDR Staff",
                             facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(
            first_name="HDR", last_name="Patient", phone="699000333",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)

    def test_visit_endpoint_header_idempotency(self):
        self.client.force_authenticate(self.user)
        uid = "66666666-6666-6666-6666-666666666666"
        payload = {
            "patient_id": self.patient.id,
            "facility_id": self.facility.id,
            "visit_date": timezone.now().isoformat(),
            "notes": "hdr",
            "diagnosis": "X",
            "prescriptions": [],
        }
        r1 = self.client.post("/api/v1/visits/", payload, format="json", HTTP_IDEMPOTENCY_KEY=uid)
        r2 = self.client.post("/api/v1/visits/", payload, format="json", HTTP_IDEMPOTENCY_KEY=uid)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2["X-Idempotent-Replay"], "true")
        self.assertEqual(Visit.objects.filter(client_uuid=uid).count(), 1)


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class StaffOfflineAssetsTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="assets-user", password="x")
        self.facility = Facility.objects.create(
            name="Assets Clinic", code="ASSETS-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="Assets Staff",
                             facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(
            first_name="AS", last_name="Patient", phone="699000444",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)

    @override_settings(OFFLINE_MANAGED_DEVICES=True)
    def test_home_has_offline_assets(self):
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.user)
        from common.models import OfflineDevice
        from common.vault import device_digest
        self.client.cookies["carnet_device"] = "synthetic-assets-device"
        OfflineDevice.objects.create(user=self.user, facility=self.facility, label="QA",
            token_digest=device_digest("synthetic-assets-device"), approved=True)
        r = self.client.get("/home/")
        b = r.content.decode()
        self.assertIn('name="csrf-token"', b)
        self.assertIn("js/outbox", b)
        self.assertIn("js/offline-sync", b)
        self.assertIn('id="offline-chip"', b)
        self.assertIn('id="logout-form"', b)

    def test_visit_form_has_offline_hook(self):
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.user)
        r = self.client.get(f"/visits/new/?patient_id={self.patient.id}")
        b = r.content.decode()
        self.assertIn('id="visit-form"', b)
        self.assertIn(f'data-patient-id="{self.patient.id}"', b)
        self.assertIn("js/visit-offline", b)

    def test_sync_endpoint_requires_auth(self):
        r = self.client.post("/api/v1/sync/", {"items": []}, format="json")
        self.assertIn(r.status_code, (401, 403))


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class PatientSyncTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="pat-sync", password="x")
        self.facility = Facility.objects.create(
            name="Pat Clinic", code="PAT-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="Pat Staff",
                             facility=self.facility, role="doctor")

    def _item(self, client_uuid, phone="699000777", **over):
        payload = {
            "first_name": "Offline",
            "last_name": "Patient",
            "phone": phone,
            "sex": "M",
            "region": "CE",
            "consent_status": "given",
            "consent_cannot_reason": "",
            "data_sharing_consent": "",
        }
        payload.update(over)
        return {"type": "patient", "client_uuid": client_uuid, "payload": payload}

    def test_batch_creates_patient(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [self._item("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")]
        }, format="json")
        self.assertEqual(r.status_code, 200)
        res = r.data["results"][0]
        self.assertEqual(res["status"], "created")
        self.assertIn("patient_code", res["data"])
        p = Patient.objects.get(client_uuid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
        self.assertEqual(p.phone, "699000777")

    def test_patient_replay(self):
        self.client.force_authenticate(self.user)
        uid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        item = self._item(uid)
        r1 = self.client.post("/api/v1/sync/", {"items": [item]}, format="json")
        r2 = self.client.post("/api/v1/sync/", {"items": [item]}, format="json")
        self.assertEqual(r1.data["results"][0]["status"], "created")
        self.assertEqual(r2.data["results"][0]["status"], "replayed")
        self.assertEqual(r1.data["results"][0]["id"], r2.data["results"][0]["id"])
        self.assertEqual(Patient.objects.filter(client_uuid=uid).count(), 1)

    def test_patient_duplicate_phone(self):
        Patient.objects.create(first_name="Existing", last_name="One",
                               phone="699000888", consent_status="given")
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [self._item("cccccccc-cccc-cccc-cccc-cccccccccccc", phone="699000888")]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")
        self.assertIn("phone", r.data["results"][0]["errors"])

    def test_patient_pending_requires_reason(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/sync/", {
            "items": [self._item("dddddddd-dddd-dddd-dddd-dddddddddddd",
                                 consent_status="pending", consent_cannot_reason="")]
        }, format="json")
        self.assertEqual(r.data["results"][0]["status"], "error")
        self.assertIn("consent_cannot_reason", r.data["results"][0]["errors"])

    def test_patients_new_page_has_offline_hook(self):
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.user)
        r = self.client.get("/patients/new/")
        b = r.content.decode()
        self.assertIn('id="patient-form"', b)
        self.assertIn("js/patient-offline", b)


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class VisitNestedSyncTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="vns", password="x")
        self.facility = Facility.objects.create(
            name="VNS Clinic", code="VNS-1", phone="", quartier="", city="",
            region="CE", is_active=True, approved_at=timezone.now(),
        )
        Staff.objects.create(user=self.user, full_name="VNS Staff",
                             facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(
            first_name="VNS", last_name="Patient", phone="699001111",
            consent_status="given",
        )
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)

    def test_nested_labs_and_vaccinations_created(self):
        from labs.models import LabResult
        from vaccinations.models import Vaccination
        self.client.force_authenticate(self.user)
        uid = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
        r = self.client.post("/api/v1/sync/", {
            "items": [{
                "type": "visit",
                "client_uuid": uid,
                "payload": {
                    "patient_id": self.patient.id,
                    "facility_id": self.facility.id,
                    "visit_date": timezone.now().isoformat(),
                    "notes": "nested", "diagnosis": "Checkup",
                    "prescriptions": [],
                    "lab_results": [
                        {"test_name": "Hemoglobin", "result_value": "12.5", "unit": "g/dL", "notes": ""}
                    ],
                    "vaccinations": [
                        {"vaccine_name": "BCG", "date_given": "2026-12-23",
                         "dose_number": 1, "notes": ""}
                    ],
                }
            }]
        }, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["results"][0]["status"], "created")
        visit = Visit.objects.get(client_uuid=uid)
        self.assertEqual(LabResult.objects.filter(visit=visit).count(), 1)
        self.assertEqual(LabResult.objects.get(visit=visit).test_name, "Hemoglobin")
        self.assertEqual(Vaccination.objects.filter(visit=visit).count(), 1)
        v = Vaccination.objects.get(visit=visit)
        self.assertEqual(v.vaccine_name, "BCG")
        self.assertEqual(v.patient_id, self.patient.id)

    def test_replay_does_not_duplicate_nested(self):
        from labs.models import LabResult
        from vaccinations.models import Vaccination
        self.client.force_authenticate(self.user)
        uid = "ffffffff-ffff-ffff-ffff-ffffffffffff"
        payload = {"items": [{
            "type": "visit", "client_uuid": uid,
            "payload": {
                "patient_id": self.patient.id,
                "facility_id": self.facility.id,
                "visit_date": timezone.now().isoformat(),
                "notes": "", "diagnosis": "",
                "prescriptions": [],
                "lab_results": [{"test_name": "Glucose", "result_value": "5.5"}],
                "vaccinations": [{"vaccine_name": "Polio", "date_given": "2026-12-23"}],
            }
        }]}
        r1 = self.client.post("/api/v1/sync/", payload, format="json")
        r2 = self.client.post("/api/v1/sync/", payload, format="json")
        self.assertEqual(r1.data["results"][0]["status"], "created")
        self.assertEqual(r2.data["results"][0]["status"], "replayed")
        visit = Visit.objects.get(client_uuid=uid)
        self.assertEqual(Visit.objects.filter(client_uuid=uid).count(), 1)
        self.assertEqual(LabResult.objects.filter(visit=visit).count(), 1)
        self.assertEqual(Vaccination.objects.filter(visit=visit).count(), 1)

    def test_visit_read_includes_vaccinations(self):
        from vaccinations.models import Vaccination
        self.client.force_authenticate(self.user)
        visit = Visit.objects.create(
            patient=self.patient, facility=self.facility, staff=self.user,
            visit_date=timezone.now(), notes="", diagnosis="",
        )
        Vaccination.objects.create(
            patient=self.patient, visit=visit,
            vaccine_name="Measles", date_given=timezone.now().date(),
        )
        r = self.client.get(f"/api/v1/visits/{visit.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data.get("vaccinations", [])), 1)
        self.assertEqual(r.data["vaccinations"][0]["vaccine_name"], "Measles")

    def test_visit_form_has_lab_and_vacc_formsets(self):
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.user)
        r = self.client.get(f"/visits/new/?patient_id={self.patient.id}")
        b = r.content.decode()
        self.assertIn('data-formset="lab_results"', b)
        self.assertIn('data-formset="vaccinations"', b)
        self.assertIn('id_lab_results-TOTAL_FORMS', b)
        self.assertIn('id_vaccinations-TOTAL_FORMS', b)
