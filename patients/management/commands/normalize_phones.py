from django.core.management.base import BaseCommand

from common.phone import normalize_phone
from facilities.models import Facility
from patients.models import Patient


class Command(BaseCommand):
    help = "Normalize all existing phone numbers to canonical form (strip +237 / leading 0)."

    def handle(self, *args, **options):
        n_patients = n_facilities = 0
        for p in Patient.objects.exclude(phone=""):
            canonical = normalize_phone(p.phone)
            if canonical != p.phone:
                p.phone = canonical
                p.save(update_fields=["phone"])
                n_patients += 1
        for f in Facility.objects.exclude(phone=""):
            canonical = normalize_phone(f.phone)
            if canonical != f.phone:
                f.phone = canonical
                f.save(update_fields=["phone"])
                n_facilities += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Normalized {n_patients} patient(s) and {n_facilities} facility(ies)."
            )
        )
