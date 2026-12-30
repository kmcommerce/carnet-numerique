from django.contrib import admin

from .models import Staff


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "facility", "role", "approval_pending", "is_test_data")
    list_filter = ("role", "facility", "approval_pending", "is_test_data")
    search_fields = ("full_name", "user__username", "facility__code")
    autocomplete_fields = ("user", "facility")
    readonly_fields = ("created_at", "approval_pending", "credential_review_required", "credential_verified_at", "credential_verified_by", "credential_verification_reference")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
