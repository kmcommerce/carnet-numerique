from django.contrib import admin

from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = (
        "patient_code", "last_name", "first_name",
        "date_of_birth", "sex", "phone", "region", "is_test_data",
    )
    list_filter = ("sex", "region", "is_test_data")
    search_fields = ("patient_code", "national_id", "first_name", "last_name", "phone")
    readonly_fields = ("patient_code", "qr_token", "created_at", "updated_at")
    fieldsets = (
        ("Identity", {
            "fields": ("patient_code", "qr_token", "national_id"),
        }),
        ("Name", {
            "fields": ("first_name", "last_name"),
        }),
        ("Demographics", {
            "fields": ("date_of_birth", "sex", "phone"),
        }),
        ("Address", {
            "fields": ("quartier", "city", "region", "landmark", "address_notes"),
        }),
        ("Consent", {
            "fields": ("consent_given", "consent_date"),
        }),
        ("Bookkeeping", {
            "fields": ("is_test_data", "created_at", "updated_at"),
        }),
    )
