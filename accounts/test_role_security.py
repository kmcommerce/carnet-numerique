import base64
import uuid
from datetime import timedelta
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from accounts.models import Staff, CredentialReview, AdministratorMFA
from accounts.mfa import provision
from accounts.invitations import invitation_token
from facilities.models import Facility
from patients.models import Patient, PatientAccess
from visits.models import Visit
from labs.models import LabResult
from prescriptions.models import Prescription, DispensingRecord

@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RoleSecurityTests(TestCase):
    password = "Test-Ridge!841-Wind"
    def setUp(self):
        self.User = get_user_model()
        self.a = Facility.objects.create(name="Synthetic Clinic A", code="A", is_active=True, approved_at=timezone.now())
        self.b = Facility.objects.create(name="Synthetic Clinic B", code="B", is_active=True, approved_at=timezone.now())
        self.patient = Patient.objects.create(first_name="Synthetic", last_name="Patient", consent_status="given")
        self.other = Patient.objects.create(first_name="Unrelated", last_name="Patient", consent_status="given")
        PatientAccess.objects.create(patient=self.patient, facility=self.a)
        PatientAccess.objects.create(patient=self.other, facility=self.b)
        self.visit = Visit.objects.create(patient=self.patient, facility=self.a, visit_date=timezone.now())
        self.outside = Visit.objects.create(patient=self.other, facility=self.b, visit_date=timezone.now())
        self.client.cookies["django_language"] = "en"
        self.admin = self.User.objects.create_superuser("secure-admin", password=self.password)

    def staff(self, role, **kwargs):
        user = self.User.objects.create_user(role + str(uuid.uuid4()), password=self.password)
        staff = Staff.objects.create(user=user, role=role, facility=self.a, **kwargs)
        return staff

    def login(self, user):
        self.client.force_login(user)
        self.client.cookies["django_language"] = "en"

    def sync(self, kind, payload):
        return self.client.post("/api/v1/sync/", {"items":[{"type":kind, "client_uuid":str(uuid.uuid4()), "payload":payload}]}, content_type="application/json")

    def test_nurse_records_nursing_not_diagnosis_or_prescriptions(self):
        nurse = self.staff("nurse")
        self.login(nurse.user)
        body = {"patient_id":self.patient.pk,"facility_id":self.a.pk,"visit_date":timezone.now().isoformat()}
        self.assertEqual(self.sync("visit", {**body, "diagnosis":"Forbidden diagnosis"}).json()["results"][0]["status"], "error")
        self.assertEqual(self.sync("visit", {**body, "prescriptions":[{"drug_name":"Forbidden"}]}).json()["results"][0]["status"], "error")
        self.assertEqual(self.sync("lab_result", {"visit_id":self.visit.pk,"test_name":"Forbidden"}).json()["results"][0]["status"], "error")
        self.assertEqual(self.sync("prescription", {"visit_id":self.visit.pk,"drug_name":"Forbidden"}).json()["results"][0]["status"], "error")
        self.assertEqual(self.sync("visit", {**body, "notes":"Nursing observations"}).json()["results"][0]["status"], "created")
        self.assertEqual(self.sync("vaccination", {"visit_id":self.visit.pk,"vaccine_name":"Synthetic","date_given":timezone.localdate().isoformat()}).json()["results"][0]["status"], "created")
        self.assertNotContains(self.client.get("/visits/new/?patient_id="+str(self.patient.pk)), 'name="diagnosis"')

    def test_nurse_can_transcribe_existing_result_during_intake(self):
        nurse = self.staff("nurse")
        self.login(nurse.user)
        body = {"patient_id": self.patient.pk, "facility_id": self.a.pk, "visit_date": timezone.now().isoformat()}
        for lab in ({"test_name": "QA result", "result_value": "7"}, {"test_name": "QA result", "reported_source": "QA report"}):
            self.assertEqual(self.sync("visit", {**body, "lab_results": [lab]}).json()["results"][0]["status"], "error")
        self.assertFalse(LabResult.objects.exists())
        lab = {"test_name": "QA result", "result_value": "7", "unit": "QA units", "reported_source": "Synthetic lab report"}
        self.assertEqual(self.sync("visit", {**body, "lab_results": [lab]}).json()["results"][0]["status"], "created")
        result = LabResult.objects.get()
        self.assertEqual(result.reported_source, lab["reported_source"])
        self.assertEqual(result.visit.staff, nurse.user)
        self.assertEqual(result.visit.patient, self.patient)
        self.assertEqual(self.client.get(f"/api/v1/visits/{result.visit_id}/").json()["lab_results"][0]["reported_source"], lab["reported_source"])
        detail = self.client.get(f"/patients/{self.patient.pk}/")
        self.assertContains(detail, "Synthetic lab report")
        self.assertContains(detail, "Reported result")
        page = self.client.get(f"/visits/new/?patient_id={self.patient.pk}")
        self.assertContains(page, 'data-formset="lab_results"')
        self.assertContains(page, "reported_source")
        self.assertNotContains(page, 'name="diagnosis"')
        # No independent direct lab submission or another patient's record.
        self.assertEqual(self.sync("lab_result", {**lab, "visit_id": self.visit.pk}).json()["results"][0]["status"], "error")
        self.assertEqual(self.client.get(f"/patients/{self.other.pk}/").status_code, 404)

    def test_nurse_web_intake_saves_supplied_lab_result(self):
        nurse = self.staff("nurse")
        self.login(nurse.user)
        url = f"/visits/new/?patient_id={self.patient.pk}"
        data = {"client_uuid": str(uuid.uuid4()), "facility": self.a.pk, "visit_date": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
                "notes":"Synthetic intake", "prescriptions-TOTAL_FORMS":"0", "prescriptions-INITIAL_FORMS":"0",
                "lab_results-TOTAL_FORMS":"1", "lab_results-INITIAL_FORMS":"0",
                "vaccinations-TOTAL_FORMS":"0", "vaccinations-INITIAL_FORMS":"0",
                "lab_results-0-test_name":"Synthetic test", "lab_results-0-result_value":"QA"}
        response = self.client.post(url, data)
        self.assertContains(response, "Nurses must also enter")
        self.assertFalse(LabResult.objects.exists())
        data["lab_results-0-reported_source"] = "Synthetic report"
        self.assertRedirects(self.client.post(url, data), f"/patients/{self.patient.pk}/")
        lab = LabResult.objects.get()
        self.assertEqual(lab.reported_source, "Synthetic report")
        self.assertEqual(lab.visit.staff_id, nurse.user_id)

    def test_reserved_specialists_cannot_activate_or_use_existing_sessions(self):
        from accounts.invitations import ready
        from admin_portal.csv_import import validate_row
        from common.permissions import active_staff
        for role in ("lab_technician", "pharmacist"):
            staff = self.staff(role)
            self.login(staff.user)
            self.assertIsNone(active_staff(staff.user))
            self.assertEqual(self.client.get("/staff/workbench/").status_code, 403)
            self.assertEqual(self.client.post("/staff/workbench/", {"visit_id": self.visit.pk}).status_code, 403)
            self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)
            self.assertEqual(self.client.post("/api/v1/token/", {"username": staff.user.username, "password": self.password}).status_code, 401)
            self.assertTrue(validate_row({"username":"new", "first_name":"Test", "last_name":"Staff", "facility_code":"A", "role": role, "email":"qa@example.invalid"}, set(), {"A": self.a}))
            self.login(self.admin)
            staff.approval_pending = True
            staff.activation_required = True
            staff.save()
            staff.user.is_active = False
            staff.user.save()
            self.assertFalse(ready(staff))
            self.assertEqual(self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id]), {"verified":"yes", "verification_reference":"QA"}).status_code, 403)
            staff.refresh_from_db()
            self.assertTrue(staff.approval_pending)
            self.assertFalse(staff.user.is_active)
        self.assertNotContains(self.client.get(reverse("admin_portal:staff_create")), 'value="pharmacist"')
        self.assertNotContains(self.client.get(reverse("admin_portal:staff_create")), 'value="lab_technician"')

    def test_patient_portal_shows_own_lab_and_prescriptions_only(self):
        for pt, visit, label in ((self.patient, self.visit, "Visible"), (self.other, self.outside, "Hidden")):
            LabResult.objects.create(visit=visit, test_name=f"{label} test", result_value="QA", reported_source=f"{label} report")
            Prescription.objects.create(visit=visit, drug_name=f"{label} medicine")
        self.patient.portal_verified_at = timezone.now()
        self.patient.save(update_fields=["portal_verified_at"])
        session = self.client.session
        session["patient_id"] = self.patient.pk
        session["patient_auth_version"] = self.patient.portal_auth_version
        session.save()
        result = self.client.get("/patient/")
        self.assertContains(result, "Visible test")
        self.assertContains(result, "Visible report")
        self.assertContains(result, "Visible medicine")
        self.assertNotContains(result, "Hidden test")
        self.assertNotContains(result, "Hidden medicine")

    def test_reception_only_registration_and_scoped_minimal_search(self):
        staff = self.staff("receptionist")
        self.login(staff.user)
        self.assertContains(self.client.get("/staff/workbench/?q=Synthetic"), "Synthetic")
        self.assertNotContains(self.client.get("/staff/workbench/?q=Unrelated"), "Unrelated Patient")
        self.assertEqual(self.client.get(f"/patients/{self.patient.pk}/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)
        response = self.client.post("/patients/new/", {
            "client_uuid":str(uuid.uuid4()), "first_name":"Reception", "last_name":"New", "consent_status":"given"})
        self.assertRedirects(response, reverse("staff_workbench"))
        self.assertTrue(PatientAccess.objects.filter(patient__first_name="Reception", facility=self.a).exists())

    @override_settings(ENABLE_SPECIALIST_WORKSPACES=True)
    def test_lab_scoped_result_not_full_history(self):
        self.login(self.staff("lab_technician").user)
        self.assertEqual(self.client.get("/api/v1/visits/").status_code, 403)
        self.assertEqual(self.client.get(f"/patients/{self.patient.pk}/").status_code, 403)
        data = {"visit_id": self.visit.pk, "client_uuid":str(uuid.uuid4()), "test_name":"Synthetic lab", "result_value":"QA"}
        self.assertEqual(self.client.post("/staff/workbench/", data).status_code, 302)
        self.assertEqual(self.client.post("/staff/workbench/", data).status_code, 302)
        self.assertEqual(LabResult.objects.filter(visit=self.visit).count(), 1)
        self.assertEqual(self.client.post("/staff/workbench/", {**data,"visit_id":self.outside.pk,"client_uuid":str(uuid.uuid4())}).status_code, 404)

    @override_settings(ENABLE_SPECIALIST_WORKSPACES=True)
    def test_pharmacy_dispensing_once_and_cannot_prescribe(self):
        p = Prescription.objects.create(visit=self.visit, drug_name="Synthetic drug")
        other = Prescription.objects.create(visit=self.outside, drug_name="Other drug")
        self.login(self.staff("pharmacist").user)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)
        self.assertContains(self.client.get(f"/staff/workbench/?q={self.patient.patient_code}"), "Synthetic drug")
        self.assertEqual(self.client.post("/staff/workbench/", {"prescription_id":other.pk}).status_code, 404)
        for _ in range(2):
            self.assertEqual(self.client.post("/staff/workbench/", {"prescription_id":p.pk}).status_code, 302)
        self.assertEqual(DispensingRecord.objects.filter(prescription=p).count(), 1)
        self.assertEqual(self.sync("prescription", {"visit_id":self.visit.pk,"drug_name":"Forbidden"}).status_code, 403)
        self.assertEqual(Prescription.objects.count(), 2)

    def test_overdue_credential_denies_already_authenticated_staff(self):
        staff = self.staff("doctor", credential_review_required=True, credential_number="QA-D", credential_authority="QA Board",
             credential_verified_at=timezone.now(), credential_verified_by=self.admin, credential_review_due=timezone.localdate()+timedelta(days=1))
        self.login(staff.user)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 200)
        staff.credential_expires_on = timezone.localdate()-timedelta(days=1)
        staff.save()
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)
        self.assertEqual(self.client.get("/home/").status_code, 403)

    @override_settings(REQUIRE_VERIFIED_CREDENTIALS=True)
    def test_production_policy_denies_legacy_unverified(self):
        self.login(self.staff("doctor").user)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)

    def test_approval_invitation_review_and_suspension(self):
        user = self.User.objects.create_user("new-clinician", email="qa@example.invalid", is_active=False)
        staff = Staff.objects.create(user=user, role="doctor", facility=self.a, credential_number="QA-X", credential_authority="QA Board",
             activation_required=True, approval_pending=True, credential_review_required=True)
        self.login(self.admin)
        approval = reverse("admin_portal:staff_activate", args=[user.pk])
        expired = {"verified":"yes","verification_reference":"QA-1", "expires_on":(timezone.localdate()-timedelta(days=1)).isoformat()}
        self.client.post(approval, expired)
        staff.refresh_from_db()
        self.assertTrue(staff.approval_pending)
        self.client.post(approval, {"verified":"yes","verification_reference":"QA-1"})
        staff.refresh_from_db()
        self.assertFalse(staff.approval_pending)
        self.assertFalse(staff.user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        link = reverse("staff_invitation", args=[user.pk])
        token = invitation_token.make_token(staff.user)
        other_client = Client()
        self.assertEqual(other_client.post(link, {"token":token,"new_password1":self.password,"new_password2":self.password}).status_code, 302)
        self.assertEqual(other_client.post(link, {"token":token}).status_code, 400)
        staff.refresh_from_db()
        self.assertTrue(staff.user.is_active)
        self.assertTrue(staff.email_verified_at)
        self.assertTrue(CredentialReview.objects.filter(staff=staff, decision="approved", reference="QA-1").exists())
        self.client.post(reverse("admin_portal:staff_deactivate", args=[user.pk]), {"reason":"Expired registration confirmed"})
        staff.refresh_from_db()
        self.assertFalse(staff.user.is_active)
        self.assertTrue(staff.suspended_at)
        self.assertTrue(CredentialReview.objects.filter(staff=staff, decision="suspended", reason="Expired registration confirmed").exists())

    @override_settings(ADMIN_MFA_REQUIRED=True)
    def test_administrator_mfa_required_and_jwt_bypasses_denied(self):
        self.login(self.admin)
        self.assertRedirects(self.client.get("/admin-portal/"), "/account/mfa/")
        self.assertEqual(self.client.get("/api/v1/reports/").status_code, 403)
        self.assertRedirects(self.client.get("/admin/"), "/account/mfa/")
        secret = provision(self.admin)
        device = AdministratorMFA.objects.get(user=self.admin)
        self.assertNotIn(secret, device.encrypted_secret)
        code = TOTP(base64.b32decode(secret),6,SHA1(),30).generate(int(timezone.now().timestamp())).decode()
        response = self.client.post("/account/mfa/", {"code":code})
        self.assertRedirects(response, "/admin-portal/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/admin-portal/").status_code, 200)
        # A separate password-only session cannot reuse the same time slot.
        second = Client()
        second.force_login(self.admin)
        self.assertContains(second.post("/account/mfa/", {"code":code}), "Invalid or already used code")
        jwt = Client()
        self.assertIn(jwt.post("/api/v1/token/", {"username":self.admin.username,"password":self.password}, content_type="application/json").status_code,(401,403))
        token = RefreshToken.for_user(self.admin)
        self.assertIn(jwt.get("/api/v1/reports/", HTTP_AUTHORIZATION=f"Bearer {token.access_token}").status_code,(401,403))
        self.assertIn(jwt.post("/api/v1/token/refresh/", {"refresh":str(token)}, content_type="application/json").status_code,(401,403))
        # Rotating secret revokes the earlier MFA session.
        provision(self.admin)
        self.assertRedirects(self.client.get("/admin-portal/"), "/account/mfa/")

    @override_settings(ADMIN_MFA_REQUIRED=True)
    def test_mfa_attempt_limit_persists_across_sessions(self):
        provision(self.admin)
        for i in range(5):
            browser = Client()
            browser.force_login(self.admin)
            browser.post("/account/mfa/", {"code":"invalid"})
        device = AdministratorMFA.objects.get(user=self.admin)
        self.assertEqual(device.failures, 5)
        self.assertGreater(device.locked_until, timezone.now())
        self.login(self.admin)
        self.assertContains(self.client.post("/account/mfa/", {"code":"123456"}), "Too many attempts")

    @override_settings(PASSWORD_RESET_TIMEOUT=1)
    def test_expired_invitation_cannot_activate(self):
        from unittest.mock import patch
        from datetime import datetime
        user = self.User.objects.create_user("invited", email="invited@example.invalid", is_active=False)
        staff = Staff.objects.create(user=user, role="receptionist", facility=self.a, activation_required=True)
        with patch.object(invitation_token, "_now", return_value=datetime(2026, 1, 1)):
            token = invitation_token.make_token(user)
        with patch.object(invitation_token, "_now", return_value=datetime(2026, 1, 1, 0, 0, 2)):
            response = self.client.post(reverse("staff_invitation", args=[user.pk]), {"token":token,"new_password1":self.password,"new_password2":self.password})
        self.assertEqual(response.status_code, 400)
        staff.refresh_from_db()
        self.assertTrue(staff.activation_required)
        self.assertFalse(staff.user.is_active)

    def test_clinical_history_is_complete_and_scoped(self):
        from vaccinations.models import Vaccination
        nurse = self.staff("nurse")
        note = "Synthetic observation " + "full notes " * 30
        self.visit.notes = note
        self.visit.diagnosis = "Synthetic diagnosis " + "full diagnosis " * 10
        self.visit.save()
        hidden = Visit.objects.create(patient=self.patient, facility=self.b,
                                      visit_date=timezone.now(), notes="PRIVATE CLINIC B NOTE")
        Prescription.objects.create(visit=hidden, drug_name="PRIVATE CLINIC B MED")
        Prescription.objects.create(visit=self.visit, drug_name="Synthetic prescription", notes="Prescription instruction")
        Vaccination.objects.create(patient=self.patient, visit=self.visit, vaccine_name="Synthetic vaccine",
                                   date_given=timezone.localdate(), notes="Synthetic vaccination note")
        self.outside.notes = "UNRELATED PATIENT NOTE"; self.outside.save()
        LabResult.objects.create(visit=self.visit, test_name="Synthetic lab", reported_source="Synthetic source")
        for user in (nurse.user, self.staff("doctor").user):
            self.login(user)
            response = self.client.get(f"/patients/{self.patient.pk}/")
            self.assertContains(response, note.strip())
            self.assertContains(response, self.visit.diagnosis.strip())
            for value in ("Synthetic prescription", "Prescription instruction", "Synthetic vaccine",
                          "Synthetic vaccination note", "Synthetic lab", "Synthetic source"):
                self.assertContains(response, value)
            for value in ("PRIVATE CLINIC B NOTE", "PRIVATE CLINIC B MED", "UNRELATED PATIENT NOTE"):
                self.assertNotContains(response, value)
            self.assertContains(response, "/visits/new/?patient_id=")
            self.assertEqual(self.client.get(f"/patients/{self.other.pk}/").status_code, 404)

    @override_settings(ADMIN_MFA_REQUIRED=False, OFFLINE_MANAGED_DEVICES=True)
    def test_admin_read_only_and_no_offline_initialization(self):
        self.login(self.admin)
        for path in ("/home/", f"/patients/{self.patient.pk}/"):
            response = self.client.get(path)
            self.assertContains(response, "Read-only administrator view")
            self.assertNotContains(response, 'href="/patients/new/"')
            self.assertNotContains(response, 'href="/visits/new/')
            self.assertNotContains(response, 'action="/patients/')
            self.assertNotContains(response, "js/offline-sync.js")
            self.assertNotContains(response, "js/read-cache.js")
        for path in ("/patients/new/", f"/visits/new/?patient_id={self.patient.pk}", "/api/v1/offline-lease/"):
            self.assertEqual(self.client.get(path).status_code, 403)

    @override_settings(OFFLINE_MANAGED_DEVICES=True)
    def test_only_approved_clinician_loads_offline_scripts(self):
        from common.models import OfflineDevice
        from common.vault import device_digest
        doctor = self.staff("doctor")
        self.login(doctor.user)
        self.assertNotContains(self.client.get("/home/"), "js/offline-sync.js")
        self.client.cookies["carnet_device"] = "synthetic-device-token"
        device = OfflineDevice.objects.create(user=doctor.user, facility=self.a, label="QA",
                                             token_digest=device_digest("synthetic-device-token"), approved=True)
        self.assertContains(self.client.get("/home/"), "js/offline-sync.js")
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 200)
        device.approved = False; device.save()
        self.assertNotContains(self.client.get("/home/"), "js/offline-sync.js")
        self.assertEqual(self.client.get("/api/v1/offline-lease/").status_code, 403)

    def test_search_alias_respects_scope_and_explicit_q_precedence(self):
        doctor = self.staff("doctor")
        self.login(doctor.user)
        for endpoint in ("/api/v1/patients/", "/api/v1/visits/"):
            canonical = self.client.get(endpoint, {"q": "Synthetic"}).json()
            self.assertEqual(canonical["count"], 1)
            self.assertEqual(self.client.get(endpoint, {"search": "Synthetic"}).json()["results"], canonical["results"])
            self.assertEqual(self.client.get(endpoint, {"search": "Unrelated"}).json()["count"], 0)
            self.assertEqual(self.client.get(endpoint, {"q": "Unrelated", "search": "Synthetic"}).json()["count"], 0)

    @override_settings(ADMIN_MFA_REQUIRED=False, LANGUAGE_COOKIE_SECURE=True, DEBUG=False)
    def test_admin_english_cookie_and_generic_errors(self):
        self.login(self.admin)
        response = self.client.get("/language/fr/?next=/admin-portal/", secure=True)
        self.assertTrue(response.cookies["django_language"]["secure"])
        self.assertEqual(response.cookies["django_language"]["samesite"], "Lax")
        response = self.client.get("/admin-portal/", secure=True)
        self.assertEqual(response.headers["Content-Language"], "en")
        self.assertContains(response, "Dashboard")
        self.assertEqual(self.client.cookies["django_language"].value, "fr")
        response = self.client.get("/admin-portal/not-a-real-page/", secure=True)
        self.assertContains(response, "Page not found", status_code=404)
        response = self.client.get("/not-a-real-page/", secure=True)
        self.assertContains(response, "Page introuvable", status_code=404)
        self.assertIn("Content-Security-Policy-Report-Only", response.headers)
        self.assertNotIn("Content-Security-Policy", response.headers)
        self.assertIn("no-store", response.headers["Cache-Control"])
