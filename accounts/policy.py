"""Roles and credential policy, shared by approval, web and REST paths."""
from django.conf import settings
from django.utils import timezone

CLINICIANS = ("doctor", "nurse")
SPECIALISTS = ("lab_technician", "pharmacist")
PROFESSIONAL_ROLES = CLINICIANS + SPECIALISTS
PERSONNEL_ROLES = PROFESSIONAL_ROLES + ("receptionist",)
ADMIN_ASSIGNABLE_ROLES = PERSONNEL_ROLES + ("manager", "advisor")
WORKBENCH_ROLES = ("receptionist",) + SPECIALISTS

def role_enabled(role):
    """Reserved specialist roles remain unavailable until a future reviewed release."""
    return role not in SPECIALISTS or getattr(settings, "ENABLE_SPECIALIST_WORKSPACES", False)

def enabled_roles(roles):
    return tuple(role for role in roles if role_enabled(role))

def credentials_current(staff):
    if staff.role not in PROFESSIONAL_ROLES:
        return True
    if not staff.credential_review_required and not getattr(settings, "REQUIRE_VERIFIED_CREDENTIALS", False):
        return not staff.credential_verified_at or _dates_current(staff)
    return bool(staff.credential_number and staff.credential_authority and staff.credential_verified_at
                and staff.credential_verified_by_id and staff.credential_review_due and _dates_current(staff))

def _dates_current(staff):
    today = timezone.localdate()
    return ((not staff.credential_expires_on or staff.credential_expires_on >= today)
            and (not staff.credential_review_due or staff.credential_review_due >= today))
