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
            "consent_status", "consent_cannot_reason",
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
            "consent_status": forms.RadioSelect(),
            "consent_cannot_reason": forms.Select(),
        }

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("consent_status")
        reason = cleaned.get("consent_cannot_reason")

        # consent_date must be set when consent is given
        if status == Patient.ConsentStatus.GIVEN:
            cleaned["consent_cannot_reason"] = ""  # clear reason if given

        # consent_cannot_reason is required when pending or declined
        if status in (Patient.ConsentStatus.PENDING, Patient.ConsentStatus.DECLINED):
            if not reason:
                self.add_error(
                    "consent_cannot_reason",
                    "Please select a reason when consent is not given.",
                )

        return cleaned

    def save(self, commit=True):
        patient = super().save(commit=False)
        if patient.consent_status == Patient.ConsentStatus.GIVEN and not patient.consent_date:
            patient.consent_date = timezone.now().date()
        if commit:
            patient.save()
        return patient
