"""A bounded offline lease for explicitly approved clinic devices."""
import base64
from django.conf import settings
from django.http import JsonResponse
from django.utils.crypto import salted_hmac
from django.utils import timezone
from django.views.decorators.http import require_GET
from common.permissions import clinical_staff, test_mode


def vault_scope(user):
    if not getattr(settings, "OFFLINE_MANAGED_DEVICES", False):
        return None
    staff = clinical_staff(user)
    if not staff:
        return None
    return salted_hmac("carnet-offline-scope-v1", f"{user.pk}:{staff.facility_id}:{test_mode(user)}",
                       algorithm="sha256").hexdigest()


@require_GET
def offline_lease(request):
    scope = vault_scope(request.user)
    if not scope:
        return JsonResponse({"detail": "Offline device access disabled."}, status=403,
                            headers={"Cache-Control": "no-store"})
    key = salted_hmac("carnet-offline-key-v1", scope, algorithm="sha256").digest()
    response = JsonResponse({"scope": scope, "key": base64.b64encode(key).decode(),
                             "expires": int(timezone.now().timestamp() * 1000) + 4 * 3600 * 1000},
                            headers={"Cache-Control": "no-store"})
    return response


class OfflineScopeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        scope = vault_scope(request.user)
        if scope:
            response.set_cookie("carnet_scope", scope, secure=not settings.DEBUG, samesite="Strict")
        elif request.COOKIES.get("carnet_scope"):
            response.delete_cookie("carnet_scope", samesite="Strict")
        if hasattr(request, "user") and request.user.is_authenticated or request.path.startswith(("/api/", "/patient/", "/patients/", "/visits/")):
            response["Cache-Control"] = "no-store, private"
        return response
