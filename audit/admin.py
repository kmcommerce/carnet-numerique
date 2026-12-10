from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "patient", "description")
    list_filter = ("action",)
    search_fields = ("actor__username", "patient__patient_code", "description")
    readonly_fields = ("timestamp",)
    date_hierarchy = "timestamp"

    def has_add_permission(self, request):
        return False  # audit log entries are created by the app, not manually
