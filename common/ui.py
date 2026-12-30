"""Presentation capabilities mirror server-side authorization."""
from django.conf import settings
from common.permissions import clinical_staff, role_allows
from common.vault import vault_scope, DEVICE_COOKIE


def capabilities(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    clinical = bool(clinical_staff(user)) and not user.is_superuser
    return {
        "ui_can_register": role_allows(user, "patient"),
        "ui_can_record_visit": role_allows(user, "visit"),
        "ui_offline_device": clinical and settings.OFFLINE_MANAGED_DEVICES,
        "ui_offline_ready": clinical and bool(vault_scope(user, request.COOKIES.get(DEVICE_COOKIE))),
        "ui_can_consent": clinical and role_allows(user, "patient"),
    }
