from django.contrib import admin

from .models import Facility


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "region", "phone", "is_test_data", "additional_owner")
    list_filter = ("region", "is_test_data")
    search_fields = ("name", "code", "city", "quartier")
    readonly_fields = ("created_at", "updated_at")
