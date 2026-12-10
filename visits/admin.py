from django.contrib import admin

from .models import Visit


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("patient", "facility", "staff", "visit_date", "is_test_data")
    list_filter = ("facility", "is_test_data")
    search_fields = ("patient__patient_code", "patient__last_name", "diagnosis")
    autocomplete_fields = ("patient", "facility", "staff")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "visit_date"
