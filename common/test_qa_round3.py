"""Regression coverage for independently reported staging defects; synthetic only."""
import uuid
from datetime import datetime, timedelta, timezone as utc
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.utils import timezone, translation
from rest_framework.test import APITestCase

from accounts.models import Staff
from common.clinical_dates import validate_completed_datetime, validate_not_future_date
from facilities.models import Facility
from labs.models import LabResult
from patients.forms import PatientForm
from patients.models import Patient, PatientAccess
from vaccinations.models import Vaccination
from visits.forms import VisitForm, LabResultForm, VaccinationForm
from visits.models import Visit


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0,
                   ADMIN_MFA_REQUIRED=False, OFFLINE_MANAGED_DEVICES=True)
class Round3ClinicalDatesTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="qa3-doctor")
        self.facility = Facility.objects.create(name="QA Clinic", code="QA3", is_active=True, approved_at=timezone.now())
        Staff.objects.create(user=self.user, facility=self.facility, role="doctor")
        self.patient = Patient.objects.create(first_name="Synthetic", last_name="QA3", consent_status="given",
                                              consent_date=timezone.localdate())
        PatientAccess.objects.create(patient=self.patient, facility=self.facility)
        self.visit = Visit.objects.create(patient=self.patient, facility=self.facility, staff=self.user, visit_date=timezone.now())
        self.future = timezone.now() + timedelta(days=365)
        self.future_date = (timezone.localdate() + timedelta(days=365)).isoformat()
        self.registration = {"first_name":"Synthetic", "last_name":"Future QA3", "consent_status":"given",
                             "sex":"F", "date_of_birth":self.future_date}
        self.encounter = {"patient_id":self.patient.pk,"facility_id":self.facility.pk,"visit_date":self.future.isoformat()}
        self.client.force_login(self.user)
        self.client.cookies["django_language"] = "en"

    def sync(self, kind, payload):
        response = self.client.post("/api/v1/sync/", {"items":[{"type":kind,"client_uuid":str(uuid.uuid4()),"payload":payload}]}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["results"][0]
        self.assertEqual(result["status"], "error", result)
        return result["errors"]

    def test_reject_future_dob_web_api_and_offline(self):
        response = self.client.post("/patients/new/", {**self.registration, "client_uuid":str(uuid.uuid4())})
        self.assertContains(response, "This date cannot be in the future.")
        self.assertEqual(Patient.objects.count(), 1)
        response = self.client.post("/api/v1/patients/", {**self.registration,"client_uuid":str(uuid.uuid4())}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("date_of_birth", response.data)
        self.assertIn("date_of_birth", self.sync("patient", self.registration))
        self.assertEqual(Patient.objects.count(), 1)

    def test_future_visit_web_api_and_offline(self):
        post = {"facility": self.facility.pk, "visit_date":timezone.localtime(self.future).strftime("%Y-%m-%dT%H:%M"),
                "client_uuid":str(uuid.uuid4()),"patient_id":self.patient.pk}
        for prefix in ("prescriptions","lab_results","vaccinations"):
            post.update({prefix+"-TOTAL_FORMS":0,prefix+"-INITIAL_FORMS":0})
        response = self.client.post("/visits/new/?patient_id="+str(self.patient.pk), post)
        self.assertContains(response, "A completed clinical event cannot be more than 15 minutes in the future.")
        response = self.client.post("/api/v1/visits/", {**self.encounter,"client_uuid":str(uuid.uuid4())}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("visit_date", response.data)
        self.assertIn("visit_date", self.sync("visit", self.encounter))
        self.assertEqual(Visit.objects.count(), 1)

    def test_future_nested_and_independent_records_are_atomic(self):
        current = {**self.encounter,"visit_date":timezone.now().isoformat()}
        lab = {"test_name":"QA", "result_date":self.future.isoformat()}
        vaccine = {"vaccine_name":"QA", "date_given":self.future_date}
        self.assertIn("lab_results", self.sync("visit", {**current,"lab_results":[lab]}))
        self.assertIn("vaccinations", self.sync("visit", {**current,"vaccinations":[vaccine]}))
        self.assertIn("result_date", self.sync("lab_result", {**lab,"visit_id":self.visit.pk}))
        self.assertIn("date_given", self.sync("vaccination", {**vaccine,"visit_id":self.visit.pk}))
        self.assertEqual(Visit.objects.count(),1)
        self.assertFalse(LabResult.objects.exists())
        self.assertFalse(Vaccination.objects.exists())
        self.assertIn("result_date", LabResultForm(lab).errors)
        self.assertIn("date_given", VaccinationForm(vaccine).errors)

    def test_clock_boundary_and_cameroon_date(self):
        # 23:30 UTC is the next calendar date in Cameroon.
        now = datetime(2026,12,29,23,30,tzinfo=utc.utc)
        with patch("django.utils.timezone.now", return_value=now):
            validate_not_future_date(timezone.localdate())
            validate_completed_datetime(now+timedelta(minutes=15))
            with self.assertRaises(ValidationError):
                validate_not_future_date(timezone.localdate()+timedelta(days=1))
            with self.assertRaises(ValidationError):
                validate_completed_datetime(now+timedelta(minutes=15,seconds=1))
        with translation.override("fr"):
            form = PatientForm(self.registration)
            self.assertIn("Cette date ne peut pas être dans le futur.", form.errors["date_of_birth"])
        self.assertEqual(PatientForm().fields["date_of_birth"].widget.attrs["max"], timezone.localdate().isoformat())
        self.assertIn("max",VisitForm().fields["visit_date"].widget.attrs)
        for field in ("consent_date","data_sharing_consent_date"):
            model = Patient(first_name="QA",last_name="QA",**{field:timezone.localdate()+timedelta(days=1)})
            with self.assertRaises(ValidationError) as error:
                model.clean_fields()
            self.assertIn(field,error.exception.message_dict)

    def test_admin_patients_no_write_links_and_external_css(self):
        admin = get_user_model().objects.create_superuser(username="qa3-admin", password="test-only-password")
        self.client.force_login(admin)
        response = self.client.get("/admin-portal/patients/")
        self.assertContains(response, "admin-list-table")
        self.assertContains(response, "admin-list-filters")
        self.assertNotContains(response, 'href="/patients/new/"')
        self.assertNotContains(response, ">Edit ↗")
        self.assertNotContains(response, 'style="')
        self.assertNotContains(response, "<style>")
        self.assertContains(response, "css/admin.css")
        self.assertEqual(self.client.get("/patients/new/").status_code,403)

    def test_localized_offline_device_and_consent_date(self):
        self.client.cookies["django_language"]="fr"
        response=self.client.get("/offline-device/")
        self.assertContains(response, "Nom de l’appareil")
        self.assertContains(response, "Demander l’approbation")
        self.assertNotContains(response, "Device label")
        self.assertContains(self.client.get(f"/patients/{self.patient.pk}/"), "Consentement enregistré le")
