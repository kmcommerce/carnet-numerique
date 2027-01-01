import uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings, Client
from django.utils import timezone

from audit.models import AuditLog
from facilities.models import Facility
from patients.models import Patient
from visits.models import Visit
from prescriptions.models import Prescription
from .models import EvaluationEntry as Entry
from .mefs_forms import SavingsForm, ClinicalForm
from .mefs import summaries

URL = "/admin-portal/mefs/"


@override_settings(CARNET_ENV="test", ADMIN_MFA_REQUIRED=False, SECURE_SSL_REDIRECT=False)
class MEFSTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("mefsadmin", password="test-pass")
        self.evaluator = User.objects.create_user("evaluator", password="test-pass", is_staff=True)
        self.evaluator.user_permissions.add(Permission.objects.get(codename="access_mefs", content_type__app_label="analytics"))
        self.other = User.objects.create_user("ordinary", password="test-pass", is_staff=True)
        self.facility = Facility.objects.create(name="Synthetic clinic", code="MEFS", is_test_data=True, is_active=True, approved_at=timezone.now())
        self.real = Facility.objects.create(name="Real clinic", code="REALMEFS", is_active=True, approved_at=timezone.now())
        self.today = timezone.localdate()
        self.client.force_login(self.admin)

    def post(self, kind="observation", **overrides):
        payload = dict(submission_id=uuid.uuid4(), facility=self.facility.pk,
                       observed_on=self.today, phase="baseline", workflow="registration", seconds=480, successful=1)
        payload.update(overrides)
        return self.client.post(URL + "?kind=" + kind, payload)

    def test_entry_and_dashboard_are_private_and_retry_safe(self):
        key = uuid.uuid4()
        self.assertEqual(self.post(submission_id=key).status_code, 302)
        self.assertEqual(self.post(submission_id=key).status_code, 302)
        self.assertEqual(self.post(submission_id=key, seconds=240).status_code, 409)
        self.assertEqual(Entry.objects.count(), 1)
        self.assertTrue(Entry.objects.first().is_test_data)
        self.assertEqual(AuditLog.objects.filter(description__contains="MEFS entry").count(), 1)
        response = self.client.get(URL)
        self.assertContains(response, "Paper mean")
        self.assertContains(response, "No matching evidence yet.")
        self.assertIn("no-store", response["Cache-Control"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertEqual(self.post().status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_explicit_evaluator_access_not_full_admin(self):
        self.client.logout()
        r = self.client.post("/admin-portal/login/", {"username":"evaluator","password":"test-pass"})
        self.assertRedirects(r, URL, fetch_redirect_response=False)
        self.assertEqual(self.client.get(URL).status_code, 200)
        self.assertEqual(self.client.get("/admin-portal/patients/").status_code, 403)
        self.assertEqual(self.client.get("/admin-portal/staff/").status_code, 403)
        self.assertEqual(self.post().status_code, 302)
        entry = Entry.objects.get()
        self.assertEqual(entry.entered_by, self.evaluator)
        self.assertEqual(self.client.post(URL + str(entry.pk) + "/void/").status_code, 302)
        entry.refresh_from_db()
        self.assertIsNotNone(entry.voided_at)

    @override_settings(ADMIN_MFA_REQUIRED=True)
    def test_evaluator_requires_mfa(self):
        self.client.force_login(self.evaluator)
        self.assertRedirects(self.client.get(URL), "/account/mfa/", fetch_redirect_response=False)

    def test_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        self.assertEqual(c.post(URL, {}).status_code, 403)

    def test_test_real_isolation_and_unknown_input(self):
        self.assertEqual(self.post(facility=self.real.pk).status_code, 200)
        self.assertEqual(Entry.objects.count(), 0)
        self.assertEqual(self.post(patient_name="DoNotStoreThis").status_code, 302)
        self.assertNotIn("patient_name", Entry.objects.get().payload)
        Entry.objects.create(kind="observation", phase="baseline", facility=self.real, is_test_data=False,
                             observed_on=self.today, entered_by=self.admin, payload={"workflow":"registration","seconds":999,"successful":1})
        r = self.client.get(URL + "?export=1")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "REALMEFS")
        self.assertNotContains(r, "DoNotStoreThis")
        self.assertContains(r, "Synthetic")

    def test_observation_metrics_and_invalid_counts(self):
        self.post()
        self.post(phase="digital", seconds=240)
        self.post(phase="digital", seconds=800, successful=0)
        rows = summaries(Entry.objects.all())[0][2]
        self.assertEqual(rows[0], ("New patient registration", 1, 1, 8.0, 8.0, 2, 1, 4.0, 4.0, 4.0, 50.0))
        form = ClinicalForm({"submission_id":uuid.uuid4(),"facility":self.facility.pk,"observed_on":self.today,
                             "phase":"digital","metric":"sync","numerator":11,"denominator":10}, is_test_data=True)
        self.assertFalse(form.is_valid())

    def test_financial_period_requires_matching_totals(self):
        start = self.today - timedelta(days=30)
        for kind, payload in [
            ("expense", {"category":"cloud","cost_type":"fixed","cash":9000,"in_kind":1000,"evidence":"invoice"}),
            ("expense", {"category":"sms","cost_type":"variable","cash":2500,"in_kind":0,"evidence":"statement"}),
            ("expense", {"category":"other","cost_type":"fixed","cash":99999,"in_kind":0,"evidence":"estimate"}),
            ("volume", {"period_start":str(start),"consultations":500,"active_patients":100,"active_facilities":2,
                        "new_facilities":1,"acquisition_cost":500,"earned_revenue":50000,"collected_revenue":40000,"ledger_complete":True}),
        ]:
            self.assertEqual(self.post(kind, facility="", phase="other", **payload).status_code, 302)
        reports = summaries(Entry.objects.all(), start, self.today)
        financial = dict(reports[-2][2])
        self.assertEqual(financial["Cost per consultation"],25)
        self.assertEqual(financial["Operating surplus before tax, setup and expansion"],37500)
        self.assertEqual(summaries(Entry.objects.all(), self.today, self.today)[-2][2], [])

    def test_savings_uses_actual_and_hypothetical_subscription_separately(self):
        data = dict(submission_id=uuid.uuid4(), facility=self.facility.pk, observed_on=self.today, phase="other",
                    baseline_start=self.today-timedelta(days=13), baseline_end=self.today-timedelta(days=7),
                    digital_start=self.today-timedelta(days=6), baseline_consultations=40, digital_consultations=50,
                    baseline_paper=30000,digital_paper=12000,baseline_printing=25000,digital_printing=10000,
                    baseline_overtime=40000,digital_overtime=20000,baseline_storage=15000,digital_storage=5000,
                    baseline_other=0,digital_other=0,additional_digital=5000,actual_subscription=0,
                    proposed_subscription=50000,staff_minutes_saved=4000,staff_hourly_cost=1500,evidence="receipts")
        self.assertTrue(SavingsForm(data,is_test_data=True).is_valid())
        r = self.client.post(URL + "?kind=savings", data)
        self.assertEqual(r.status_code, 302)
        row = summaries(Entry.objects.all())[-1][2][0]
        self.assertEqual(row[7:13], (63000,5000,0,58000,50000,8000))
        self.assertEqual(row[-1], 100000)
        data["digital_start"] = self.today
        self.assertFalse(SavingsForm(data,is_test_data=True).is_valid())

    def test_automatic_counts_only_consented_and_synthetic(self):
        for i, consent in enumerate((True,False)):
            patient = Patient.objects.create(first_name="Test",last_name=str(i),is_test_data=True,
                                             consent_status="given",data_sharing_consent=consent)
            visit = Visit.objects.create(patient=patient,facility=self.facility,visit_date=timezone.now(),is_test_data=True)
            Prescription.objects.create(visit=visit,drug_name="Synthetic",is_test_data=True)
        response = self.client.get(URL, {"facility":self.facility.pk,"start":self.today,"end":self.today})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(dict(response.context["automatic"])["Consented documented visits"], 1)
        self.assertEqual(dict(response.context["automatic"])["Prescription lines"], 1)

    def test_other_evaluator_cannot_void(self):
        self.post()
        entry = Entry.objects.get()
        self.client.force_login(self.evaluator)
        self.assertEqual(self.client.post(URL + str(entry.pk) + "/void/").status_code, 404)

    def test_interview_and_survey_and_clinical_counts(self):
        for kind, fields in (
            ("interview", {"facility":"","phase":"other","facility_size":"small","stage":"after","decision_maker":1,
                           "consultation_fee":1750,"monthly_consultations":500,"max_price":50000,
                           "payment_frequency":"monthly","commitment":"written","internet":"intermittent",
                           "smartphone_access":"some"}),
            ("satisfaction", {"phase":"digital","respondent":"staff","usefulness":5,"ease":4,"continue_using":3}),
            ("clinical", {"phase":"digital","metric":"sync","numerator":9,"denominator":10}),
        ):
            self.assertEqual(self.post(kind, **fields).status_code, 302)
        reports = summaries(Entry.objects.all())
        self.assertEqual(reports[1][2][0][-2:], (1,90))
        self.assertEqual(reports[2][2][0], ("staff","digital",1,5,4,3))
        self.assertEqual([r for r in reports[3][2] if r[1] == 50000][0][2:], (1,1,1))
        self.assertEqual([r for r in reports[3][2] if r[1] == 75000][0][2:], (0,1,1))
        self.assertEqual(self.client.get(URL, {"start":self.today, "end":self.today-timedelta(days=1),"export":"1"}).status_code, 200)
        self.assertNotEqual(self.client.get(URL, {"start":self.today, "end":self.today-timedelta(days=1),"export":"1"})["Content-Type"], "text/csv")
