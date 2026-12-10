from django.conf import settings
from django.db import models


class Staff(models.Model):
    """Extra profile data on top of Django's built-in User."""

    class Role(models.TextChoices):
        NURSE = "nurse", "Nurse / Receptionist"
        DOCTOR = "doctor", "Doctor"
        ADMIN = "admin", "Facility Admin"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    facility = models.ForeignKey(
        "facilities.Facility",
        on_delete=models.PROTECT,
        related_name="staff_members",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.NURSE)
    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["user__username"]
        verbose_name_plural = "Staff"

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} — {self.get_role_display()} @ {self.facility.code}"
