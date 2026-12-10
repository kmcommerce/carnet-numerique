from rest_framework import serializers

from .models import Facility


class FacilitySerializer(serializers.ModelSerializer):
    region_display = serializers.CharField(source="get_region_display", read_only=True)

    class Meta:
        model = Facility
        fields = (
            "id", "name", "code", "phone",
            "quartier", "city", "region", "region_display",
            "landmark", "address_notes",
            "is_test_data", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
