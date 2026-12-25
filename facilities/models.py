from django.db import models
from django.conf import settings

from common.phone import normalize_phone


class Region(models.TextChoices):
    """Cameroon's 10 administrative regions."""
    ADAMAWA = "AD", "Adamawa"
    CENTRE = "CE", "Centre"
    EAST = "EA", "East"
    FAR_NORTH = "EN", "Far North"
    LITTORAL = "LT", "Littoral"
    NORTH = "NO", "North"
    NORTH_WEST = "NW", "North-West"
    SOUTH = "SU", "South"
    SOUTH_WEST = "SW", "South-West"
    WEST = "OU", "West"


class Facility(models.Model):
    """A clinic, health center, or hospital."""

    name = models.CharField(max_length=200)
    code = models.CharField(
        max_length=20, unique=True,
        help_text="Short code, e.g. 'CHU-YDE' or 'HC-BAF'",
    )
    phone = models.CharField(max_length=40, blank=True)

    # Cameroon-style address
    quartier = models.CharField(max_length=120, blank=True, help_text="Neighborhood or village")
    city = models.CharField(max_length=120, blank=True)
    region = models.CharField(max_length=2, choices=Region.choices, blank=True)
    landmark = models.CharField(max_length=200, blank=True, help_text="e.g. 'en face de la mairie'")
    address_notes = models.TextField(blank=True)

    is_test_data = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # The original facility is linked through Staff; additional facilities use
    # this separate management relationship, never a clinical staff grant.
    additional_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="additional_owned_facilities",
        help_text="Owner account responsible for an additional facility."
    )

    authorization_reference = models.CharField(max_length=120, blank=True)
    authorization_authority = models.CharField(max_length=200, blank=True)
    authorization_verified_reference = models.CharField(max_length=200, blank=True)

    # Approval system (pilot: facilities must be approved by admin before use)
    is_active = models.BooleanField(
        default=False, db_index=True,
        help_text="Only active facilities can be used to record visits. Set to True after admin approval."
    )
    approved_at = models.DateTimeField(null=True, blank=True, help_text="When the facility was approved by admin")
    approved_by = models.ForeignKey(
        "auth.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_facilities",
        help_text="Admin user who approved this facility"
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Facilities"

    def save(self, *args, **kwargs):
        if self.phone:
            self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"
