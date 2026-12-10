from django.contrib import admin

from .models import Prescription


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("drug_name", "visit", "dosage", "duration_days", "is_test_data")
    list_filter = ("is_test_data",)
    search_fields = ("drug_name", "visit__patient__patient_code")
    autocomplete_fields = ("visit",)
