from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Record of who did what to which patient record."""

    class Action(models.TextChoices):
        VIEW = "view", "View patient record"
        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        DELETE = "delete", "Delete"
        SEARCH = "search", "Search (matched)"
        LOGIN = "login", "Login"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="audit_actions",
    )
    action = models.CharField(max_length=20, choices=Action.choices, db_index=True)
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="audit_entries",
    )
    description = models.CharField(max_length=500, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]
        verbose_name_plural = "Audit logs"

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} — {self.actor or 'anon'} — {self.action}"
