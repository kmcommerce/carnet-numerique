from rest_framework import serializers

from .models import Prescription


class PrescriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Prescription
        fields = (
            "id", "visit_id", "drug_name", "dosage", "duration_days",
            "notes", "is_test_data", "created_at",
        )
        read_only_fields = ("id", "created_at")
