"""
Seed demo data for pilot testing.

Creates:
- 3 facilities (2 approved, 1 pending)
- 15 patients (10 consented to data sharing, 5 not)
- 3 staff accounts (one per facility)
- 8 visits with prescriptions
- 6 vaccinations

Idempotent: safe to re-run (uses get_or_create).
Cleanup: use --clean flag.

Usage:
  python manage.py seed_demo_data
  python manage.py seed_demo_data --clean
"""
from datetime import datetime, timedelta

from common.seed_guard import require_isolated_database
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Staff
from facilities.models import Facility, Region
from patients.models import Patient
from prescriptions.models import Prescription
from visits.models import Visit
from vaccinations.models import Vaccination


FACILITIES = [
    {
        "code": "DEMO-YDE",
        "name": "Hôpital de District de Bastos",
        "phone": "222 20 15 30",
        "quartier": "Bastos",
        "city": "Yaoundé",
        "region": Region.CENTRE,
        "landmark": "près de l'ambassade de France",
        "is_active": True,
    },
    {
        "code": "DEMO-DLA",
        "name": "Clinique Bonamoussadi",
        "phone": "233 47 88 22",
        "quartier": "Bonamoussadi",
        "city": "Douala",
        "region": Region.LITTORAL,
        "landmark": "en face du marché",
        "is_active": True,
    },
    {
        "code": "DEMO-BAF",
        "name": "Centre de Santé de Bafoussam",
        "phone": "233 44 11 22",
        "quartier": "Djeleng",
        "city": "Bafoussam",
        "region": Region.WEST,
        "landmark": "près de la mairie",
        "is_active": False,  # Pending — for partner to test approval flow
    },
]


PATIENTS = [
    # Consented + data sharing (10)
    {"first": "Marie", "last": "Ngono", "sex": "F", "dob": "1985-03-12", "phone": "677100001",
     "quartier": "Bastos", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "data_sharing": True},
    {"first": "Emmanuel", "last": "Tchouta", "sex": "M", "dob": "1978-08-22", "phone": "677100002",
     "quartier": "Mvog-Mbi", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "data_sharing": True},
    {"first": "Agnès", "last": "Eto'o", "sex": "F", "dob": "1992-11-04", "phone": "677100003",
     "quartier": "Biyem-Assi", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "data_sharing": True},
    {"first": "Charles", "last": "Kamga", "sex": "M", "dob": "1965-01-30", "phone": "677100004",
     "quartier": "Mvan", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "data_sharing": True},
    {"first": "Fatima", "last": "Bello", "sex": "F", "dob": "1995-06-17", "phone": "677100005",
     "quartier": "Bonamoussadi", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": True},
    {"first": "Ibrahim", "last": "Njoya", "sex": "M", "dob": "1982-09-14", "phone": "677100006",
     "quartier": "Akwa", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": True},
    {"first": "Sophie", "last": "Ateba", "sex": "F", "dob": "1998-12-01", "phone": "677100007",
     "quartier": "Bonapriso", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": True},
    {"first": "Jean-Pierre", "last": "Fouda", "sex": "M", "dob": "1970-05-08", "phone": "677100008",
     "quartier": "Deido", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": True},
    {"first": "Odile", "last": "Ntamack", "sex": "F", "dob": "2000-02-25", "phone": "677100009",
     "quartier": "New Bell", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": True},
    {"first": "Moussa", "last": "Mendy", "sex": "M", "dob": "2002-07-09", "phone": "677100010",
     "quartier": "Djeleng", "city": "Bafoussam", "region": Region.WEST,
     "consent": True, "data_sharing": True},
    # Medical consent yes, data sharing NO (3)
    {"first": "Samuel", "last": "Eto'o", "sex": "M", "dob": "1988-04-15", "phone": "677100011",
     "quartier": "Bastos", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": True, "data_sharing": False},
    {"first": "Marthe", "last": "Biya", "sex": "F", "dob": "1975-09-20", "phone": "677100012",
     "quartier": "Akwa", "city": "Douala", "region": Region.LITTORAL,
     "consent": True, "data_sharing": False},
    {"first": "Jules", "last": "Onana", "sex": "M", "dob": "1990-11-12", "phone": "677100013",
     "quartier": "Djeleng", "city": "Bafoussam", "region": Region.WEST,
     "consent": True, "data_sharing": False},
    # Medical consent pending/declined (2)
    {"first": "Rosalie", "last": "Abega", "sex": "F", "dob": "1993-03-08", "phone": "677100014",
     "quartier": "Biyem-Assi", "city": "Yaoundé", "region": Region.CENTRE,
     "consent": False, "data_sharing": False},
    {"first": "André", "last": "Tchoupo", "sex": "M", "dob": "1972-06-30", "phone": "677100015",
     "quartier": "Bonapriso", "city": "Douala", "region": Region.LITTORAL,
     "consent": False, "data_sharing": False},
]


STAFF = [
    {"username": "demo.nurse.yde", "first_name": "Jeanne", "last_name": "Mbarga",
     "email": "jeanne@demo.cm", "facility_code": "DEMO-YDE", "role": "nurse"},
    {"username": "demo.nurse.dla", "first_name": "Patrice", "last_name": "Ekwalla",
     "email": "patrice@demo.cm", "facility_code": "DEMO-DLA", "role": "nurse"},
    {"username": "demo.doctor.yde", "first_name": "Dr. Marc", "last_name": "Atangana",
     "email": "marc@demo.cm", "facility_code": "DEMO-YDE", "role": "doctor"},
]


VISITS_DATA = [
    # (patient_phone, facility_code, days_ago, diagnosis, notes, prescriptions)
    ("677100001", "DEMO-YDE", 5, "Paludisme simple", "Patient reports fever, headache",
     [("Artemether-Lumefantrine", "1 tab 2x/day", 3), ("Paracétamol", "500mg 3x/day", 5)]),
    ("677100002", "DEMO-YDE", 3, "Paludisme simple", "Confirmed by RDT",
     [("Artemether-Lumefantrine", "1 tab 2x/day", 3)]),
    ("677100004", "DEMO-YDE", 10, "Hypertension artérielle", "BP 160/95, on treatment",
     [("Amlodipine", "5mg 1x/day", 30)]),
    ("677100005", "DEMO-DLA", 8, "Typhoide", "Blood culture positive",
     [("Ciprofloxacine", "500mg 2x/day", 7)]),
    ("677100006", "DEMO-DLA", 15, "Paludisme simple", "Fever, chills",
     [("Artemether-Lumefantrine", "1 tab 2x/day", 3)]),
    ("677100007", "DEMO-DLA", 20, "Suivi prénatal", "2nd trimester, routine checkup",
     [("Acide folique", "5mg 1x/day", 30), ("Fer", "200mg 1x/day", 30)]),
    ("677100009", "DEMO-DLA", 25, "Infection respiratoire", "Dry cough, chest pain",
     [("Amoxicilline", "500mg 3x/day", 7)]),
    ("677100010", "DEMO-YDE", 2, "Typhoide", "Suspected typhoid, blood culture ordered",
     [("Ciprofloxacine", "500mg 2x/day", 7)]),
]

VACCINATIONS_DATA = [
    # (patient_phone, vaccine_name, days_ago, dose_number)
    ("677100001", "Tetanos", 180, 1),
    ("677100001", "Tetanos", 90, 2),
    ("677100005", "Hepatite B", 200, 1),
    ("677100007", "Tetanos", 150, 1),
    ("677100007", "Tetanos", 60, 2),
    ("677100009", "Rougeole", 365, 1),
]


class Command(BaseCommand):
    help = "Seed demo data for pilot testing (facilities, patients, staff, visits, vaccinations)."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--clean", action="store_true",
                            help="Delete all demo data instead of seeding.")

    def handle(self, *args, **options):
        require_isolated_database()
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
        self.stdout.write("Seeding demo data...")
        User = get_user_model()
        created = {"facilities": 0, "patients": 0, "staff": 0, "visits": 0, "prescriptions": 0, "vaccinations": 0}


        from accounts.models import UserProfile
        from django.core.management.base import CommandError
        for spec in STAFF:
            existing = User.objects.filter(username=spec["username"]).first()
            if existing and not Staff.objects.filter(user=existing, is_test_data=True).exists():
                raise CommandError("Existing non-demo account conflicts with seed identity.")
        with transaction.atomic():
            facilities_by_code = {}
            for f in FACILITIES:
                obj, was_created = Facility.objects.get_or_create(
                    code=f["code"],
                    defaults={
                        "name": f["name"],
                        "phone": f["phone"],
                        "quartier": f["quartier"],
                        "city": f["city"],
                        "region": f["region"],
                        "landmark": f["landmark"],
                        "is_active": f["is_active"],
                        "is_test_data": True,
                        "approved_at": timezone.now() if f["is_active"] else None,
                    },
                )
                if not was_created and obj.is_active != f["is_active"]:
                    obj.is_active = f["is_active"]
                    if f["is_active"] and not obj.approved_at:
                        obj.approved_at = timezone.now()
                    obj.save()
                facilities_by_code[f["code"]] = obj
                if was_created:
                    created["facilities"] += 1

            patients_by_phone = {}
            for p in PATIENTS:
                obj, was_created = Patient.objects.get_or_create(
                    phone=p["phone"],
                    defaults={
                        "first_name": p["first"],
                        "last_name": p["last"],
                        "sex": p["sex"],
                        "date_of_birth": p["dob"],
                        "quartier": p["quartier"],
                        "city": p["city"],
                        "region": p["region"],
                        "consent_status": "given" if p["consent"] else "pending",
                        "consent_cannot_reason": "" if p["consent"] else "other",
                        "consent_date": timezone.now().date() if p["consent"] else None,
                        "data_sharing_consent": p["data_sharing"],
                        "data_sharing_consent_date": timezone.now().date() if p["data_sharing"] else None,
                        "is_test_data": True,
                    },
                )
                patients_by_phone[p["phone"]] = obj
                if was_created:
                    created["patients"] += 1

            for s in STAFF:
                user, was_created = User.objects.get_or_create(
                    username=s["username"],
                    defaults={
                        "first_name": s["first_name"],
                        "last_name": s["last_name"],
                        "email": s["email"],
                        "is_staff": True,
                        "is_active": True,
                    },
                )
                if was_created or user.has_usable_password():
                    user.set_unusable_password()
                    user.save()

                facility = facilities_by_code[s["facility_code"]]
                UserProfile.objects.update_or_create(user=user, defaults={"test_mode": True})
                Staff.objects.get_or_create(
                    user=user,
                    defaults={
                        "full_name": f"{s['first_name']} {s['last_name']}",
                        "facility": facility,
                        "role": s["role"],
                        "is_test_data": True,
                    },
                )
                if was_created:
                    created["staff"] += 1

            for phone, fac_code, days_ago, diagnosis, notes, prescriptions in VISITS_DATA:
                patient = patients_by_phone[phone]
                facility = facilities_by_code[fac_code]
                visit_date = timezone.now() - timedelta(days=days_ago)

                visit, was_created = Visit.objects.get_or_create(
                    patient=patient,
                    facility=facility,
                    visit_date__date=visit_date.date(),
                    defaults={
                        "visit_date": visit_date,
                        "diagnosis": diagnosis,
                        "notes": notes,
                        "is_test_data": True,
                    },
                )
                if was_created:
                    created["visits"] += 1
                    for drug_name, dosage, duration in prescriptions:
                        Prescription.objects.create(
                            visit=visit,
                            drug_name=drug_name,
                            dosage=dosage,
                            duration_days=duration,
                            is_test_data=True,
                        )
                        created["prescriptions"] += 1

            for phone, vaccine, days_ago, dose in VACCINATIONS_DATA:
                patient = patients_by_phone[phone]
                date_given = (timezone.now() - timedelta(days=days_ago)).date()
                obj, was_created = Vaccination.objects.get_or_create(
                    patient=patient,
                    vaccine_name=vaccine,
                    date_given=date_given,
                    dose_number=dose,
                    defaults={"is_test_data": True},
                )
                if was_created:
                    created["vaccinations"] += 1

        self.stdout.write(self.style.SUCCESS(
            f"Created: {created['facilities']} facilities, {created['patients']} patients, "
            f"{created['staff']} staff, {created['visits']} visits, "
            f"{created['prescriptions']} prescriptions, {created['vaccinations']} vaccinations"
        ))
        if sum(created.values()) == 0:
            self.stdout.write("(All demo data already existed — nothing new created.)")
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Demo credentials:"))
        self.stdout.write(f"  Staff usernames: {', '.join(s['username'] for s in STAFF)}")
        self.stdout.write("  Staff accounts require individually assigned passwords.")
