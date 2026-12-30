"""
Seed the database with test data: 2 facilities, 10 patients, ~8 visits.

SAFETY:
  - Requires SEED_MODE=true in env. If not set, refuses to run.
  - All records get is_test_data=True. Cleanup: --clean flag.
  - Idempotent: re-running does not duplicate facilities (matched by code)
    or patients (matched by national_id, or by (first_name, last_name) if no CNI).
  - Cleanup deletes all test facilities, test patients, test visits, test
    prescriptions, and any visits on test facilities (regardless of the
    patient's real/test status) — because the facility is going away.

Usage:
  python manage.py seed_test_data
  python manage.py seed_test_data --clean
"""

import random
from datetime import timedelta

from common.seed_guard import require_isolated_database
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from facilities.models import Facility, Region
from patients.models import Patient
from prescriptions.models import Prescription
from visits.models import Visit


FACILITIES = [
    {
        "name": "Hôpital de District de Bastos",
        "code": "HOP-YDE",
        "phone": "222 20 15 30",
        "quartier": "Bastos",
        "city": "Yaoundé",
        "region": Region.CENTRE,
        "landmark": "près de l'ambassade de France",
    },
    {
        "name": "Centre de Santé de Bonamoussadi",
        "code": "CS-DLA",
        "phone": "233 47 88 22",
        "quartier": "Bonamoussadi",
        "city": "Douala",
        "region": Region.LITTORAL,
        "landmark": "en face du marché",
    },
]

PATIENTS = [
    {"first": "Marie", "last": "Ngono", "sex": "F", "dob": "1988-03-12",
     "phone": "677 12 34 56", "cni": "CM-NG-001",
     "quartier": "Bastos", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "facility_code": "HOP-YDE"},
    {"first": "Emmanuel", "last": "Tchouta", "sex": "M", "dob": "1975-08-22",
     "phone": "+237 699 88 77 66", "cni": "",
     "quartier": "Mvog-Mbi", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "facility_code": "HOP-YDE"},
    {"first": "Agnès", "last": "Eto'o", "sex": "F", "dob": "1995-11-04",
     "phone": "0677112233", "cni": "CM-ET-014",
     "quartier": "Biyem-Assi", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": False, "facility_code": "HOP-YDE"},
    {"first": "Charles", "last": "Kamga", "sex": "M", "dob": "1962-01-30",
     "phone": "677334455", "cni": "CM-KA-019",
     "quartier": "Mvan", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "facility_code": "HOP-YDE"},
    {"first": "Fatima", "last": "Bello", "sex": "F", "dob": "2001-06-17",
     "phone": "690112233", "cni": "",
     "quartier": "Nsam", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": False, "facility_code": "HOP-YDE"},
    {"first": "Ibrahim", "last": "Njoya", "sex": "M", "dob": "1980-09-14",
     "phone": "699445566", "cni": "CM-NJ-002",
     "quartier": "Bonamoussadi", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "facility_code": "CS-DLA"},
    {"first": "Sophie", "last": "Ateba", "sex": "F", "dob": "1992-12-01",
     "phone": "+237677778899", "cni": "CM-AT-007",
     "quartier": "Akwa", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "facility_code": "CS-DLA"},
    {"first": "Jean-Pierre", "last": "Fouda", "sex": "M", "dob": "1970-05-08",
     "phone": "655112233", "cni": "",
     "quartier": "Bonapriso", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "facility_code": "CS-DLA"},
    {"first": "Odile", "last": "Ntamack", "sex": "F", "dob": "2003-02-25",
     "phone": "698334455", "cni": "CM-NT-021",
     "quartier": "Deido", "city": "Douala", "region": Region.LITTORAL,
     "consent": False, "facility_code": "CS-DLA"},
    {"first": "Moussa", "last": "Mendy", "sex": "M", "dob": "1999-07-09",
     "phone": "691223344", "cni": "",
     "quartier": "New Bell", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "facility_code": "CS-DLA"},
]

DIAGNOSES = [
    "Paludisme simple",
    "Typhoïde",
    "Hypertension artérielle",
    "Suivi prénatal",
    "Infection respiratoire",
    "Gastro-entérite",
]

PRESCRIPTIONS_BY_DIAGNOSIS = {
    "Paludisme simple": [
        {"drug": "Artemether-Lumefantrine", "dosage": "1 tab 2x/day", "days": 3},
        {"drug": "Paracétamol", "dosage": "500mg 3x/day", "days": 5},
    ],
    "Typhoïde": [
        {"drug": "Ciprofloxacine", "dosage": "500mg 2x/day", "days": 7},
        {"drug": "Paracétamol", "dosage": "500mg 3x/day", "days": 5},
    ],
    "Hypertension artérielle": [
        {"drug": "Amlodipine", "dosage": "5mg 1x/day", "days": 30},
    ],
    "Suivi prénatal": [
        {"drug": "Acide folique", "dosage": "5mg 1x/day", "days": 30},
        {"drug": "Fer", "dosage": "200mg 1x/day", "days": 30},
    ],
    "Infection respiratoire": [
        {"drug": "Amoxicilline", "dosage": "500mg 3x/day", "days": 7},
    ],
    "Gastro-entérite": [
        {"drug": "SRO", "dosage": "1 sachet after each stool", "days": 3},
    ],
}


class Command(BaseCommand):
    help = "Seed test data or clean it up with --clean."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--clean", action="store_true",
                            help="Delete ALL test data instead of seeding.")

    def handle(self, *args, **options):
        require_isolated_database()
        import os
        if os.getenv("SEED_MODE", "").lower() not in ("1", "true", "yes"):
            raise CommandError(
                "SEED_MODE is not enabled. Set SEED_MODE=true in your .env to allow seeding. "
                "This guard prevents accidental seeding of production data."
            )
        if options["clean"]:
            if not options["confirm"]:
                self.stdout.write("Dry run: no records removed. Re-run with --confirm.")
                return
            self._clean()
        else:
            self._seed()
        from patients.models import PatientAccess
        for patient_id, facility_id in Visit.objects.filter(is_test_data=True).values_list("patient_id", "facility_id").distinct():
            PatientAccess.objects.get_or_create(patient_id=patient_id, facility_id=facility_id)

    def _clean(self):
        from django.core.management import call_command
        call_command("cleanup_test_data", confirm=True)

    def _seed(self):
        self.stdout.write("Seeding test data…")
        created = {"facilities": 0, "patients": 0, "visits": 0, "prescriptions": 0}

        with transaction.atomic():
            facilities_by_code = {}
            for f in FACILITIES:
                obj, was_created = Facility.objects.get_or_create(
                    code=f["code"],
                    defaults={
                        "name": f["name"], "phone": f["phone"],
                        "quartier": f["quartier"], "city": f["city"],
                        "region": f["region"], "landmark": f["landmark"],
                        "is_test_data": True,
                    },
                )
                facilities_by_code[f["code"]] = obj
                if was_created:
                    created["facilities"] += 1

            patients = []
            for p in PATIENTS:
                lookup = {"national_id": p["cni"]} if p["cni"] else {
                    "first_name": p["first"], "last_name": p["last"],
                }
                obj, was_created = Patient.objects.get_or_create(
                    **lookup,
                    defaults={
                        "first_name": p["first"], "last_name": p["last"],
                        "sex": p["sex"], "date_of_birth": p["dob"],
                        "phone": p["phone"], "national_id": p["cni"],
                        "quartier": p["quartier"], "city": p["city"],
                        "region": p["region"],
                        "consent_status": "given" if p["consent"] else "pending",
                        "consent_cannot_reason": "" if p["consent"] else "other",
                        "consent_date": timezone.now().date() if p["consent"] else None,
                        "is_test_data": True,
                    },
                )
                patients.append((obj, p["facility_code"]))
                if was_created:
                    created["patients"] += 1

            random.seed(42)
            for patient, facility_code in patients:
                if random.random() > 0.8:
                    continue
                facility = facilities_by_code[facility_code]
                days_ago = random.randint(1, 28)
                visit_date = timezone.now() - timedelta(days=days_ago)
                diagnosis = random.choice(DIAGNOSES)

                existing = Visit.objects.filter(
                    patient=patient,
                    facility=facility,
                    visit_date__date=visit_date.date(),
                ).first()

                if existing:
                    continue

                visit = Visit.objects.create(
                    patient=patient,
                    facility=facility,
                    visit_date=visit_date,
                    diagnosis=diagnosis,
                    notes="Patient seen at consultation.",
                    is_test_data=True,
                )
                created["visits"] += 1

                for rx in PRESCRIPTIONS_BY_DIAGNOSIS.get(diagnosis, []):
                    Prescription.objects.create(
                        visit=visit,
                        drug_name=rx["drug"],
                        dosage=rx["dosage"],
                        duration_days=rx["days"],
                        is_test_data=True,
                    )
                    created["prescriptions"] += 1

        self.stdout.write(self.style.SUCCESS(
            f"Created: {created['facilities']} facilities, {created['patients']} patients, "
            f"{created['visits']} visits, {created['prescriptions']} prescriptions."
        ))
        if sum(created.values()) == 0:
            self.stdout.write("(All records already existed — nothing new created.)")
