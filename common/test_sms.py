"""Offline tests: no network requests, real recipients or billable messages."""
import json
import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from common.sms import (
    GSM7_ASCII, SMS_TIMEOUT_SECONDS, _NoRedirect, normalize_sms_phone,
    provider_configured, send_sms, staging_sms_configured,
)
from common.translations import SMS_TRANSLATIONS

PHONE = "600000001"
OTP_MESSAGE = "Carnet Numerique: your verification code is 123456. Valid 10 minutes."
ENV = {
    "CARNET_ENV": "production", "SMS_ENABLED": "True", "SMS_PROVIDER": "avlytext",
    "AVLYTEXT_API_KEY": "mock-api-key-not-real", "SMS_SENDER_ID": "CARNET",
}


class SmsAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, ENV, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        opener_patch = patch("common.sms.build_opener")
        self.opener = opener_patch.start()
        self.addCleanup(opener_patch.stop)
        self.open = self.opener.return_value.open
        self.open.return_value.__enter__.return_value.status = 201

    def test_normalize_mobile_formats(self):
        for value in (PHONE, "600 00 00 01", "+237600000001",
                      "237600000001", "00237600000001", "0600000001",
                      "+237 (600) 00-00-01"):
            with self.subTest(value=value):
                self.assertEqual(normalize_sms_phone(value), "+237" + PHONE)

    def test_reject_non_cameroon_and_malformed_numbers(self):
        for value in ("", None, "+33600000001", "+237200000001", "60000001",
                      "6000000010", "600a000001", "600000001,600000002",
                      "++237600000001", "６０００００００１"):
            with self.subTest(value=value):
                self.assertFalse(send_sms(value, OTP_MESSAGE))
        self.open.assert_not_called()

    def test_exact_post_payload_headers_and_timeout(self):
        self.assertTrue(send_sms(PHONE, OTP_MESSAGE))
        request = self.open.call_args.args[0]
        url = urlsplit(request.full_url)
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "api.avlytext.com", "/v1/sms"))
        self.assertEqual(parse_qs(url.query), {"api_key": [ENV["AVLYTEXT_API_KEY"]]})
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data), {
            "sender": "CARNET", "recipient": "+237" + PHONE, "text": OTP_MESSAGE,
        })
        self.assertEqual(self.open.call_args.kwargs["timeout"], SMS_TIMEOUT_SECONDS)
        self.assertIsInstance(self.opener.call_args.args[0], _NoRedirect)
        self.assertEqual(self.open.call_count, 1)

    def test_all_existing_bilingual_otp_templates_are_single_segment(self):
        for templates in SMS_TRANSLATIONS.values():
            for template in templates.values():
                message = template % {"code": "123456"}
                self.assertLess(len(message), 160)
                self.assertTrue(set(message) <= GSM7_ASCII)
                self.assertTrue(send_sms(PHONE, message))
        self.assertTrue(send_sms(PHONE, "Carnet Numerique: your password reset code is 123456. Valid 10 minutes."))

    def test_no_free_text_medical_or_non_gsm_messages(self):
        for message in ("Patient diagnosis", "a" * 160, OTP_MESSAGE + " HIV",
                        OTP_MESSAGE + " é", OTP_MESSAGE + " ^", "", None,
                        OTP_MESSAGE.replace("123456", "12345")):
            self.assertFalse(send_sms(PHONE, message))
        self.open.assert_not_called()

    def test_disabled_seed_dev_or_test_never_calls_provider(self):
        for values in ({"SMS_ENABLED": "False"}, {"SEED_MODE": "True"},
                       {"CARNET_ENV": "development"}, {"CARNET_ENV": "test"}):
            with patch.dict(os.environ, values):
                self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
        self.open.assert_not_called()

    def test_configuration_missing_invalid_or_unknown(self):
        for values in ({"AVLYTEXT_API_KEY": ""}, {"AVLYTEXT_API_KEY": "REPLACE_LOCALLY_WITH_ROTATED_KEY"},
                       {"AVLYTEXT_API_KEY": "key with spaces"}, {"SMS_SENDER_ID": ""},
                       {"SMS_SENDER_ID": "bad sender"}, {"SMS_SENDER_ID": "TOOLONGSENDER"},
                       {"SMS_PROVIDER": "unknown"}):
            with patch.dict(os.environ, values):
                self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
        self.open.assert_not_called()

    def test_staging_requires_opt_in_allowlist_and_credentials(self):
        with patch.dict(os.environ, {"CARNET_ENV": "staging"}):
            self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
            with patch.dict(os.environ, {"STAGING_SMS_TEST_ENABLED": "True",
                                        "STAGING_SMS_ALLOWED_PHONES": "+237600000001"}):
                self.assertTrue(staging_sms_configured())
                self.assertFalse(send_sms("600000002", OTP_MESSAGE))
                self.assertTrue(send_sms(PHONE, OTP_MESSAGE))
                with patch.dict(os.environ, {"STAGING_SMS_ALLOWED_PHONES": "+237600000001,invalid"}):
                    self.assertFalse(staging_sms_configured())
                    self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
                with patch.dict(os.environ, {"AVLYTEXT_API_KEY": ""}):
                    self.assertFalse(staging_sms_configured())
        self.open.assert_called_once()

    def test_http_errors_do_not_retry_or_leak_secrets(self):
        for code in (301, 401, 402, 403, 404, 422, 429, 500, 503):
            self.open.reset_mock()
            self.open.side_effect = HTTPError(
                "https://api.avlytext.com/v1/sms?api_key=" + ENV["AVLYTEXT_API_KEY"],
                code, OTP_MESSAGE, {}, None,
            )
            with self.assertLogs("common.sms", level="WARNING") as logs:
                self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
            self.open.assert_called_once()
            for secret in (ENV["AVLYTEXT_API_KEY"], OTP_MESSAGE, PHONE, "https://"):
                self.assertNotIn(secret, " ".join(logs.output))

    def test_timeout_and_network_error_are_uncertain_and_not_retried(self):
        for error in (TimeoutError(ENV["AVLYTEXT_API_KEY"]), URLError(PHONE)):
            self.open.reset_mock()
            self.open.side_effect = error
            with self.assertLogs("common.sms", level="WARNING") as logs:
                self.assertFalse(send_sms(PHONE, OTP_MESSAGE))
            self.open.assert_called_once()
            self.assertNotIn(ENV["AVLYTEXT_API_KEY"], " ".join(logs.output))
            self.assertNotIn(PHONE, " ".join(logs.output))

    def test_non_success_response_is_not_accepted(self):
        self.open.return_value.__enter__.return_value.status = 302
        self.assertFalse(send_sms(PHONE, OTP_MESSAGE))

    def test_redirect_handler_refuses_redirect(self):
        self.assertIsNone(_NoRedirect().redirect_request(
            MagicMock(), MagicMock(), 307, "", {}, "https://other.example/"
        ))

    def test_twilio_configuration_remains_supported(self):
        with patch.dict(os.environ, {"SMS_PROVIDER": "twilio",
                                     "TWILIO_ACCOUNT_SID": "sid", "TWILIO_AUTH_TOKEN": "token",
                                     "TWILIO_FROM_PHONE": "+10000000000"}):
            self.assertTrue(provider_configured("twilio"))
            with patch.dict("common.sms._PROVIDERS", {"twilio": MagicMock(return_value=True)}) as providers:
                self.assertTrue(send_sms(PHONE, OTP_MESSAGE))
                providers["twilio"].assert_called_once_with("+237" + PHONE, OTP_MESSAGE)
        self.open.assert_not_called()
