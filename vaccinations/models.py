from django.db import models


class Vaccination(models.Model):
    """A vaccine given to a patient (not tied to a visit)."""

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="vaccinations",
    )
    vaccine_name = models.CharField(max_length=200)
    date_given = models.DateField(db_index=True)
    dose_number = models.PositiveSmallIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date_given"]

    def __str__(self):
        return f"{self.vaccine_name} on {self.date_given}"
