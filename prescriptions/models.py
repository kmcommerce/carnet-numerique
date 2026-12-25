import uuid
from django.db import models


class Prescription(models.Model):
    """One drug line on a visit."""

    visit = models.ForeignKey(
        "visits.Visit",
        on_delete=models.CASCADE,
        related_name="prescriptions",
    )
    drug_name = models.CharField(max_length=200)
    dosage = models.CharField(max_length=100, blank=True, help_text="e.g. '500mg twice a day'")
    duration_days = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    client_uuid = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        db_index=True,
        help_text="Client-generated UUID for offline idempotent sync.",
    )
    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.drug_name} ({self.dosage or 'no dosage'})"


class DispensingRecord(models.Model):
    """One append-only record of completed dispensing; never changes a prescription."""
    prescription = models.OneToOneField(Prescription, on_delete=models.PROTECT, related_name="dispensing")
    actor = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    note = models.CharField(max_length=300, blank=True)
    dispensed_at = models.DateTimeField(auto_now_add=True)
