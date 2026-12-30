from django.contrib import admin

from .models import LabResult


@admin.register(LabResult)
class LabResultAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("test_name", "visit", "result_value", "unit", "result_date", "is_test_data")
    list_filter = ("is_test_data",)
    search_fields = ("test_name", "visit__patient__patient_code")
    autocomplete_fields = ("visit",)
