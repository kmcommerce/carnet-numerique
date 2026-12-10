from django import forms
from django.utils import timezone

from .models import Patient


class PatientForm(forms.ModelForm):
    """Registration form for a new patient."""

    class Meta:
        model = Patient
        fields = (
            "first_name", "last_name", "date_of_birth", "sex", "phone",
            "national_id",
            "quartier", "city", "region", "landmark", "address_notes",
            "consent_given",
        )
        widgets = {
            "first_name": forms.TextInput(attrs={"autofocus": True, "placeholder": "Jean"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Dupont"}),
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "sex": forms.RadioSelect(),
            "phone": forms.TextInput(attrs={"placeholder": "677 11 22 33"}),
            "national_id": forms.TextInput(attrs={"placeholder": "CNI number (optional)"}),
            "quartier": forms.TextInput(attrs={"placeholder": "Neighborhood or village"}),
            "city": forms.TextInput(attrs={"placeholder": "City / town"}),
            "landmark": forms.TextInput(attrs={"placeholder": "e.g. 'près de l'école publique'"}),
            "address_notes": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_consent_given(self):
        value = self.cleaned_data.get("consent_given")
        if not value:
            raise forms.ValidationError("Patient consent is required before registration.")
        return value

    def save(self, commit=True):
        patient = super().save(commit=False)
        if patient.consent_given and not patient.consent_date:
            patient.consent_date = timezone.now().date()
        if commit:
            patient.save()
        return patient
