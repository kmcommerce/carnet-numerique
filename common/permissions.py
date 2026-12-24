"""Default-deny clinical access; registrations and existing care establish scope."""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import BasePermission
from accounts.models import Staff


def test_mode(user):
    return bool(getattr(getattr(user, "user_profile", None), "test_mode", False))


def clinical_staff(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    row = Staff.objects.filter(user=user, approval_pending=False, facility__is_active=True, facility__approved_at__isnull=False,
                               role__in=["nurse", "doctor", "advisor"]).filter(Q(credential_review_required=False) | Q(credential_verified_at__isnull=False, credential_verified_by__isnull=False)).select_related("facility").first()
    if row and row.facility.is_test_data == test_mode(user):
        if row.role != "advisor" or (test_mode(user) and row.is_test_data):
            return row
    return None


def can_use_clinical_api(user):
    return bool(user and user.is_authenticated and user.is_active and
                (user.is_superuser or clinical_staff(user)))


def patient_queryset(user):
    from patients.models import Patient
    qs = Patient.objects.filter(is_test_data=test_mode(user))
    if not can_use_clinical_api(user):
        return qs.none()
    if user.is_superuser:
        return qs
    staff = clinical_staff(user)
    return qs.filter(Q(access_grants__expires_at__isnull=True) |
                     Q(access_grants__expires_at__gt=timezone.now()),
                     access_grants__facility=staff.facility).distinct()


def visit_queryset(user):
    from visits.models import Visit
    qs = Visit.objects.filter(patient__in=patient_queryset(user), is_test_data=test_mode(user))
    if user.is_superuser:
        return qs
    staff = clinical_staff(user)
    if not staff:
        return qs.none()
    from patients.models import PatientAccess
    shared = PatientAccess.objects.filter(facility=staff.facility, share_history=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).values("patient_id")
    return qs.filter(Q(facility=staff.facility) | Q(patient_id__in=shared))


def vaccination_queryset(user):
    from vaccinations.models import Vaccination
    qs = Vaccination.objects.filter(patient__in=patient_queryset(user), is_test_data=test_mode(user))
    return qs if user.is_superuser else qs.filter(visit__in=visit_queryset(user))


def can_access_visit(user, visit):
    if not can_use_clinical_api(user) or not visit.facility.is_active or not visit.facility.approved_at:
        return False
    staff = clinical_staff(user)
    return (user.is_superuser or (staff and staff.facility_id == visit.facility_id)) and visit_queryset(user).filter(pk=visit.pk).exists()


def clinical_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not can_use_clinical_api(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


class ClinicalStaffPermission(BasePermission):
    message = "An active clinical staff account is required."

    def has_permission(self, request, view):
        return can_use_clinical_api(request.user)
