from django.test import TestCase, override_settings


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class LanguageGateTests(TestCase):
    def test_root_without_cookie_redirects_to_gate(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/language/", r["Location"])

    def test_root_en_cookie_renders_english(self):
        self.client.cookies["django_language"] = "en"
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Your health record")

    def test_root_fr_cookie_renders_french(self):
        self.client.cookies["django_language"] = "fr"
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Votre dossier de santé")

    def test_language_select_page_renders(self):
        r = self.client.get("/language/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Choisissez votre langue")
        self.assertContains(r, "Choose your language")

    def test_set_language_sets_cookie(self):
        r = self.client.get("/language/fr/?next=/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/")
        self.assertEqual(r.cookies["django_language"].value, "fr")

    def test_admin_portal_not_gated(self):
        r = self.client.get("/admin-portal/login/")
        self.assertNotIn("/language/", r.get("Location", ""))
