from django.contrib import admin
from .models import OfflineDevice


@admin.register(OfflineDevice)
class OfflineDeviceAdmin(admin.ModelAdmin):
    list_display = ("label", "user", "facility", "approved", "created_at")
    list_filter = ("approved", "facility")
    readonly_fields = ("user", "facility", "label", "created_at")
    fields = ("user", "facility", "label", "approved", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        # Revoke rather than deleting an enrollment with a possibly outstanding queue.
        return False
