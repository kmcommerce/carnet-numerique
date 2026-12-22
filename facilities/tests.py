from django.test import TestCase, override_settings
from django.utils import timezone
from facilities.models import Facility
from facilities.personnel_views import facility_ui_status


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class FacilityStatusTests(TestCase):
    def _fac(self, code, active, approved):
        return Facility.objects.create(
            name=f"F {code}", code=code, is_active=active, approved_at=approved
        )

    def test_status_approved(self):
        f = self._fac("T-APP", True, timezone.now())
        self.assertEqual(facility_ui_status(f), "approved")

    def test_status_pending(self):
        f = self._fac("T-PEN", False, None)
        self.assertEqual(facility_ui_status(f), "pending")

    def test_status_blocked(self):
        f = self._fac("T-BLK", False, timezone.now())
        self.assertEqual(facility_ui_status(f), "blocked")

    def test_personnel_login_pending_rejected(self):
        f = self._fac("T-P2", False, None)
        self.client.cookies["django_language"] = "en"
        r = self.client.post("/staff/personnel/", {
            "facility": f.id, "email": "x@y.z", "password": "bad"
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Pending approval")

    def test_personnel_login_blocked_rejected(self):
        f = self._fac("T-B2", False, timezone.now())
        self.client.cookies["django_language"] = "en"
        r = self.client.post("/staff/personnel/", {
            "facility": f.id, "email": "x@y.z", "password": "bad"
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Facility blocked")
