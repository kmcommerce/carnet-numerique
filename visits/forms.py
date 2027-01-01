from common.clinical_dates import max_completed_datetime
from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from facilities.models import Facility
from labs.models import LabResult
from prescriptions.models import Prescription
from vaccinations.models import Vaccination

from .models import Visit


class VisitForm(forms.ModelForm):
    class Meta:
        model = Visit
        fields = ("facility", "visit_date", "notes", "diagnosis")
        widgets = {
            "facility": forms.Select(),
            "visit_date": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Patient reports…"}),
            "diagnosis": forms.Textarea(attrs={"rows": 2, "placeholder": "e.g. 'Suspected malaria'"}),
        }

    def __init__(self, *args, request_user=None, **kwargs):
        self._request_user = request_user
        super().__init__(*args, **kwargs)
        self.fields["visit_date"].widget.attrs["max"] = max_completed_datetime()
        if not self.instance.pk and not self.initial.get("visit_date"):
            now = timezone.localtime(timezone.now())
            self.initial["visit_date"] = now.strftime("%Y-%m-%dT%H:%M")

        qs = Facility.objects.filter(is_active=True).order_by("name")
        if request_user and request_user.is_authenticated:
            from accounts.models import Staff
            staff = Staff.objects.filter(user=request_user).select_related("facility").first()
            if staff and staff.facility:
                qs = qs.filter(pk=staff.facility.pk)
                if not self.instance.pk and not self.initial.get("facility"):
                    self.initial["facility"] = staff.facility.pk
        self.fields["facility"].queryset = qs

        if not self.instance.pk and not self.initial.get("facility"):
            first = qs.first()
            if first:
                self.initial["facility"] = first.pk

    def clean_facility(self):
        facility = self.cleaned_data.get("facility")
        if facility and not facility.is_active:
            raise forms.ValidationError(
                "This facility is not yet approved for visit recording. "
                "Please contact the administrator."
            )
        return facility


class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ("drug_name", "dosage", "duration_days", "notes")
        widgets = {
            "drug_name": forms.TextInput(attrs={"placeholder": "e.g. 'Paracetamol'"}),
            "dosage": forms.TextInput(attrs={"placeholder": "e.g. '500mg 3x/day'"}),
            "duration_days": forms.NumberInput(attrs={"min": 1, "placeholder": "days"}),
            "notes": forms.TextInput(attrs={"placeholder": "optional"}),
        }

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("drug_name"):
            return cleaned
        return cleaned


PrescriptionFormSet = inlineformset_factory(
    Visit,
    Prescription,
    form=PrescriptionForm,
    extra=2,
    can_delete=False,
    min_num=0,
    validate_min=False,
)


class LabResultForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["result_date"].widget.attrs["max"] = max_completed_datetime()

    class Meta:
        model = LabResult
        fields = ("test_name", "result_value", "unit", "result_date", "reported_source", "notes")
        widgets = {
            "test_name": forms.TextInput(attrs={"placeholder": "e.g. 'Hemoglobin'"}),
            "result_value": forms.TextInput(attrs={"placeholder": "e.g. '12.5'"}),
            "unit": forms.TextInput(attrs={"placeholder": "e.g. 'g/dL'"}),
            "result_date": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "notes": forms.TextInput(attrs={"placeholder": "optional"}),
        }


class VaccinationForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date_given"].widget.attrs["max"] = timezone.localdate().isoformat()

    class Meta:
        model = Vaccination
        fields = ("vaccine_name", "date_given", "dose_number", "notes")
        widgets = {
            "vaccine_name": forms.TextInput(attrs={"placeholder": "e.g. 'BCG'"}),
            "date_given": forms.DateInput(attrs={"type": "date"}),
            "dose_number": forms.NumberInput(attrs={"min": 1, "placeholder": "dose"}),
            "notes": forms.TextInput(attrs={"placeholder": "optional"}),
        }


LabResultFormSet = inlineformset_factory(
    Visit,
    LabResult,
    form=LabResultForm,
    extra=1,
    can_delete=False,
    min_num=0,
    validate_min=False,
)

VaccinationFormSet = inlineformset_factory(
    Visit,
    Vaccination,
    form=VaccinationForm,
    extra=1,
    can_delete=False,
    min_num=0,
    validate_min=False,
)
