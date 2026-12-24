from django.contrib import admin

from .models import Facility


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "region", "phone", "is_test_data", "additional_owner")
    list_filter = ("region", "is_test_data")
    search_fields = ("name", "code", "city", "quartier")
    readonly_fields = ("created_at", "updated_at", "is_active", "approved_at", "approved_by", "authorization_verified_reference", "additional_owner")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
