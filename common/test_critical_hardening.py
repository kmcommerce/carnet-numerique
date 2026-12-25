import uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Staff
from audit.models import AuditLog
from common.models import OperationReceipt, OfflineDevice
from common.sms import send_sms
from common.vault import vault_scope, device_digest
from facilities.models import Facility
from patients.models import Patient, PatientAccess
from patients.auth_views import _issue_jwt, _patient_from_token
from visits.models import Visit


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class CriticalHardeningTests(APITestCase):
    def setUp(self):
        self.a = Facility.objects.create(name="A", code="A", is_active=True, approved_at=timezone.now())
        self.b = Facility.objects.create(name="B", code="B", is_active=True, approved_at=timezone.now())
        self.u = self.clinician("a", self.a)
        self.other = self.clinician("b", self.b)
        self.p = Patient.objects.create(first_name="Example", last_name="Patient", phone="677112233")
        PatientAccess.objects.create(patient=self.p, facility=self.a)
        self.client.force_authenticate(self.u)

    def clinician(self, name, facility, role="doctor"):
        user = get_user_model().objects.create_user(username=name, password="example", is_staff=True)
        Staff.objects.create(user=user, facility=facility, role=role)
        return user

    def test_patient_scope_and_snapshot_history(self):
        Visit.objects.create(patient=self.p, facility=self.a, visit_date=timezone.now())
        Visit.objects.create(patient=self.p, facility=self.b, visit_date=timezone.now())
        response = self.client.get(f"/api/v1/patients/{self.p.pk}/snapshot/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["visits"]), 1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/api/v1/patients/{self.p.pk}/").status_code, 404)
        self.client.force_login(self.other)
        self.client.cookies["django_language"] = "en"
        self.assertEqual(self.client.get(f"/patients/{self.p.pk}/card/").status_code, 404)

    def test_expired_grant_cannot_borrow_other_facilities_expiration(self):
        PatientAccess.objects.filter(patient=self.p, facility=self.a).update(expires_at=timezone.now())
        PatientAccess.objects.create(patient=self.p, facility=self.b)
        self.assertEqual(self.client.get(f"/api/v1/patients/{self.p.pk}/").status_code, 404)

    def test_unapproved_and_manager_access_denied(self):
        self.a.approved_at = None
        self.a.save()
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)
        manager = self.clinician("manager", self.b, "manager")
        self.client.force_login(manager)
        self.client.force_authenticate(manager)
        self.assertEqual(self.client.get("/admin-portal/").status_code, 403)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.get("/api/v1/reports/").status_code, 403)

    def test_receipt_actor_digest_and_audit(self):
        uid = str(uuid.uuid4())
        data = {"first_name":"New", "last_name":"Example", "consent_status":"given"}
        headers = {"HTTP_IDEMPOTENCY_KEY": uid}
        self.assertEqual(self.client.post("/api/v1/patients/", data, format="json", **headers).status_code, 201)
        self.assertEqual(self.client.post("/api/v1/patients/", data, format="json", **headers).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/patients/", {**data,"first_name":"Changed"}, format="json", **headers).status_code, 409)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post("/api/v1/patients/", data, format="json", **headers).status_code, 409)
        self.assertEqual(OperationReceipt.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="create").count(), 1)

    def test_parent_uuid_mapping(self):
        parent, child, lab = (str(uuid.uuid4()) for _ in range(3))
        items = [
            {"type":"patient","client_uuid":parent,"payload":{"first_name":"New","last_name":"Example","consent_status":"given"}},
            {"type":"visit","client_uuid":child,"payload":{"patient_client_uuid":parent,"facility_id":self.a.pk,"visit_date":timezone.now().isoformat()}},
            {"type":"lab_result","client_uuid":lab,"payload":{"visit_client_uuid":child,"test_name":"Synthetic"}},
        ]
        response = self.client.post("/api/v1/sync/", {"items":items}, format="json")
        self.assertEqual([r["status"] for r in response.data["results"]], ["created"]*3)

    def test_otp_unverified_attempt_limit_purpose_and_revocation(self):
        code = self.p.generate_otp("signup", "Original123!")
        self.assertFalse(self.p.check_portal_password("Original123!"))
        self.assertFalse(self.p.verify_otp(code, challenge=uuid.uuid4()))
        self.assertIsNone(self.p.generate_otp("signup", "Another123!"))
        self.assertFalse(self.p.verify_otp(code, "reset", "Another123!"))
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(4):
            self.assertFalse(self.p.verify_otp(wrong))
        self.assertTrue(self.p.verify_otp(code))
        self.assertFalse(self.p.verify_otp(code))
        token = _issue_jwt(self.p)["token"]
        self.assertIsNotNone(_patient_from_token(token))
        Patient.objects.filter(pk=self.p.pk).update(portal_otp_sent_at=timezone.now()-timezone.timedelta(minutes=2))
        reset = self.p.generate_otp("reset")
        self.assertFalse(self.p.verify_otp(reset, "signup"))
        self.assertTrue(self.p.verify_otp(reset, "reset", "Reset123!"))
        self.assertIsNone(_patient_from_token(token))
        self.assertTrue(self.p.check_portal_password("Reset123!"))

    def test_otp_five_failed_guesses_lock_challenge(self):
        code = self.p.generate_otp("signup", "Original123!")
        for _ in range(5):
            self.assertFalse(self.p.verify_otp("000000"))
        self.assertFalse(self.p.verify_otp(code))

    @patch("patients.auth_views.send_sms", return_value=True)
    def test_signup_api_requires_matching_challenge_and_verification(self, mocked_sms):
        self.client.force_authenticate(None)
        signup = self.client.post("/api/v1/patients/auth/signup/", {
            "phone":self.p.phone, "patient_code":self.p.patient_code, "password":"Original123!"
        }, format="json")
        self.assertEqual(signup.status_code, 201)
        code = mocked_sms.call_args.args[1].split("code is ")[1].split(".")[0]
        login = {"phone":self.p.phone, "password":"Original123!"}
        self.assertEqual(self.client.post("/api/v1/patients/auth/login/", login, format="json").status_code, 400)
        verify = {"phone":self.p.phone, "otp":code, "challenge":str(uuid.uuid4())}
        self.assertEqual(self.client.post("/api/v1/patients/auth/verify-otp/", verify, format="json").status_code, 400)
        verify["challenge"] = signup.data["challenge"]
        self.assertEqual(self.client.post("/api/v1/patients/auth/verify-otp/", verify, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/v1/patients/auth/login/", login, format="json").status_code, 200)

    @override_settings(OFFLINE_MANAGED_DEVICES=True)
    def test_device_enrollment_requires_approval(self):
        self.client.force_login(self.u)
        self.client.cookies["django_language"] = "en"
        result = self.client.post("/offline-device/", {"label":"Clinic tablet"})
        self.assertEqual(result.status_code, 302)
        self.assertTrue(result.cookies["carnet_device"]["httponly"])
        self.assertFalse(OfflineDevice.objects.get().approved)
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)
        OfflineDevice.objects.update(approved=True)
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 200)

    @override_settings(OFFLINE_MANAGED_DEVICES=True)
    def test_vault_account_binding_and_sync_rejection(self):
        self.client.force_login(self.u)
        token = "synthetic-device-token"
        self.client.cookies["carnet_device"] = token
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)
        device = OfflineDevice.objects.create(user=self.u, facility=self.a, token_digest=device_digest(token), label="Test device", approved=True)
        response = self.client.get("/api/v1/offline-lease/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["scope"], vault_scope(self.u, token))
        device.approved = False
        device.save()
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)
        device.approved = True
        device.save()
        self.client.force_authenticate(self.other)
        response = self.client.post("/api/v1/sync/", {"items":[]}, format="json", HTTP_X_CARNET_SCOPE=vault_scope(self.u, token))
        self.assertEqual(response.status_code, 403)

    @override_settings(OFFLINE_MANAGED_DEVICES=False)
    def test_offline_lease_disabled_by_default(self):
        self.client.force_login(self.u)
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)

    @override_settings(CARNET_ENV="production")
    @patch.dict("os.environ", {"SEED_MODE":"true", "SMS_ENABLED":"False"})
    def test_production_seed_guard_and_sms_failure(self):
        for command in ("seed_demo_data", "seed_test_data", "cleanup_test_data"):
            with self.assertRaises(CommandError):
                call_command(command)
        self.assertFalse(send_sms("677112233", "secret code"))
