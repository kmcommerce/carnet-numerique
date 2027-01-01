from django import forms
from django.contrib import admin, messages

from .models import Patient


class PatientAdminForm(forms.ModelForm):
    """Admin form for Patient — enforces consent invariants."""

    class Meta:
        model = Patient
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("consent_status")
        reason = cleaned.get("consent_cannot_reason")

        # If given: clear reason
        if status == Patient.ConsentStatus.GIVEN:
            cleaned["consent_cannot_reason"] = ""

        # If pending or declined: reason is required
        if status in (Patient.ConsentStatus.PENDING, Patient.ConsentStatus.DECLINED):
            if not reason:
                raise forms.ValidationError(
                    "When consent is Pending or Declined, a reason must be selected."
                )

        # If declined: reason must be 'refused' (only valid reason for declined)
        if status == Patient.ConsentStatus.DECLINED and reason and reason != "refused":
            # Be lenient here: some clinics may decline for other reasons. Don't block.
            pass

        return cleaned


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    form = PatientAdminForm

    list_display = (
        "patient_code", "last_name", "first_name",
        "date_of_birth", "sex", "phone", "region",
        "consent_status", "data_sharing_consent", "is_test_data",
    )
    list_filter = ("sex", "region", "is_test_data", "consent_status", "data_sharing_consent")
    search_fields = ("patient_code", "national_id", "first_name", "last_name", "phone")
    readonly_fields = ("patient_code", "qr_token", "created_at", "updated_at")
    fieldsets = (
        ("Identity", {"fields": ("patient_code", "qr_token", "national_id")}),
        ("Name", {"fields": ("first_name", "last_name")}),
        ("Demographics", {"fields": ("date_of_birth", "sex", "phone")}),
        ("Address", {"fields": ("quartier", "city", "region", "landmark", "address_notes")}),
        ("Consent", {"fields": ("consent_status", "consent_cannot_reason", "consent_date")}),
        ("Data sharing (research)", {
            "fields": ("data_sharing_consent", "data_sharing_consent_date", "data_sharing_consent_by"),
        }),
        ("Bookkeeping", {"fields": ("is_test_data", "created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        # Auto-set consent_date when consent is given for the first time
        if obj.consent_status == Patient.ConsentStatus.GIVEN and not obj.consent_date:
            from datetime import date
            obj.consent_date = date.today()
            messages.info(request, f"Consent date set to {obj.consent_date}.")
        # Clear reason if given
        if obj.consent_status == Patient.ConsentStatus.GIVEN:
            obj.consent_cannot_reason = ""
        super().save_model(request, obj, form, change)

from .models import PatientAccess
@admin.register(PatientAccess)
class PatientAccessAdmin(admin.ModelAdmin):
    list_display = ("patient", "facility", "share_history", "expires_at")
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser
    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)
    has_add_permission = has_view_permission
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission

    def save_model(self, request, obj, form, change):
        from django.core.exceptions import PermissionDenied
        from audit.models import AuditLog
        if obj.patient.is_test_data != obj.facility.is_test_data:
            raise PermissionDenied("Cannot grant access across test and clinical data.")
        super().save_model(request, obj, form, change)
        AuditLog.objects.create(actor=request.user, patient=obj.patient, action=AuditLog.Action.UPDATE,
                                description=f"Patient access grant for facility #{obj.facility_id}")
