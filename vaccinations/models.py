import uuid
from common.clinical_dates import validate_not_future_date
from django.db import models


class Vaccination(models.Model):
    """A vaccine given to a patient (not tied to a visit)."""

    visit = models.ForeignKey(
        "visits.Visit",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="vaccinations",
        help_text="Visit during which the vaccine was given (optional).",
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="vaccinations",
    )
    vaccine_name = models.CharField(max_length=200)
    date_given = models.DateField(db_index=True, validators=[validate_not_future_date])
    dose_number = models.PositiveSmallIntegerField(null=True, blank=True)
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
        ordering = ["-date_given"]

    def __str__(self):
        return f"{self.vaccine_name} on {self.date_given}"
