from django.conf import settings
from django.db import models


class OperationReceipt(models.Model):
    client_uuid = models.UUIDField(primary_key=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    scope = models.CharField(max_length=80)
    kind = models.CharField(max_length=24)
    digest = models.CharField(max_length=64)
    target_id = models.PositiveBigIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class OfflineDevice(models.Model):
    """An administrator-approved browser enrollment for one clinician at one facility."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    facility = models.ForeignKey("facilities.Facility", on_delete=models.PROTECT)
    token_digest = models.CharField(max_length=64, editable=False)
    label = models.CharField(max_length=100)
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "facility", "token_digest"],
                                              name="unique_offline_device_enrollment")]
