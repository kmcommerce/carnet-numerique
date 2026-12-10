from rest_framework import serializers

from .models import Patient


class PatientSerializer(serializers.ModelSerializer):
    region_display = serializers.CharField(source="get_region_display", read_only=True)
    sex_display = serializers.CharField(source="get_sex_display", read_only=True)
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = (
            "id", "patient_code", "qr_token", "national_id",
            "first_name", "last_name", "full_name",
            "date_of_birth", "sex", "sex_display", "phone",
            "quartier", "city", "region", "region_display",
            "landmark", "address_notes",
            "consent_given", "consent_date",
            "is_test_data", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "patient_code", "qr_token", "created_at", "updated_at",
        )

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    def validate_phone(self, value):
        # Loose validation: Cameroon mobile numbers may be +237XXXXXXXXX or 6XXXXXXXX
        if value and not any(ch.isdigit() for ch in value):
            raise serializers.ValidationError("Phone must contain digits.")
        return value
