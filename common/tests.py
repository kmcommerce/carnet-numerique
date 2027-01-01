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
        self.assertContains(r, "How would you like to continue?")

    def test_root_fr_cookie_renders_french(self):
        self.client.cookies["django_language"] = "fr"
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Comment souhaitez-vous continuer ?")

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


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class OfflineShellTests(TestCase):
    def test_healthz(self):
        r = self.client.get("/healthz/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content.decode().strip(), "ok")

    def test_service_worker(self):
        r = self.client.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("application/javascript"))
        self.assertEqual(r["Service-Worker-Allowed"], "/")

    def test_manifest(self):
        r = self.client.get("/manifest.webmanifest")
        self.assertEqual(r.status_code, 200)
        self.assertIn("application/manifest+json", r["Content-Type"])

    def test_offline_page(self):
        r = self.client.get("/offline/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "You are offline")

    def test_shell_assets_not_language_gated(self):
        for path in ("/healthz/", "/sw.js", "/manifest.webmanifest", "/offline/"):
            r = self.client.get(path)
            self.assertNotEqual(r.status_code, 302, path)
