from django.contrib import admin

from .models import Prescription


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("drug_name", "visit", "dosage", "duration_days", "is_test_data")
    list_filter = ("is_test_data",)
    search_fields = ("drug_name", "visit__patient__patient_code")
    autocomplete_fields = ("visit",)
