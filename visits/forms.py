from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from facilities.models import Facility
from prescriptions.models import Prescription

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
