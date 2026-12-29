import uuid
from django.conf import settings
from common.clinical_dates import validate_completed_datetime
from django.db import models


class Visit(models.Model):
    """One encounter: a patient sees a staff member at a facility."""

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="visits",
    )
    facility = models.ForeignKey(
        "facilities.Facility",
        on_delete=models.PROTECT,
        related_name="visits",
    )
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="visits_recorded",
        null=True, blank=True,
    )
    visit_date = models.DateTimeField(db_index=True, validators=[validate_completed_datetime])
    notes = models.TextField(blank=True)
    diagnosis = models.TextField(blank=True)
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

    class Meta:
        ordering = ["-visit_date"]
        indexes = [
            models.Index(fields=["patient", "-visit_date"]),
            models.Index(fields=["facility", "-visit_date"]),
        ]

    def __str__(self):
        return f"{self.patient.patient_code} @ {self.facility.code} on {self.visit_date:%Y-%m-%d}"
