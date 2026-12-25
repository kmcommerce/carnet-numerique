"""Default-deny clinical access; registrations and existing care establish scope."""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import BasePermission
from accounts.models import Staff
from accounts.policy import credentials_current, CLINICIANS, WORKBENCH_ROLES, role_enabled


def test_mode(user):
    return bool(getattr(getattr(user, "user_profile", None), "test_mode", False))


def active_staff(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    row = Staff.objects.filter(user=user, approval_pending=False, activation_required=False, suspended_at__isnull=True,
                               facility__is_active=True, facility__approved_at__isnull=False).select_related("facility").first()
    if row and role_enabled(row.role) and row.facility.is_test_data == row.is_test_data == test_mode(user) and credentials_current(row):
        if row.role != "advisor" or (test_mode(user) and row.is_test_data):
            return row
    return None


def clinical_staff(user):
    row = active_staff(user)
    return row if row and row.role in CLINICIANS + ("advisor",) else None


def role_allows(user, capability):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return False  # Platform oversight is not clinical practice.
    row = active_staff(user)
    if not row:
        return False
    rules = {
        "doctor": {"patient", "visit", "lab_result", "prescription", "vaccination"},
        "nurse": {"patient", "visit", "vaccination"},
        "advisor": {"patient", "visit", "lab_result", "prescription", "vaccination"},
        "receptionist": {"patient"},
        "lab_technician": {"lab_result"},
        "pharmacist": {"dispense"},
    }
    return capability in rules.get(row.role, set())


def registration_queryset(user):
    from patients.models import Patient
    if not role_allows(user, "patient"):
        return Patient.objects.none()
    if user.is_superuser:
        return Patient.objects.filter(is_test_data=test_mode(user))
    staff = active_staff(user)
    return Patient.objects.filter(is_test_data=staff.is_test_data,
        access_grants__facility=staff.facility).filter(
        Q(access_grants__expires_at__isnull=True, access_grants__facility=staff.facility)
        | Q(access_grants__expires_at__gt=timezone.now(), access_grants__facility=staff.facility)).distinct()


def work_visit_queryset(user):
    from visits.models import Visit
    from patients.models import PatientAccess
    staff = active_staff(user)
    if not staff or staff.role not in ("lab_technician", "pharmacist"):
        return Visit.objects.none()
    grants = PatientAccess.objects.filter(facility=staff.facility).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).values("patient_id")
    return Visit.objects.filter(facility=staff.facility, patient_id__in=grants, is_test_data=staff.is_test_data,
                                patient__is_test_data=staff.is_test_data)


def can_access_operation(user, kind, obj):
    if not role_allows(user, kind):
        return False
    if kind == "patient":
        return registration_queryset(user).filter(pk=obj.pk).exists()
    visit = obj if kind == "visit" else obj.visit
    if clinical_staff(user) or user.is_superuser:
        return can_access_visit(user, visit)
    return kind == "lab_result" and work_visit_queryset(user).filter(pk=visit.pk).exists()


def registration_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not role_allows(request.user, "patient"):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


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
