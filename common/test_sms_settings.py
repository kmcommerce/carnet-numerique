"""Settings startup fails closed for unsafe live delivery configuration."""
import os
import subprocess
import sys
from unittest import TestCase


class SmsSettingsTests(TestCase):
    def check_settings(self, environment, **overrides):
        values = {
            "CARNET_ENV": environment,
            "DJANGO_DEBUG": "False",
            "DJANGO_SECRET_KEY": "synthetic-test-only-secret-" * 3,
            "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1",
            "POSTGRES_DB": "carnet_demo" if environment == "staging" else "carnet",
            "POSTGRES_USER": "carnet_staging" if environment == "staging" else "carnet",
            "POSTGRES_HOST": "db",
            "POSTGRES_PASSWORD": "synthetic-db-secret",
            "SECURE_SSL_REDIRECT": "True",
            "SECURE_COOKIES": "True",
            "EMAIL_BACKEND": ("django.core.mail.backends.locmem.EmailBackend" if environment == "staging"
                              else "django.core.mail.backends.smtp.EmailBackend"),
            "EMAIL_HOST": "smtp.invalid",
            "SMS_ENABLED": "True",
            "SMS_PROVIDER": "avlytext",
            "SMS_SENDER_ID": "CARNET",
            "AVLYTEXT_API_KEY": "synthetic-not-a-real-key",
            "STAGING_SMS_TEST_ENABLED": "False",
            "STAGING_SMS_ALLOWED_PHONES": "",
        }
        values.update(overrides)
        env = {**os.environ, **values}
        return subprocess.run(
            [sys.executable, "-c", "import config.settings; print('PASS')"],
            env=env, capture_output=True, text=True, timeout=20,
        )

    def test_production_accepts_avlytext_and_rejects_missing_key(self):
        self.assertEqual(self.check_settings("production").returncode, 0)
        failed = self.check_settings("production", AVLYTEXT_API_KEY="")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Production requires a configured SMS provider", failed.stderr)

    def test_staging_default_disabled(self):
        self.assertEqual(self.check_settings("staging", SMS_ENABLED="False", AVLYTEXT_API_KEY="").returncode, 0)

    def test_staging_cannot_enable_without_explicit_allowlist(self):
        self.assertNotEqual(self.check_settings("staging").returncode, 0)
        self.assertNotEqual(self.check_settings("staging", STAGING_SMS_TEST_ENABLED="True").returncode, 0)
        self.assertNotEqual(self.check_settings("staging", STAGING_SMS_TEST_ENABLED="True",
                                               STAGING_SMS_ALLOWED_PHONES="invalid").returncode, 0)

    def test_staging_allows_only_explicit_test_configuration(self):
        options = {"STAGING_SMS_TEST_ENABLED": "True", "STAGING_SMS_ALLOWED_PHONES": "+237600000001"}
        self.assertEqual(self.check_settings("staging", **options).returncode, 0)
        self.assertNotEqual(self.check_settings("staging", SMS_PROVIDER="twilio", **options).returncode, 0)
        self.assertNotEqual(self.check_settings("staging", AVLYTEXT_API_KEY="", **options).returncode, 0)
