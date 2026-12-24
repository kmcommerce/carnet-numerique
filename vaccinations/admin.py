from django.contrib import admin

from .models import Vaccination


@admin.register(Vaccination)
class VaccinationAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("vaccine_name", "patient", "date_given", "dose_number", "is_test_data")
    list_filter = ("is_test_data",)
    search_fields = ("vaccine_name", "patient__patient_code")
    autocomplete_fields = ("patient",)
    date_hierarchy = "date_given"
