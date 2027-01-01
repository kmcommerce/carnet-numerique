"""Operator-enrolled administrator TOTP. No password-only API bypass."""
import base64
import secrets
import time
from datetime import timedelta
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from cryptography.hazmat.primitives.twofactor import InvalidToken
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from django.contrib.auth import get_user_model
from accounts.models import AdministratorMFA
from audit.models import AuditLog

def privileged(user):
    return user.is_authenticated and (user.is_superuser or user.is_staff)

def required(user):
    return getattr(settings, "ADMIN_MFA_REQUIRED", False) and privileged(user)

def cipher():
    return Fernet(base64.urlsafe_b64encode(salted_hmac("carnet.mfa.v1", "secret encryption", algorithm="sha256").digest()))

def provision(user):
    key = secrets.token_bytes(20)
    AdministratorMFA.objects.update_or_create(user=user, defaults={
        "encrypted_secret": cipher().encrypt(key).decode(), "generation": secrets.token_hex(24),
        "last_counter": -1, "failures": 0, "locked_until": None,
    })
    return base64.b32encode(key).decode()

def verified_session(request):
    if not required(request.user):
        return True
    generation = AdministratorMFA.objects.filter(user=request.user).values_list("generation", flat=True).first()
    marker = request.session.get("admin_mfa")
    return bool(generation and isinstance(marker, dict) and marker.get("generation") == generation
                and marker.get("user") == request.user.pk and 0 <= time.time() - marker.get("at", 0) < 28800)

class AdministratorMFAMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        if required(request.user) and not verified_session(request):
            if request.path_info not in ("/account/mfa/", "/logout/", "/admin/logout/", "/admin-portal/logout/", "/healthz/"):
                if request.path_info.startswith("/api/"):
                    return JsonResponse({"detail":"Administrator MFA session required."}, status=403)
                return redirect("admin_mfa")
        return self.get_response(request)

@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def challenge(request):
    if not privileged(request.user):
        return redirect("landing")
    if not required(request.user) or verified_session(request):
        return redirect("admin_portal:mefs" if request.user.has_perm("analytics.access_mefs") and not request.user.is_superuser else "admin_portal:dashboard")
    error = ""
    enrolled = AdministratorMFA.objects.filter(user=request.user).exists()
    if request.method == "POST" and enrolled:
        code = request.POST.get("code", "").strip()
        with transaction.atomic():
            device = AdministratorMFA.objects.select_for_update().get(user=request.user)
            now = timezone.now()
            if device.locked_until and device.locked_until > now:
                error = "Too many attempts. Try again later."
            else:
                if device.locked_until:
                    device.failures = 0
                    device.locked_until = None
                matched = None
                if len(code) == 6 and code.isascii() and code.isdecimal():
                    totp = TOTP(cipher().decrypt(device.encrypted_secret.encode()), 6, SHA1(), 30)
                    counter = int(now.timestamp()) // 30
                    for slot in (counter, counter-1, counter+1):
                        if slot <= device.last_counter:
                            continue
                        try:
                            totp.verify(code.encode(), slot * 30)
                            matched = slot
                            break
                        except InvalidToken:
                            pass
                if matched is None:
                    device.failures += 1
                    if device.failures >= 5:
                        device.locked_until = now + timedelta(minutes=5)
                    device.save(update_fields=["failures", "locked_until"])
                    error = "Invalid or already used code."
                else:
                    device.last_counter = matched
                    device.failures = 0
                    device.locked_until = None
                    device.save(update_fields=["last_counter", "failures", "locked_until"])
                    request.session.cycle_key()
                    request.session["admin_mfa"] = {"generation": device.generation, "user": request.user.pk, "at": time.time()}
                    AuditLog.objects.create(actor=request.user, action=AuditLog.Action.UPDATE, description="Administrator MFA verified")
                    return redirect("admin_portal:mefs" if request.user.has_perm("analytics.access_mefs") and not request.user.is_superuser else "admin_portal:dashboard")
    return render(request, "staff/admin_mfa.html", {"enrolled": enrolled, "error": error})

