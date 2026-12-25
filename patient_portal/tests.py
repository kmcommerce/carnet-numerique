from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils.translation import activate
from django.contrib.auth.hashers import make_password
from patients.models import Patient
from common.translations import SMS_TRANSLATIONS


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class OtpSmsTemplateTests(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(
            first_name="Sms", last_name="Test", phone="699111222",
            consent_status="given",
        )
        self.client.cookies["django_language"] = "en"

    def _assert_sms(self, captured, template_key):
        self.assertEqual(len(captured), 1, f"expected 1 SMS, got {captured}")
        msg = captured[0][0][1]
        self.assertIn("123456", msg)
        self.assertTrue(all(ord(c) < 128 for c in msg), msg)
        self.assertLessEqual(len(msg), 160)
        self.assertEqual(msg, SMS_TRANSLATIONS["en"][template_key] % {"code": "123456"})

    @patch("common.sms.send_sms")
    @patch("patients.models.Patient.generate_otp", return_value="123456")
    def test_signup_sends_signup_sms(self, _otp, mock_sms):
        activate("en")
        self.client.post("/patient/signup/", {
            "phone": "699111222",
            "patient_code": self.patient.patient_code,
            "password": "Pass12345!",
            "password2": "Pass12345!",
        })
        self._assert_sms(mock_sms.call_args_list, "sms_otp_signup")

    @patch("common.sms.send_sms")
    @patch("patients.models.Patient.generate_otp", return_value="123456")
    def test_resend_sends_resend_sms(self, _otp, mock_sms):
        activate("en")
        s = self.client.session
        s["signup_patient_id"] = self.patient.id
        s["signup_challenge"] = "synthetic"
        s.save()
        self.client.post("/patient/resend-otp/")
        self._assert_sms(mock_sms.call_args_list, "sms_otp_resend")

    @patch("common.sms.send_sms")
    @patch("patients.models.Patient.generate_otp", return_value="123456")
    def test_reset_sends_reset_sms(self, _otp, mock_sms):
        activate("en")
        self.patient.portal_password_hash = make_password("Pass12345!")
        self.patient.save(update_fields=["portal_password_hash"])
        self.client.post("/patient/forgot-password/", {"phone": "699111222"})
        self._assert_sms(mock_sms.call_args_list, "sms_otp_reset")
