"""Exercise patient auth with the actual adapter and a mocked HTTPS provider."""
import json
import os
import re
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from patients.models import Patient
from common.translations import SMS_TRANSLATIONS

ENV = {
    "CARNET_ENV": "staging", "SMS_ENABLED": "True", "SMS_PROVIDER": "avlytext",
    "AVLYTEXT_API_KEY": "mock-key", "SMS_SENDER_ID": "CARNET",
    "STAGING_SMS_TEST_ENABLED": "True", "STAGING_SMS_ALLOWED_PHONES": "+237600000001",
    "SEED_MODE": "False",
}


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class AvlyTextPatientFlowTests(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(first_name="Synthetic", last_name="Patient",
                                              phone="600000001", consent_status="given")
        env = patch.dict(os.environ, ENV)
        env.start()
        self.addCleanup(env.stop)
        opener = patch("common.sms.build_opener")
        self.open = opener.start().return_value.open
        self.addCleanup(opener.stop)
        self.open.return_value.__enter__.return_value.status = 201
        self.client.cookies["django_language"] = "en"

    def sent_message(self):
        payload = json.loads(self.open.call_args.args[0].data)
        self.assertEqual(payload["sender"], "CARNET")
        self.assertEqual(payload["recipient"], "+237600000001")
        return payload["text"]

    @staticmethod
    def code(message):
        return re.search(r"\b[0-9]{6}\b", message).group()

    def test_api_signup_and_verify_using_provider_submission(self):
        response = self.client.post("/api/v1/patients/auth/signup/", {
            "phone": self.patient.phone, "patient_code": self.patient.patient_code,
            "password": "Synthetic123!",
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        otp = self.code(self.sent_message())
        response = self.client.post("/api/v1/patients/auth/verify-otp/", {
            "phone": self.patient.phone, "otp": otp, "challenge": response.json()["challenge"],
        }, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.patient.refresh_from_db()
        self.assertIsNotNone(self.patient.portal_verified_at)
        self.open.assert_called_once()

    def test_api_provider_failure_does_not_activate_patient(self):
        self.open.side_effect = TimeoutError("synthetic test")
        response = self.client.post("/api/v1/patients/auth/signup/", {
            "phone": self.patient.phone, "patient_code": self.patient.patient_code,
            "password": "Synthetic123!",
        }, content_type="application/json")
        self.assertEqual(response.status_code, 503)
        self.patient.refresh_from_db()
        self.assertIsNone(self.patient.portal_verified_at)
        self.open.assert_called_once()

    def test_french_web_signup_resend_and_password_reset(self):
        self.client.cookies["django_language"] = "fr"
        response = self.client.post("/patient/signup/", {
            "phone": self.patient.phone, "patient_code": self.patient.patient_code,
            "password": "Synthetic123!", "password2": "Synthetic123!",
        })
        self.assertRedirects(response, "/patient/verify-otp/", fetch_redirect_response=False)
        msg = self.sent_message()
        self.assertEqual(msg, SMS_TRANSLATIONS["fr"]["sms_otp_signup"] % {"code": self.code(msg)})
        self.client.post("/patient/resend-otp/")
        self.assertEqual(self.open.call_count, 1)  # cooldown
        Patient.objects.filter(pk=self.patient.pk).update(portal_otp_sent_at=timezone.now()-timezone.timedelta(minutes=2))
        self.client.post("/patient/resend-otp/")
        msg = self.sent_message()
        self.assertEqual(msg, SMS_TRANSLATIONS["fr"]["sms_otp_resend"] % {"code": self.code(msg)})
        self.client.post("/patient/verify-otp/", {"otp": self.code(msg)})
        self.patient.refresh_from_db()
        self.assertIsNotNone(self.patient.portal_verified_at)
        Patient.objects.filter(pk=self.patient.pk).update(portal_otp_sent_at=timezone.now()-timezone.timedelta(minutes=2))
        self.client.post("/patient/forgot-password/", {"phone": self.patient.phone})
        msg = self.sent_message()
        self.assertEqual(msg, SMS_TRANSLATIONS["fr"]["sms_otp_reset"] % {"code": self.code(msg)})
        self.assertEqual(self.open.call_count, 3)

    def test_unlisted_patient_cannot_trigger_staging_submission(self):
        with patch.dict(os.environ, {"STAGING_SMS_ALLOWED_PHONES": "+237600000002"}):
            response = self.client.post("/api/v1/patients/auth/signup/", {
                "phone": self.patient.phone, "patient_code": self.patient.patient_code,
                "password": "Synthetic123!",
            }, content_type="application/json")
        self.assertEqual(response.status_code, 503)
        self.open.assert_not_called()

    def test_web_provider_failure_is_french_and_account_stays_unverified(self):
        self.client.cookies["django_language"] = "fr"
        self.open.side_effect = TimeoutError("synthetic test")
        response = self.client.post("/patient/signup/", {
            "phone": self.patient.phone, "patient_code": self.patient.patient_code,
            "password": "Synthetic123!", "password2": "Synthetic123!",
        })
        self.assertContains(response, "Envoi du code de vérification indisponible.")
        self.assertNotContains(response, "Verification delivery unavailable.")
        self.patient.refresh_from_db()
        self.assertIsNone(self.patient.portal_verified_at)
        self.open.assert_called_once()
