"""Shared clinical write authorization."""
from rest_framework.permissions import BasePermission
from accounts.models import Staff


def can_use_clinical_api(user):
    return bool(user and user.is_authenticated and user.is_active and (
        user.is_superuser or Staff.objects.filter(user=user, facility__is_active=True).exists()
    ))


def can_access_visit(user, visit):
    return bool(user and user.is_authenticated and user.is_active
                and visit.facility.is_active and (
                    user.is_superuser or Staff.objects.filter(user=user, facility_id=visit.facility_id).exists()
                ))


class ClinicalStaffPermission(BasePermission):
    message = "An active clinical staff account is required."

    def has_permission(self, request, view):
        return can_use_clinical_api(request.user)
