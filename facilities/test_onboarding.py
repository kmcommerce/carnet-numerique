from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from django.urls import reverse

from accounts.models import Staff, UserProfile
from facilities.models import Facility
from patients.models import Patient, PatientAccess


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class OnboardingTests(TestCase):
    password = "Synthetic!Ridge82Blue"

    def setUp(self):
        self.user_model = get_user_model()
        self.client.cookies["django_language"] = "en"

    def register_owner(self):
        with override_settings(CARNET_ENV="staging"):
            response = self.client.post(reverse("staff_owner"), {
                "full_name": "QA Facility Owner", "email": "owner@example.invalid",
                "password": self.password, "facility_name": "Fictional QA Clinic",
                "city": "Yaoundé", "region": "CE",
            })
        self.assertRedirects(response, reverse("owner_dashboard"))
        owner = Staff.objects.get(user__username="owner@example.invalid")
        self.assertTrue(owner.facility.is_test_data)
        self.assertTrue(owner.user.user_profile.test_mode)
        return owner

    def add_staff(self):
        response = self.client.post(reverse("owner_personnel_new"), {
            "full_name": "QA Clinical Nurse", "email": "nurse@example.invalid",
            "password": self.password, "role": "nurse",
        })
        self.assertRedirects(response, reverse("owner_dashboard"))
        return Staff.objects.get(user__username="nurse@example.invalid")

    def test_language_gate_and_three_direct_routes(self):
        fresh = Client()
        self.assertRedirects(fresh.get("/"), "/language/?next=%2F")
        response = fresh.get("/language/")
        self.assertContains(response, "English")
        self.assertContains(response, "Français")
        fresh.get("/language/fr/?next=/")
        response = fresh.get("/")
        self.assertContains(response, "Je suis patient")
        self.assertContains(response, "Je suis propriétaire")
        self.assertContains(response, "Je fais partie du personnel")
        for path in ("/patient/", "/staff/owner/login/", "/staff/personnel/"):
            self.assertContains(response, f'href="{path}"')
        self.assertContains(response, 'lang="fr"')
        fresh.get("/language/en/?next=/")
        self.assertContains(fresh.get("/"), "I am a facility owner")

    def test_pending_owner_can_relogin_and_submit_staff_but_not_treat_patients(self):
        owner = self.register_owner()
        self.assertFalse(owner.facility.is_active)
        self.client.logout()
        self.client.cookies["django_language"] = "en"
        response = self.client.post(reverse("owner_login"), {
            "email": owner.user.username, "password": self.password,
        })
        self.assertRedirects(response, reverse("owner_dashboard"))
        staff = self.add_staff()
        self.assertTrue(staff.approval_pending)
        self.assertFalse(staff.user.is_active)
        self.assertTrue(staff.is_test_data)
        self.assertTrue(staff.user.user_profile.test_mode)
        self.assertContains(self.client.get(reverse("owner_dashboard")), "Awaiting staff approval")
        self.assertEqual(self.client.get("/home/").status_code, 403)
        self.client.post(reverse("owner_personnel_toggle", args=[staff.pk]))
        staff.user.refresh_from_db()
        self.assertFalse(staff.user.is_active)
        self.assertEqual(self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id])).status_code, 403)

    def test_facility_and_individual_approval_required(self):
        owner = self.register_owner()
        staff = self.add_staff()
        self.client.logout()
        self.client.cookies["django_language"] = "en"
        admin = self.user_model.objects.create_superuser("platform-qa", password=self.password)
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("admin_portal:staff_list")), staff.user.username)
        self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id]))
        staff.refresh_from_db()
        self.assertTrue(staff.approval_pending)
        self.assertFalse(staff.user.is_active)
        self.client.post(reverse("admin_portal:facility_approve", args=[owner.facility_id]))
        staff.refresh_from_db()
        self.assertTrue(staff.approval_pending)
        self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id]))
        staff.refresh_from_db()
        self.assertFalse(staff.approval_pending)
        self.assertTrue(staff.user.is_active)
        self.assertFalse(staff.user.is_staff)
        self.client.logout()
        self.client.cookies["django_language"] = "en"
        response = self.client.post(reverse("staff_personnel"), {
            "facility": owner.facility_id, "email": staff.user.username, "password": self.password,
        })
        self.assertRedirects(response, reverse("home"))
        response = self.client.get("/home/")
        self.assertContains(response, "Welcome back, QA Clinical Nurse")
        self.assertNotContains(response, "Madame Chafeh")
        self.client.cookies["django_language"] = "fr"
        self.assertContains(self.client.get("/home/"), "Bon retour, QA Clinical Nurse")

    def test_pending_flag_blocks_clinical_api_even_if_user_is_manually_activated(self):
        owner = self.register_owner()
        staff = self.add_staff()
        owner.facility.is_active = True
        owner.facility.approved_at = timezone.now()
        owner.facility.save()
        staff.user.is_active = True
        staff.user.save()
        self.client.force_login(staff.user)
        self.assertEqual(self.client.get("/home/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)

    def test_owner_cannot_manage_another_facility_or_create_privileged_staff(self):
        self.register_owner()
        other = Facility.objects.create(name="Other", code="OTHER")
        user = self.user_model.objects.create_user("other-nurse", password=self.password)
        staff = Staff.objects.create(user=user, facility=other, role="nurse", full_name="Other nurse")
        self.client.post(reverse("owner_personnel_toggle", args=[staff.pk]))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        response = self.client.post(reverse("owner_personnel_new"), {
            "full_name":"Bad role", "email":"bad@example.invalid",
            "password":self.password, "role":"owner",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.user_model.objects.filter(username="bad@example.invalid").exists())

    def test_dashboard_only_shows_authorized_patients_and_accurate_counts(self):
        facility = Facility.objects.create(name="QA Clinic", code="QA-APP", is_active=True, approved_at=timezone.now())
        user = self.user_model.objects.create_user("clinical", password=self.password)
        Staff.objects.create(user=user, facility=facility, role="doctor", full_name="Actual Doctor")
        for i in range(12):
            patient = Patient.objects.create(first_name=f"Test{i}", last_name="Authorized", consent_status="pending")
            PatientAccess.objects.create(patient=patient, facility=facility)
        Patient.objects.create(first_name="Hidden", last_name="OtherFacility", consent_status="given")
        self.client.force_login(user)
        response = self.client.get("/home/")
        self.assertContains(response, "Welcome back, Actual Doctor")
        self.assertNotContains(response, "OtherFacility")
        self.assertEqual(response.context["patient_count"], 12)
        self.assertEqual(response.context["pending_count"], 12)
        self.assertEqual(len(response.context["recent_patients"]), 10)
        response = self.client.get("/home/?q=Authorized")
        self.assertContains(response, "Authorized")
        self.assertContains(response, 'action="/home/"')
        response = self.client.get("/home/?consent=pending")
        self.assertEqual(response.context["result_count"], 12)
        self.assertNotContains(response, "OtherFacility")

    def test_owner_can_add_facility_and_staff_before_either_is_approved(self):
        owner = self.register_owner()
        response = self.client.get(reverse("owner_dashboard"))
        self.assertContains(response, "Add facility")
        self.assertContains(response, "Add personnel")
        response = self.client.get(reverse("owner_facility_new"))
        self.assertNotContains(response, 'name="password"')
        payload = {"facility_name": "Fictional Clinic Two", "city": "Douala",
                   "region": "LT", "is_active": "true", "approved_by": str(owner.user_id)}
        response = self.client.post(reverse("owner_facility_new"), payload)
        second = Facility.objects.get(name="Fictional Clinic Two")
        url = reverse("owner_dashboard") + f"?facility={second.pk}"
        self.assertRedirects(response, url)
        self.assertEqual(second.additional_owner, owner.user)
        self.assertTrue(second.is_test_data)
        self.assertFalse(second.is_active)
        self.assertIsNone(second.approved_at)
        self.assertIsNone(second.approved_by)
        self.assertContains(self.client.get(url), "Fictional QA Clinic")
        # A repeated registration request is not a second facility.
        self.assertContains(self.client.post(reverse("owner_facility_new"), payload),
                            "already submitted")
        self.assertEqual(Facility.objects.filter(name="Fictional Clinic Two").count(), 1)
        staff_url = reverse("owner_personnel_new") + f"?facility={second.pk}"
        self.assertContains(self.client.get(staff_url), second.name)
        response = self.client.post(staff_url, {
            "full_name": "Second Clinic Doctor", "email": "second@example.invalid",
            "password": self.password, "role": "doctor", "is_active": "true",
            "approval_pending": "false",
        })
        self.assertRedirects(response, url)
        staff = Staff.objects.get(user__username="second@example.invalid")
        self.assertEqual(staff.facility, second)
        self.assertTrue(staff.approval_pending)
        self.assertFalse(staff.user.is_active)
        self.assertNotContains(self.client.get(reverse("owner_dashboard")), "Second Clinic Doctor")
        self.assertContains(self.client.get(url), "Second Clinic Doctor")
        self.client.post(reverse("owner_personnel_toggle", args=[staff.pk]))
        staff.refresh_from_db()
        self.assertTrue(staff.approval_pending)
        self.assertFalse(staff.user.is_active)

        self.client.force_login(self.user_model.objects.create_superuser("admin-second", password=self.password))
        self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id]))
        staff.refresh_from_db()
        self.assertTrue(staff.approval_pending)
        self.client.post(reverse("admin_portal:facility_approve", args=[second.pk]))
        staff.refresh_from_db()
        owner.facility.refresh_from_db()
        self.assertFalse(owner.facility.is_active)
        self.assertTrue(staff.approval_pending)
        self.client.post(reverse("admin_portal:staff_activate", args=[staff.user_id]))
        staff.refresh_from_db()
        self.assertFalse(staff.approval_pending)
        self.assertTrue(staff.user.is_active)

        # The owner can suspend, but reactivation is a new approval request.
        self.client.force_login(owner.user)
        self.client.post(reverse("owner_personnel_toggle", args=[staff.pk]))
        staff.refresh_from_db()
        self.assertFalse(staff.user.is_active)
        self.client.post(reverse("owner_personnel_toggle", args=[staff.pk]))
        staff.refresh_from_db()
        self.assertFalse(staff.user.is_active)
        self.assertTrue(staff.approval_pending)

    def test_unrelated_facility_and_manager_cannot_use_add_facility_permissions(self):
        self.register_owner()
        outside = Facility.objects.create(name="Unrelated", code="OUTSIDE", is_active=True,
                                          approved_at=timezone.now(), is_test_data=True)
        self.assertEqual(self.client.get(reverse("owner_dashboard") + f"?facility={outside.pk}").status_code, 404)
        url = reverse("owner_personnel_new") + f"?facility={outside.pk}"
        response = self.client.post(url, {"full_name":"Unauthorized", "email":"unauth@example.invalid",
                                          "password":self.password, "role":"doctor"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.user_model.objects.filter(username="unauth@example.invalid").exists())
        manager = self.user_model.objects.create_user("manager-new", password=self.password)
        UserProfile.objects.create(user=manager, test_mode=True)
        Staff.objects.create(user=manager, facility=outside, role="manager", is_test_data=True)
        self.client.force_login(manager)
        self.assertNotContains(self.client.get(reverse("owner_dashboard")), "Add facility")
        self.assertEqual(self.client.post(reverse("owner_facility_new"),
            {"facility_name":"Manager facility"}).status_code, 403)

    def test_suspended_additional_facility_cannot_be_managed(self):
        owner = self.register_owner()
        other = Facility.objects.create(name="Suspended", code="SUSPENDED", is_test_data=True,
                                        additional_owner=owner.user, approved_at=timezone.now(), is_active=False)
        self.assertEqual(self.client.get(reverse("owner_dashboard") + f"?facility={other.pk}").status_code, 404)
        self.assertEqual(self.client.get(reverse("owner_personnel_new") + f"?facility={other.pk}").status_code, 404)
