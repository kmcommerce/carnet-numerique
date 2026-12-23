import json

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Staff
from common.translations import UI_TRANSLATIONS
from facilities.models import Facility
from patients.models import Patient


class OfflineTranslationKeysTests(TestCase):
    def test_offline_keys_parity_en_fr(self):
        en = {k for k in UI_TRANSLATIONS["en"] if k.startswith("offline.")}
        fr = {k for k in UI_TRANSLATIONS["fr"] if k.startswith("offline.")}
        self.assertTrue(en, "no offline keys present")
        self.assertEqual(en, fr, f"missing fr: {en - fr}, extra fr: {fr - en}")

    def test_french_offline_values_keep_accents(self):
        joined = " ".join(v for k, v in UI_TRANSLATIONS["fr"].items() if k.startswith("offline."))
        self.assertTrue(any(ch in joined for ch in "àâäéèêëîïôöùûüç"))


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class OfflineReaderI18nRenderTests(TestCase):
    def test_reader_shell_includes_i18n_json_en(self):
        self.client.cookies["django_language"] = "en"
        r = self.client.get("/offline/patient/")
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn('id="carnet-offline-i18n"', body)
        start = body.find('id="carnet-offline-i18n"')
        json_start = body.find(">", start) + 1
        json_end = body.find("</script>", json_start)
        payload = json.loads(body[json_start:json_end])
        self.assertEqual(payload["lang"], "en")
        self.assertIn("offline.reader.title", payload["translations"]["en"])
        self.assertEqual(payload["translations"]["en"]["offline.reader.title"],
                         "Cached patient records")
        self.assertIn("offline.reader.title", payload["translations"]["fr"])
        self.assertEqual(payload["translations"]["fr"]["offline.reader.title"],
                         "Dossiers patients en cache")

    def test_reader_shell_marks_lang_fr(self):
        self.client.cookies["django_language"] = "fr"
        r = self.client.get("/offline/patient/")
        body = r.content.decode()
        self.assertIn('lang="fr"', body)
        start = body.find('id="carnet-offline-i18n"')
        json_start = body.find(">", start) + 1
        json_end = body.find("</script>", json_start)
        payload = json.loads(body[json_start:json_end])
        self.assertEqual(payload["lang"], "fr")

    def test_offline_fallback_page_localized(self):
        self.client.cookies["django_language"] = "fr"
        r = self.client.get("/offline/")
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn("Vous êtes hors ligne", body)
        self.assertIn("Réessayer", body)
        self.assertIn("Voir les dossiers patients en cache", body)

    def test_offline_fallback_page_english(self):
        self.client.cookies["django_language"] = "en"
        r = self.client.get("/offline/")
        body = r.content.decode()
        self.assertIn("You are offline", body)
        self.assertIn("Retry", body)
