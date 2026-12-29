import secrets
import uuid
from datetime import date

from common.clinical_dates import validate_not_future_date
from django.db import models, transaction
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
    date_of_birth = models.DateField(null=True, blank=True, validators=[validate_not_future_date])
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
    consent_date = models.DateField(null=True, blank=True, validators=[validate_not_future_date])

    # Data sharing consent (separate from medical consent — for anonymized research)
    data_sharing_consent = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Patient opted in to anonymized data sharing for public health research.",
    )
    data_sharing_consent_date = models.DateField(null=True, blank=True, validators=[validate_not_future_date])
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

    portal_verified_at = models.DateTimeField(null=True, blank=True)
    portal_otp_challenge = models.UUIDField(null=True, blank=True)
    portal_otp_purpose = models.CharField(max_length=10, blank=True)
    portal_otp_attempts = models.PositiveSmallIntegerField(default=0)
    portal_otp_sent_at = models.DateTimeField(null=True, blank=True)
    portal_pending_password = models.CharField(max_length=128, blank=True)
    portal_otp_window_at = models.DateTimeField(null=True, blank=True)
    portal_otp_window_count = models.PositiveSmallIntegerField(default=0)
    portal_auth_version = models.PositiveIntegerField(default=0)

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

    def generate_otp(self, purpose="signup", password=None, challenge=None):
        """Issue one purpose-bound challenge, with a one-minute resend cooldown."""
        with transaction.atomic():
            row = Patient.objects.select_for_update().get(pk=self.pk)
            now = timezone.now()
            if purpose not in ("signup", "reset") or (purpose == "signup" and row.portal_verified_at):
                return None
            if row.portal_otp_sent_at and now - row.portal_otp_sent_at < timezone.timedelta(seconds=60):
                return None
            if not row.portal_otp_window_at or now - row.portal_otp_window_at >= timezone.timedelta(hours=1):
                row.portal_otp_window_at = now
                row.portal_otp_window_count = 0
            if row.portal_otp_window_count >= 5:
                return None
            row.portal_otp_window_count += 1
            if purpose == "signup" and password is None and (
                    not challenge or str(row.portal_otp_challenge) != str(challenge)):
                return None
            if purpose == "signup" and password is not None:
                row.portal_pending_password = make_password(password)
            if purpose == "signup" and not row.portal_pending_password:
                return None
            plain = f"{secrets.randbelow(900000) + 100000}"
            row.portal_otp_challenge = uuid.uuid4()
            row.portal_otp_hash = make_password(plain)
            row.portal_otp_expires_at = now + timezone.timedelta(minutes=10)
            row.portal_otp_sent_at = now
            row.portal_otp_purpose = purpose
            row.portal_otp_attempts = 0
            row.save(update_fields=["portal_otp_hash", "portal_otp_expires_at", "portal_otp_sent_at",
                                    "portal_otp_purpose", "portal_otp_attempts", "portal_pending_password", "portal_otp_challenge",
                                    "portal_otp_window_at", "portal_otp_window_count"])
            self.portal_otp_challenge = row.portal_otp_challenge
            return plain

    def verify_otp(self, plain_otp, purpose="signup", password=None, challenge=None):
        """Consume exactly once; commit failed guesses and invalidate old credentials."""
        with transaction.atomic():
            row = Patient.objects.select_for_update().get(pk=self.pk)
            if (not row.portal_otp_hash or not row.portal_otp_expires_at
                    or timezone.now() >= row.portal_otp_expires_at
                    or row.portal_otp_purpose != purpose or row.portal_otp_attempts >= 5
                    or (purpose == "signup" and challenge is not None and str(row.portal_otp_challenge) != str(challenge))):
                return False
            row.portal_otp_attempts += 1
            if not check_password(plain_otp, row.portal_otp_hash):
                row.save(update_fields=["portal_otp_attempts"])
                return False
            if purpose == "signup":
                if not row.portal_pending_password or row.portal_verified_at:
                    return False
                row.portal_password_hash = row.portal_pending_password
            elif purpose == "reset" and password:
                row.portal_password_hash = make_password(password)
            else:
                return False
            row.portal_verified_at = timezone.now()
            row.portal_auth_version += 1
            row.portal_pending_password = row.portal_otp_hash = row.portal_otp_purpose = ""
            row.portal_otp_expires_at = None
            row.portal_otp_challenge = None
            row.save(update_fields=["portal_password_hash", "portal_verified_at", "portal_auth_version",
                                    "portal_pending_password", "portal_otp_hash", "portal_otp_purpose",
                                    "portal_otp_expires_at", "portal_otp_attempts", "portal_otp_challenge"])
        self.refresh_from_db()
        return True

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


class PatientAccess(models.Model):
    """Explicit facility care relationship; history sharing is separately authorized."""
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="access_grants")
    facility = models.ForeignKey("facilities.Facility", on_delete=models.PROTECT)
    share_history = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["patient", "facility"], name="unique_patient_facility_access")]
