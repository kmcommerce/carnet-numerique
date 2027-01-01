from django.test import TestCase, override_settings
from django.utils import timezone
from patients.models import Patient
from facilities.models import Facility
from visits.models import Visit
from prescriptions.models import Prescription


@override_settings(SECURE_SSL_REDIRECT=False)
class MedicationRecordTests(TestCase):
    def test_patient_ownership_session_version_language_and_no_cache(self):
        facility = Facility.objects.create(name="Test",code="MED")
        patients = [Patient.objects.create(first_name="Patient",last_name=str(i),
                    portal_verified_at=timezone.now(),is_test_data=True) for i in range(2)]
        visits = [Visit.objects.create(patient=p,facility=facility,visit_date=timezone.now(),is_test_data=True) for p in patients]
        for i, v in enumerate(visits):
            Prescription.objects.create(visit=v,drug_name=f"SyntheticMedication{i}",is_test_data=True)
        Prescription.objects.create(visit=visits[0],drug_name="RealDataMarker",is_test_data=False)
        url = f"/patient/medications/{visits[0].pk}/"
        self.client.cookies["django_language"] = "fr"
        self.assertEqual(self.client.get(url).status_code,302)
        session = self.client.session
        session["patient_id"] = patients[0].pk
        session["patient_auth_version"] = patients[0].portal_auth_version
        session.save()
        result = self.client.get(url)
        self.assertContains(result,"Médicaments enregistrés")
        self.assertContains(result,"SyntheticMedication0")
        self.assertNotContains(result,"RealDataMarker")
        self.assertIn("no-store",result["Cache-Control"])
        self.assertEqual(self.client.get(f"/patient/medications/{visits[1].pk}/").status_code,404)
        self.assertEqual(self.client.post(url).status_code,405)
        self.client.cookies["django_language"] = "en"
        self.assertContains(self.client.get(url),"does not replace a signed, validated prescription")
        self.assertContains(self.client.get("/patient/"),url)
        patients[0].portal_auth_version += 1
        patients[0].save(update_fields=["portal_auth_version"])
        self.assertEqual(self.client.get(url).status_code,302)
