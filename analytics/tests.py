"""
Sanity tests for the anonymization engine.

These tests create a patient with real PII, anonymize the record,
and assert that none of the PII appears in the output.
"""
from django.test import TestCase
from django.utils import timezone
from datetime import date, datetime, timezone as dt_timezone
from patients.models import Patient
from facilities.models import Facility, Region
from visits.models import Visit
from prescriptions.models import Prescription
from vaccinations.models import Vaccination

from .anonymize import (
    anonymize_patient,
    anonymize_visit,
    anonymize_prescription,
    anonymize_patient_record,
    assert_anonymized,
)


class AnonymizationTests(TestCase):
    def setUp(self):
        self.facility = Facility.objects.create(
            name="Test Clinic",
            code="TEST-ANON",
            region=Region.LITTORAL,
            is_active=True,
            is_test_data=True,
        )
        self.patient = Patient.objects.create(
            first_name="SecretName",
            last_name="HiddenLast",
            phone="677999888",
            national_id="CNI-SECRET-123",
            date_of_birth=date(1985, 6, 15),
            sex="F",
            region=Region.LITTORAL,
            quartier="SecretQuartier",
            city="SecretCity",
            consent_status="given",
            data_sharing_consent=True,
            is_test_data=True,
        )
        self.visit = Visit.objects.create(
            patient=self.patient,
            facility=self.facility,
            visit_date=datetime(2026, 12, 15, 10, tzinfo=dt_timezone.utc),
            diagnosis="Paludisme simple",
            notes="Patient's brother Jean was here",
            is_test_data=True,
        )
        Prescription.objects.create(
            visit=self.visit,
            drug_name="Paracetamol",
            dosage="500mg 3x/day",
            duration_days=5,
            is_test_data=True,
        )

    def test_patient_anonymization_removes_pii(self):
        anon = anonymize_patient(self.patient)
        assert_anonymized(anon)
        self.assertNotIn("SecretName", str(anon))
        self.assertNotIn("HiddenLast", str(anon))
        self.assertNotIn("677999888", str(anon))
        self.assertNotIn("CNI-SECRET-123", str(anon))
        self.assertEqual(anon["sex"], "F")
        self.assertEqual(anon["region"], "LT")
        self.assertIsNotNone(anon["birth_year"])
        self.assertIsNotNone(anon["age"])
        # Born 1985-06-15, so age should be 41 in 2026
        self.assertGreaterEqual(anon["age"], 41)

    def test_visit_anonymization_removes_notes(self):
        anon = anonymize_visit(self.visit)
        assert_anonymized(anon)
        self.assertNotIn("Jean", str(anon))
        self.assertEqual(anon["visit_year_month"], "2026-12")
        self.assertEqual(anon["diagnosis"], "Paludisme simple")
        self.assertEqual(anon["facility_code"], "TEST-ANON")

    def test_prescription_anonymization(self):
        p = Prescription.objects.first()
        anon = anonymize_prescription(p)
        assert_anonymized(anon)
        self.assertEqual(anon["drug_name"], "Paracetamol")

    def test_full_record_anonymization(self):
        record = anonymize_patient_record(self.patient)
        assert_anonymized(record)
        self.assertIsNotNone(record)
        self.assertEqual(len(record["visits"]), 1)
        self.assertEqual(len(record["visits"][0]["prescriptions"]), 1)

    def test_no_consent_returns_none(self):
        self.patient.data_sharing_consent = False
        self.patient.save()
        record = anonymize_patient_record(self.patient)
        self.assertIsNone(record)
