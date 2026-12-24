from django.conf import settings
from django.db import models


class Staff(models.Model):
    """Extra profile data on top of Django's built-in User."""

    class Role(models.TextChoices):
        OWNER = "owner", "Facility Owner"
        NURSE = "nurse", "Nurse (clinical)"
        DOCTOR = "doctor", "Doctor"
        MANAGER = "manager", "Facility Manager"
        RECEPTIONIST = "receptionist", "Receptionist"
        LAB_TECHNICIAN = "lab_technician", "Laboratory technician"
        PHARMACIST = "pharmacist", "Pharmacist"
        ADVISOR = "advisor", "IT Consultant (test mode)"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    full_name = models.CharField(
        max_length=200,
        help_text="Staff member's full name, as it should appear on records.",
    )
    facility = models.ForeignKey(
        "facilities.Facility",
        on_delete=models.PROTECT,
        related_name="staff_members",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.NURSE)
    is_test_data = models.BooleanField(default=False, db_index=True)
    approval_pending = models.BooleanField(default=False, db_index=True,
        help_text="Owner-submitted personnel must be approved by a platform administrator.")
    credential_number = models.CharField(max_length=120, blank=True)
    credential_authority = models.CharField(max_length=200, blank=True)
    credential_review_required = models.BooleanField(default=False)
    credential_verified_at = models.DateTimeField(null=True, blank=True)
    credential_verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="verified_clinicians")
    credential_verification_reference = models.CharField(max_length=200, blank=True)
    credential_expires_on = models.DateField(null=True, blank=True)
    credential_review_due = models.DateField(null=True, blank=True)
    # All new accounts require staff-controlled activation, including after a reset.
    suspended_at = models.DateTimeField(null=True, blank=True)
    activation_required = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]
        verbose_name_plural = "Staff"
        constraints = [models.UniqueConstraint(
            models.functions.Lower("credential_authority"), models.functions.Lower("credential_number"), "is_test_data",
            condition=models.Q(credential_verified_at__isnull=False, credential_review_due__isnull=False),
            name="unique_current_credential_identity",
        )]

    def save(self, *args, **kwargs):
        if not self.full_name and self.user_id:
            self.full_name = (
                self.user.get_full_name() or self.user.get_username()
            )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} — {self.get_role_display()} @ {self.facility.code}"


class UserProfile(models.Model):
    """Extra profile data on any User — including superusers."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_profile",
    )
    test_mode = models.BooleanField(
        default=False,
        help_text="If True, all actions are marked as test data and shown with a banner.",
    )

    def __str__(self):
        return f"Profile: {self.user.username} — test_mode={self.test_mode}"


class OwnerProfile(models.Model):
    """Management-only identity, independent of any facility or clinical role."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owner_profile")
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=40, blank=True)
    city = models.CharField(max_length=120, blank=True)
    is_test_data = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_owners")
    verification_reference = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def role(self):
        return "owner"

    @property
    def facility_id(self):
        # Previously registered owners retain their existing primary facility.
        return Staff.objects.filter(user=self.user, role=Staff.Role.OWNER).values_list("facility_id", flat=True).first()

    def get_role_display(self):
        return "Facility Owner"


class CredentialReview(models.Model):
    """Append-only review decisions; evidence references, never document contents."""
    staff = models.ForeignKey(Staff, on_delete=models.PROTECT, related_name="credential_reviews")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="credential_decisions")
    decision = models.CharField(max_length=32)
    reason = models.CharField(max_length=500)
    reference = models.CharField(max_length=200, blank=True)
    role = models.CharField(max_length=20)
    credential_number = models.CharField(max_length=120, blank=True)
    credential_authority = models.CharField(max_length=200, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    review_due = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class AdministratorMFA(models.Model):
    """Operator-enrolled TOTP device; secret encrypted at rest."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="administrator_mfa")
    encrypted_secret = models.TextField()
    generation = models.CharField(max_length=64)
    last_counter = models.BigIntegerField(default=-1)
    failures = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
