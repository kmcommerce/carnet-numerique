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
