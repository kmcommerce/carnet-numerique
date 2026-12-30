from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework import status as http_status
from rest_framework.test import APITestCase
from patients.models import Patient
from patients.forms import PatientForm


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class DuplicatePhoneTests(TestCase):
    def test_duplicate_canonical_phone_rejected(self):
        Patient.objects.create(first_name="A", last_name="B", phone="677112233")
        form = PatientForm(data={
            "first_name": "C", "last_name": "D", "phone": "+237 677 11 22 33",
            "consent_status": "given", "consent_cannot_reason": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_unique_phone_accepted(self):
        Patient.objects.create(first_name="A", last_name="B", phone="677112233")
        form = PatientForm(data={
            "first_name": "C", "last_name": "D", "phone": "699000111",
            "consent_status": "given", "consent_cannot_reason": "",
        })
        self.assertTrue(form.is_valid(), form.errors)


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class ConsentApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="api-tester", password="x", is_staff=True
        )

        from accounts.models import Staff
        from facilities.models import Facility
        from django.utils import timezone
        clinic = Facility.objects.create(name="Test clinic", code="CONSENT", is_active=True, approved_at=timezone.now())
        Staff.objects.create(user=self.user, facility=clinic)

    def test_consent_true_sets_given_and_date(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/patients/", {
            "first_name": "Api", "last_name": "Consent", "phone": "699000111",
            "consent_given": True,
        }, format="json")
        self.assertEqual(r.status_code, http_status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["consent_status"], "given")
        self.assertIsNotNone(r.data["consent_date"])

    def test_consent_false_string_rejected(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/patients/", {
            "first_name": "Api", "last_name": "NoConsent", "phone": "699000222",
            "consent_given": "false",
        }, format="json")
        self.assertEqual(r.status_code, http_status.HTTP_400_BAD_REQUEST)
