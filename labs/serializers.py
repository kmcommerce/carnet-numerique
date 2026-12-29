from common.clinical_dates import validate_completed_datetime
from rest_framework import serializers

from .models import LabResult


class LabResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabResult
        fields = (
            "id", "visit_id", "test_name", "result_value", "unit",
            "result_date", "notes", "reported_source", "is_test_data", "created_at",
        )
        read_only_fields = ("id", "created_at")


class LabResultWriteSerializer(serializers.Serializer):
    test_name = serializers.CharField(max_length=200)
    result_value = serializers.CharField(max_length=200, allow_blank=True, default="")
    unit = serializers.CharField(max_length=40, allow_blank=True, default="")
    result_date = serializers.DateTimeField(required=False, allow_null=True, validators=[validate_completed_datetime])
    notes = serializers.CharField(allow_blank=True, default="")
    reported_source = serializers.CharField(max_length=200, allow_blank=True, default="")
