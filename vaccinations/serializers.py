from rest_framework import serializers

from .models import Vaccination


class VaccinationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vaccination
        fields = (
            "id", "patient_id", "vaccine_name", "date_given",
            "dose_number", "notes", "is_test_data", "created_at",
        )
        read_only_fields = ("id", "created_at")
