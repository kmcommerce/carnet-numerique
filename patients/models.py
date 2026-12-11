import secrets
import uuid
from datetime import date

from django.db import models

from common.phone import normalize_phone
from facilities.models import Region


def _generate_patient_code():
    """Return e.g. 'CM-2026-00417'."""
    year = date.today().year
    n = secrets.randbelow(90000) + 10000  # 5 digits, 10000-99999
    return f"CM-{year}-{n}"


class Patient(models.Model):
    """A patient registered in the system."""

    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"
        OTHER = "O", "Other / Not specified"

    class ConsentStatus(models.TextChoices):
        GIVEN = "given", "Given"
        PENDING = "pending", "Pending (patient unable to consent)"
        DECLINED = "declined", "Declined"

    class ConsentReason(models.TextChoices):
        COMA = "coma", "Unconscious / coma"
        MINOR = "minor", "Minor, no guardian present"
        COGNITIVE = "cognitive", "Cognitive impairment"
        EMERGENCY = "emergency", "Emergency / trauma"
        LANGUAGE = "language", "Language barrier / interpreter needed"
        REFUSED = "refused", "Patient declined consent"
        OTHER = "other", "Other"

    # Identity
    patient_code = models.CharField(max_length=20, unique=True, db_index=True, blank=True)
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    national_id = models.CharField(
        max_length=30, blank=True, db_index=True,
        help_text="CNI number, if available. Not enforced unique.",
    )

    # Name
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)

    # Demographics
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=1, choices=Sex.choices, blank=True)
    phone = models.CharField(
        max_length=40, blank=True, db_index=True,
        help_text="Stored canonically as 9 digits (e.g. 677112233). +237 and leading 0 are stripped.",
    )

    # Cameroon-style address
    quartier = models.CharField(max_length=120, blank=True, help_text="Neighborhood or village")
    city = models.CharField(max_length=120, blank=True)
    region = models.CharField(max_length=2, choices=Region.choices, blank=True)
    landmark = models.CharField(max_length=200, blank=True, help_text="e.g. 'près de l'école publique'")
    address_notes = models.TextField(blank=True)

    # Consent — 3-state model
    consent_status = models.CharField(
        max_length=20,
        choices=ConsentStatus.choices,
        default=ConsentStatus.PENDING,
        db_index=True,
        help_text="Given / Pending (unable to consent) / Declined",
    )
    consent_cannot_reason = models.CharField(
        max_length=20,
        choices=ConsentReason.choices,
        blank=True,
        help_text="Required when consent is Pending or Declined.",
    )
    consent_date = models.DateField(null=True, blank=True)

    # Bookkeeping
    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["national_id"]),
            models.Index(fields=["phone"]),
            models.Index(fields=["consent_status"]),
        ]

    def save(self, *args, **kwargs):
        if not self.patient_code:
            for _ in range(10):
                candidate = _generate_patient_code()
                if not Patient.objects.filter(patient_code=candidate).exists():
                    self.patient_code = candidate
                    break
            else:
                raise RuntimeError("Could not generate a unique patient_code after 10 attempts")
        if self.phone:
            self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    # ------------------------------------------------------------------
    # Convenience properties
    # ------------------------------------------------------------------
    @property
    def consent_given(self):
        """Backward-compatible boolean: True if consent status is GIVEN."""
        return self.consent_status == self.ConsentStatus.GIVEN

    @property
    def consent_label(self):
        """Short label for badges."""
        if self.consent_status == self.ConsentStatus.GIVEN:
            return "✓ Consent OK"
        if self.consent_status == self.ConsentStatus.DECLINED:
            return "✕ Declined"
        # pending
        if self.consent_cannot_reason:
            return f"⚠ Pending ({self.get_consent_cannot_reason_display()})"
        return "⚠ Pending"

    @property
    def is_test_label(self):
        """Short label for the test-data badge (empty string if not test)."""
        return "TEST" if self.is_test_data else ""

    def __str__(self):
        return f"{self.patient_code} — {self.last_name} {self.first_name}"
