from rest_framework import serializers

from common.phone import format_phone_for_display

from .models import Facility


class FacilitySerializer(serializers.ModelSerializer):
    region_display = serializers.CharField(source="get_region_display", read_only=True)
    phone_display = serializers.SerializerMethodField()

    class Meta:
        model = Facility
        fields = (
            "id", "name", "code", "phone", "phone_display",
            "quartier", "city", "region", "region_display",
            "landmark", "address_notes",
            "is_test_data", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_phone_display(self, obj):
        return format_phone_for_display(obj.phone)
