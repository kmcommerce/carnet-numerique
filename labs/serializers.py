from rest_framework import serializers

from .models import LabResult


class LabResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabResult
        fields = (
            "id", "visit_id", "test_name", "result_value", "unit",
            "result_date", "notes", "is_test_data", "created_at",
        )
        read_only_fields = ("id", "created_at")
