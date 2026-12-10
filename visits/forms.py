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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.initial.get("visit_date"):
            now = timezone.localtime(timezone.now())
            self.initial["visit_date"] = now.strftime("%Y-%m-%dT%H:%M")
        if not self.instance.pk and not self.initial.get("facility"):
            first = Facility.objects.order_by("name").first()
            if first:
                self.initial["facility"] = first.pk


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
