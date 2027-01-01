import uuid
from common.clinical_dates import validate_completed_datetime
from django.db import models


class LabResult(models.Model):
    """A lab test result attached to a visit."""

    visit = models.ForeignKey(
        "visits.Visit",
        on_delete=models.CASCADE,
        related_name="lab_results",
    )
    test_name = models.CharField(max_length=200)
    result_value = models.CharField(max_length=200, blank=True)
    unit = models.CharField(max_length=40, blank=True)
    result_date = models.DateTimeField(null=True, blank=True, validators=[validate_completed_datetime])
    notes = models.TextField(blank=True)
    reported_source = models.CharField(max_length=200, blank=True, help_text="Source of an existing reported result; not independent laboratory verification.")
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
        return f"{self.test_name}: {self.result_value} {self.unit}".strip()
