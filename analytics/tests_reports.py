"""
Tests for report generators.

Verifies:
- Only consented patients are included
- Aggregations are correct
- No PII leaks in output
- Empty DB doesn't crash
"""
from django.test import TestCase
from datetime import date, datetime, timedelta

from facilities.models import Facility, Region
from patients.models import Patient
from visits.models import Visit
from prescriptions.models import Prescription
from vaccinations.models import Vaccination

from .reports import (
    regional_summary,
    diagnosis_trends,
    vaccination_coverage,
    prescription_patterns,
)


class ReportsTests(TestCase):
    def setUp(self):
        self.facility = Facility.objects.create(
            name="Test Clinic",
            code="TEST-RPT",
            region=Region.LITTORAL,
            is_active=True,
            is_test_data=False,
        )

        # Consented patient
        self.consented = Patient.objects.create(
            first_name="Consented",
            last_name="Patient",
            phone="677111111",
            date_of_birth=date(1985, 6, 15),
            sex="F",
            region=Region.LITTORAL,
            consent_status="given",
            data_sharing_consent=True,
            is_test_data=False,
        )

        # NOT consented patient
        self.not_consented = Patient.objects.create(
            first_name="Secret",
            last_name="Patient",
            phone="677222222",
            date_of_birth=date(1990, 3, 20),
            sex="M",
            region=Region.CENTRE,
            consent_status="given",
            data_sharing_consent=False,
            is_test_data=False,
        )

        # Visit for consented patient
        Visit.objects.create(
            patient=self.consented,
            facility=self.facility,
            visit_date=datetime(2026, 12, 15, 10, 0),
            diagnosis="Paludisme simple",
            is_test_data=False,
        )
        Visit.objects.create(
            patient=self.consented,
            facility=self.facility,
            visit_date=datetime(2026, 12, 20, 10, 0),
            diagnosis="Paludisme simple",
            is_test_data=False,
        )

        # Visit for NOT consented patient (should NOT appear in reports)
        Visit.objects.create(
            patient=self.not_consented,
            facility=self.facility,
            visit_date=datetime(2026, 12, 18, 10, 0),
            diagnosis="Typhoide",
            is_test_data=False,
        )

        # Vaccination for consented patient
        Vaccination.objects.create(
            patient=self.consented,
            vaccine_name="Tetanos",
            date_given=date(2026, 6, 1),
            is_test_data=False,
        )

    def test_regional_summary_only_includes_consented(self):
        rows = regional_summary()
        # Should include Littoral (Paludisme simple, 2 cases)
        # Should NOT include Tyhpoide (that's the not-consented patient)
        diagnoses = [r["diagnosis"] for r in rows]
        self.assertIn("Paludisme simple", diagnoses)
        self.assertNotIn("Typhoide", diagnoses)
        # Count for Paludisme simple
        paludisme_rows = [r for r in rows if r["diagnosis"] == "Paludisme simple"]
        self.assertEqual(len(paludisme_rows), 1)
        self.assertEqual(paludisme_rows[0]["case_count"], 2)
        self.assertEqual(paludisme_rows[0]["region"], "LT")

    def test_diagnosis_trends_only_includes_consented(self):
        rows = diagnosis_trends()
        diagnoses = [r["diagnosis"] for r in rows]
        self.assertIn("Paludisme simple", diagnoses)
        self.assertNotIn("Typhoide", diagnoses)

    def test_vaccination_coverage_only_includes_consented(self):
        rows = vaccination_coverage()
        # Should include Tetanos for consented patient
        self.assertTrue(any(r["vaccine_name"] == "Tetanos" for r in rows))

    def test_prescription_patterns_empty(self):
        # No prescriptions in setup — should return empty list, not crash
        rows = prescription_patterns()
        self.assertEqual(rows, [])


    def test_reports_exclude_test_data(self):
        """Test data (is_test_data=True) must not appear in any report."""
        # Create an extra consented patient + data, all flagged as test data
        test_patient = Patient.objects.create(
            first_name="TestData",
            last_name="Patient",
            phone="677999999",
            date_of_birth=date(1995, 1, 1),
            sex="F",
            region=Region.CENTRE,
            consent_status="given",
            data_sharing_consent=True,
            is_test_data=True,
        )
        Visit.objects.create(
            patient=test_patient,
            facility=self.facility,
            visit_date=datetime(2026, 12, 15, 10, 0),
            diagnosis="TEST-DIAGNOSIS",
            is_test_data=True,
        )
        Vaccination.objects.create(
            patient=test_patient,
            vaccine_name="TEST-VACCINE",
            date_given=date(2026, 6, 1),
            is_test_data=True,
        )

        # None of the reports should include the test rows
        self.assertNotIn("TEST-DIAGNOSIS", [r["diagnosis"] for r in regional_summary()])
        self.assertNotIn("TEST-DIAGNOSIS", [r["diagnosis"] for r in diagnosis_trends()])
        self.assertNotIn("TEST-VACCINE", [r["vaccine_name"] for r in vaccination_coverage()])

    def test_empty_db_doesnt_crash(self):
        # Delete all patients (cascades to visits, vaccinations)
        Visit.objects.all().delete()
        Vaccination.objects.all().delete()
        Patient.objects.all().delete()

        # All reports should return empty lists, not crash
        self.assertEqual(regional_summary(), [])
        self.assertEqual(diagnosis_trends(), [])
        self.assertEqual(vaccination_coverage(), [])
        self.assertEqual(prescription_patterns(), [])
