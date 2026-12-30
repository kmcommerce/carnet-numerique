"""Bounded leases for individually approved clinic browser enrollments."""
import base64
import hashlib
import secrets
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.utils.crypto import salted_hmac
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from common.permissions import clinical_staff, test_mode
from common.models import OfflineDevice

DEVICE_COOKIE = "carnet_device"


def device_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def approved_device(user, token):
    if not getattr(settings, "OFFLINE_MANAGED_DEVICES", False) or not token:
        return None
    staff = clinical_staff(user)
    if not staff:
        return None
    return OfflineDevice.objects.filter(user=user, facility=staff.facility, approved=True,
                                         token_digest=device_digest(token)).first()


def vault_scope(user, token=None):
    device = approved_device(user, token)
    if not device:
        return None
    return salted_hmac("carnet-offline-scope-v2", f"{user.pk}:{device.facility_id}:{device.pk}:{test_mode(user)}",
                       algorithm="sha256").hexdigest()


@login_required
@require_http_methods(["GET", "POST"])
def offline_device(request):
    staff = clinical_staff(request.user)
    if not settings.OFFLINE_MANAGED_DEVICES or not staff:
        raise PermissionDenied
    token = request.COOKIES.get(DEVICE_COOKIE)
    current = (OfflineDevice.objects.filter(user=request.user, facility=staff.facility,
                                            token_digest=device_digest(token)).first() if token else None)
    if request.method == "POST" and not current:
        label = (request.POST.get("label") or "").strip()[:100]
        if label:
            token = token or secrets.token_urlsafe(32)
            OfflineDevice.objects.get_or_create(user=request.user, facility=staff.facility,
                                                token_digest=device_digest(token), defaults={"label":label})
            response = redirect("offline_device")
            response.set_cookie(DEVICE_COOKIE, token, httponly=True, secure=not settings.DEBUG,
                                samesite="Strict", max_age=365*24*3600)
            return response
    return render(request, "offline_device.html", {"device":current})


@require_GET
def offline_lease(request):
    scope = vault_scope(request.user, request.COOKIES.get(DEVICE_COOKIE))
    if not scope:
        return JsonResponse({"detail": "Offline device access disabled or not approved."}, status=403,
                            headers={"Cache-Control": "no-store"})
    key = salted_hmac("carnet-offline-key-v1", scope, algorithm="sha256").digest()
    staff = clinical_staff(request.user)
    from datetime import datetime, time, timedelta
    until = timezone.now() + timedelta(hours=4)
    for deadline in (staff.credential_expires_on, staff.credential_review_due):
        if deadline:
            cutoff = timezone.make_aware(datetime.combine(deadline + timedelta(days=1), time.min))
            until = min(until, cutoff)
    return JsonResponse({"scope": scope, "key": base64.b64encode(key).decode(),
                         "expires": int(until.timestamp() * 1000)},
                        headers={"Cache-Control": "no-store"})


class OfflineScopeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        scope = vault_scope(request.user, request.COOKIES.get(DEVICE_COOKIE))
        if scope:
            response.set_cookie("carnet_scope", scope, secure=not settings.DEBUG, samesite="Strict")
            session_key = request.session.session_key
            if session_key:
                session_marker = salted_hmac("carnet-lease-session", session_key, algorithm="sha256").hexdigest()
                response.set_cookie("carnet_lease_session", session_marker, secure=not settings.DEBUG, samesite="Strict")
        else:
            for name in ("carnet_scope", "carnet_lease_session"):
                if request.COOKIES.get(name):
                    response.delete_cookie(name, samesite="Strict")
        if request.user.is_authenticated or request.path.startswith(("/api/", "/patient/", "/patients/", "/visits/")):
            response["Cache-Control"] = "no-store, private"
        return response
