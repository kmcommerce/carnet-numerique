from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "patient", "description", "ip_address")
    list_filter = ("action",)
    search_fields = ("actor__username", "patient__patient_code", "description")
    readonly_fields = (
        "timestamp", "actor", "action", "patient", "description", "ip_address",
    )
    date_hierarchy = "timestamp"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False  # audit log entries are immutable

    def has_delete_permission(self, request, obj=None):
        return False
