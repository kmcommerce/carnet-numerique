import uuid

from django.conf import settings
from django.db import models


class EvaluationEntry(models.Model):
    """Non-clinical, structured pilot evidence; never stores patient identifiers."""

    class Kind(models.TextChoices):
        OBSERVATION = "observation", "Time and motion observation"
        CLINICAL = "clinical", "Clinical indicator count"
        SATISFACTION = "satisfaction", "Satisfaction survey"
        INTERVIEW = "interview", "Facility purchasing interview"
        EXPENSE = "expense", "Project expense"
        SAVINGS = "savings", "Facility cash savings assessment"
        VOLUME = "volume", "Project financial period totals"

    class Phase(models.TextChoices):
        BASELINE = "baseline", "Paper baseline"
        DIGITAL = "digital", "Digital pilot"
        OTHER = "other", "Not phase-specific"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    phase = models.CharField(max_length=10, choices=Phase.choices)
    facility = models.ForeignKey("facilities.Facility", null=True, blank=True,
                                 on_delete=models.PROTECT)
    observed_on = models.DateField(db_index=True)
    payload = models.JSONField()
    is_test_data = models.BooleanField(db_index=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="evaluation_entries")
    created_at = models.DateTimeField(auto_now_add=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                 on_delete=models.PROTECT, related_name="voided_evaluation_entries")

    class Meta:
        ordering = ["-observed_on", "-created_at"]
        permissions = [("access_mefs", "Can access platform pilot evaluation only")]
        indexes = [models.Index(fields=["is_test_data", "kind", "observed_on"])]
