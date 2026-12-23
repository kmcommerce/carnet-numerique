import secrets
import uuid
from datetime import date

from django.db import models
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone
import uuid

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

    # Data sharing consent (separate from medical consent — for anonymized research)
    data_sharing_consent = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Patient opted in to anonymized data sharing for public health research.",
    )
    data_sharing_consent_date = models.DateField(null=True, blank=True)
    data_sharing_consent_by = models.ForeignKey(
        "auth.User",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="patients_consented_data_sharing",
    )

    # Bookkeeping
    client_uuid = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        db_index=True,
        help_text="Client-generated UUID for offline idempotent sync.",
    )
    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Portal authentication (nullable — only set when patient signs up)
    portal_password_hash = models.CharField(max_length=128, blank=True, help_text="Hashed password for patient portal")
    portal_otp_hash = models.CharField(max_length=128, blank=True, help_text="Hashed OTP for verification")
    portal_otp_expires_at = models.DateTimeField(null=True, blank=True, help_text="Expiration time for OTP")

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
    # ============ PORTAL AUTH METHODS ============
    def set_portal_password(self, raw_password):
        self.portal_password_hash = make_password(raw_password)
        self.save(update_fields=["portal_password_hash"])

    def check_portal_password(self, raw_password):
        return check_password(raw_password, self.portal_password_hash)

    def generate_otp(self):
        """Generate a 6-digit OTP, save its hash, and return the plaintext OTP."""
        import secrets
        plain_otp = f"{secrets.randbelow(900000) + 100000}"
        self.portal_otp_hash = make_password(plain_otp)
        self.portal_otp_expires_at = timezone.now() + timezone.timedelta(minutes=10)
        self.save(update_fields=["portal_otp_hash", "portal_otp_expires_at"])
        return plain_otp

    def verify_otp(self, plain_otp):
        """Check if the OTP is valid and not expired."""
        if not self.portal_otp_hash or not self.portal_otp_expires_at:
            return False
        if timezone.now() > self.portal_otp_expires_at:
            return False
        return check_password(plain_otp, self.portal_otp_hash)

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

    @property
    def phone_display(self):
        """Pretty-printed phone (e.g., 677 12 34 56)."""
        from common.phone import format_phone_for_display
        return format_phone_for_display(self.phone)

    def __str__(self):
        return f"{self.patient_code} — {self.last_name} {self.first_name}"
