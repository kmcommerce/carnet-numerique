from django import forms
from django.utils import timezone

from .models import Patient
from common.i18n import tr_choice
from common.phone import normalize_phone


class PatientForm(forms.ModelForm):
    """Registration form for a new patient."""

    class Meta:
        model = Patient
        fields = (
            "first_name", "last_name", "date_of_birth", "sex", "phone",
            "national_id",
            "quartier", "city", "region", "landmark", "address_notes",
            "consent_status", "consent_cannot_reason",
            "data_sharing_consent",
        )
        widgets = {
            "data_sharing_consent": forms.CheckboxInput(),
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

    def __init__(self, *args, request_user=None, **kwargs):
        self._request_user = request_user
        super().__init__(*args, **kwargs)
        self.fields["date_of_birth"].widget.attrs["max"] = timezone.localdate().isoformat()
        for field_name, group in (
            ("sex", "sex"),
            ("consent_status", "consent_status"),
            ("consent_cannot_reason", "consent_reason"),
            ("region", "region"),
        ):
            field = self.fields.get(field_name)
            if field is None:
                continue
            choices = list(field.choices)
            field.choices = [
                (value, label if value == "" else tr_choice(group, value, label))
                for value, label in choices
            ]

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if not phone:
            return ""
        canonical = normalize_phone(phone) or phone
        qs = Patient.objects.filter(phone=canonical)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(
                "A patient with this phone number already exists."
            )
        return canonical

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("consent_status")
        reason = cleaned.get("consent_cannot_reason")

        if status == Patient.ConsentStatus.GIVEN:
            cleaned["consent_cannot_reason"] = ""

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
            patient.consent_date = timezone.localdate()

        # Data sharing consent tracking
        if patient.data_sharing_consent and not patient.data_sharing_consent_date:
            patient.data_sharing_consent_date = timezone.localdate()
            if self._request_user and self._request_user.is_authenticated:
                patient.data_sharing_consent_by = self._request_user

        if commit:
            patient.save()
        return patient
