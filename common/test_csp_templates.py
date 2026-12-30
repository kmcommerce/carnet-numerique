"""Regression guard for application-owned HTML; Django/DRF vendor templates are separate."""
import re
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings


class ExecutableMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.violations = []
        self.assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name, value in attrs.items():
            if name == "style" or name.startswith("on"):
                self.violations.append((tag, name))
            if name in ("src", "href", "action", "formaction") and (value or "").strip().lower().startswith("javascript:"):
                self.violations.append((tag, name))
        if tag == "style":
            self.violations.append((tag, "inline"))
        if tag == "script" and not attrs.get("src") and attrs.get("type") != "application/json":
            self.violations.append((tag, "inline"))
        if tag == "script" and attrs.get("src"):
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.assets.append(attrs.get("href", ""))


@override_settings(SECURE_SSL_REDIRECT=False)
class CSPTemplateTests(TestCase):
    def test_project_templates_have_no_inline_executable_markup(self):
        root = Path(settings.BASE_DIR)
        roots = [root / "templates", *[p / "templates" for p in root.iterdir()
                                      if p.is_dir() and (p / "templates").is_dir()]]
        for directory in roots:
            for path in directory.rglob("*.html"):
                source = path.read_text(encoding="utf-8")
                with self.subTest(template=str(path.relative_to(root))):
                    # Django tags can contain quoted strings; check source as well
                    # as rendered HTML to catch conditional or unvisited branches.
                    self.assertIsNone(re.search(r"<style\b|<script\b(?![^>]*\bsrc\s*=)|\s(?:style|on[a-z]+)\s*=",source,re.I))
                    for asset in re.findall(r"{%\s*static\s+['\"]([^'\"]+)['\"]\s*%}", source):
                        self.assertIsNotNone(finders.find(asset), asset)

    def test_public_and_offline_html_matches_report_only_policy(self):
        for language in ("en","fr"):
            self.client.cookies["django_language"] = language
            for url in ("/","/language/","/about/","/contact/","/staff/",
                        "/staff/personnel/","/staff/owner/","/admin-portal/login/",
                        "/patient/login/","/patient/signup/","/patient/forgot-password/",
                        "/offline/","/offline/patient/"):
                with self.subTest(language=language,path=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    policy = response["Content-Security-Policy-Report-Only"]
                    self.assertIn("script-src 'self'",policy)
                    self.assertNotIn("'unsafe-inline'",policy)
                    self.assertNotIn("Content-Security-Policy",response)
                    parser = ExecutableMarkup()
                    parser.feed(response.content.decode())
                    self.assertEqual(parser.violations, [])
                    if url.startswith("/offline/"):
                        self.assertEqual(response["X-Carnet-Offline-Shell"],"generic")
                        for asset in parser.assets:
                            self.assertTrue(asset.startswith("/static/"),asset)
                            self.assertIsNotNone(finders.find(asset.removeprefix("/static/").split("?")[0]))

    @override_settings(ADMIN_MFA_REQUIRED=False, OFFLINE_MANAGED_DEVICES=True)
    def test_authenticated_pages_and_generic_shell_are_clean(self):
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from accounts.models import Staff, UserProfile
        from facilities.models import Facility
        from patients.models import Patient, PatientAccess

        users = get_user_model()
        doctor = users.objects.create_user(username="csp-doctor")
        admin = users.objects.create_superuser(username="csp-admin", password="synthetic-only")
        UserProfile.objects.create(user=doctor,test_mode=True)
        UserProfile.objects.create(user=admin,test_mode=True)
        facility = Facility.objects.create(name="CSP fictional",code="CSP-QA", approved_at=timezone.now(),
                                           is_active=True, is_test_data=True)
        Staff.objects.create(user=doctor,facility=facility,role="doctor",is_test_data=True)
        patient = Patient.objects.create(first_name="CSPPatientMarker",last_name="Synthetic",is_test_data=True)
        PatientAccess.objects.create(patient=patient,facility=facility)
        for user,paths in [
            (doctor, ["/home/","/patients/new/",f"/patients/{patient.id}/",
                      f"/patients/{patient.id}/card/",f"/visits/new/?patient_id={patient.id}","/offline-device/"]),
            (admin, ["/admin-portal/","/admin-portal/patients/",f"/admin-portal/patients/{patient.id}/",
                     "/admin-portal/staff/","/admin-portal/facilities/","/admin-portal/reports/",
                     "/admin-portal/staff/import/","/admin-portal/facilities/create/"]),
        ]:
            self.client.force_login(user)
            for language in ("fr","en"):
                self.client.cookies["django_language"]=language
                for url in paths:
                    with self.subTest(role=user.username,language=language,path=url):
                        response=self.client.get(url)
                        self.assertEqual(response.status_code,200)
                        parser=ExecutableMarkup()
                        parser.feed(response.content.decode())
                        self.assertEqual(parser.violations, [])
                        for asset in parser.assets:
                            self.assertTrue(asset.startswith("/static/"),asset)
                            self.assertIsNotNone(finders.find(asset.removeprefix("/static/").split("?")[0]))
                for generic in ("/offline/","/offline/patient/"):
                    response=self.client.get(generic)
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(response["X-Carnet-Offline-Shell"],"generic")
                    self.assertNotContains(response,"CSPPatientMarker")
                    self.assertNotContains(response,user.username)
