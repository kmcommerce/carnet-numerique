from common.clinical_dates import validate_not_future_date
from rest_framework import serializers

from .models import Vaccination


class VaccinationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vaccination
        fields = (
            "id", "patient_id", "visit_id", "vaccine_name", "date_given",
            "dose_number", "notes", "is_test_data", "created_at",
        )
        read_only_fields = ("id", "created_at")


class VaccinationWriteSerializer(serializers.Serializer):
    vaccine_name = serializers.CharField(max_length=200)
    date_given = serializers.DateField(validators=[validate_not_future_date])
    dose_number = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=32767)
    notes = serializers.CharField(allow_blank=True, default="")
