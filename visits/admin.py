from django.contrib import admin

from .models import Visit


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("patient", "facility", "staff", "visit_date", "is_test_data")
    list_filter = ("facility", "is_test_data")
    search_fields = ("patient__patient_code", "patient__last_name", "diagnosis")
    autocomplete_fields = ("patient", "facility", "staff")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "visit_date"
