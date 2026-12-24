from django.utils import timezone
from rest_framework import serializers

from common.phone import format_phone_for_display, normalize_phone

from .models import Patient


class PatientSerializer(serializers.ModelSerializer):
    region_display = serializers.CharField(source="get_region_display", read_only=True)
    sex_display = serializers.CharField(source="get_sex_display", read_only=True)
    consent_status_display = serializers.CharField(source="get_consent_status_display", read_only=True)
    consent_cannot_reason_display = serializers.CharField(source="get_consent_cannot_reason_display", read_only=True)
    consent_label = serializers.CharField(read_only=True)
    full_name = serializers.SerializerMethodField()
    phone_display = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = (
            "id", "client_uuid", "patient_code", "qr_token", "national_id",
            "first_name", "last_name", "full_name",
            "date_of_birth", "sex", "sex_display",
            "phone", "phone_display",
            "quartier", "city", "region", "region_display",
            "landmark", "address_notes",
            "consent_status", "consent_status_display",
            "consent_cannot_reason", "consent_cannot_reason_display",
            "consent_label", "consent_date",
            "data_sharing_consent", "data_sharing_consent_date",
            "is_test_data", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "patient_code", "qr_token", "created_at", "updated_at", "is_test_data",
        )

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    def get_phone_display(self, obj):
        return format_phone_for_display(obj.phone)

    def create(self, validated_data):
        consent_given = self.initial_data.get("consent_given")
        if isinstance(consent_given, str):
            consent_given = consent_given.strip().lower() in ("1", "true", "yes", "on")
        if consent_given:
            validated_data["consent_status"] = Patient.ConsentStatus.GIVEN
            validated_data["consent_date"] = timezone.now().date()
            validated_data["consent_cannot_reason"] = ""
        return Patient.objects.create(**validated_data)

    def validate_phone(self, value):
        if value:
            normalized = normalize_phone(value)
            if not normalized:
                raise serializers.ValidationError("Invalid phone number.")
            return normalized
        return ""
