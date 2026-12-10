from django.contrib import admin

from .models import Staff


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "facility", "role", "is_test_data")
    list_filter = ("role", "facility", "is_test_data")
    search_fields = ("full_name", "user__username", "facility__code")
    autocomplete_fields = ("user", "facility")
    readonly_fields = ("created_at",)
