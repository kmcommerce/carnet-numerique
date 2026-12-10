from django import forms
from django.contrib import admin, messages

from .models import Patient


class PatientAdminForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("consent_status")
        reason = cleaned.get("consent_cannot_reason")

        if status in (Patient.ConsentStatus.PENDING, Patient.ConsentStatus.DECLINED) and not reason:
            raise forms.ValidationError(
                "Please select a reason when consent is Pending or Declined."
            )
        if status == Patient.ConsentStatus.GIVEN:
            cleaned["consent_cannot_reason"] = ""
        return cleaned


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    form = PatientAdminForm

    list_display = (
        "patient_code", "last_name", "first_name",
        "date_of_birth", "sex", "phone", "region",
        "consent_status", "is_test_data",
    )
    list_filter = ("sex", "region", "is_test_data", "consent_status")
    search_fields = ("patient_code", "national_id", "first_name", "last_name", "phone")
    readonly_fields = ("patient_code", "qr_token", "created_at", "updated_at")
    fieldsets = (
        ("Identity", {"fields": ("patient_code", "qr_token", "national_id")}),
        ("Name", {"fields": ("first_name", "last_name")}),
        ("Demographics", {"fields": ("date_of_birth", "sex", "phone")}),
        ("Address", {"fields": ("quartier", "city", "region", "landmark", "address_notes")}),
        ("Consent", {"fields": ("consent_status", "consent_cannot_reason", "consent_date")}),
        ("Bookkeeping", {"fields": ("is_test_data", "created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        if obj.consent_status == Patient.ConsentStatus.GIVEN and not obj.consent_date:
            from datetime import date
            obj.consent_date = date.today()
            messages.info(request, f"Consent date set to {obj.consent_date}.")
        super().save_model(request, obj, form, change)
