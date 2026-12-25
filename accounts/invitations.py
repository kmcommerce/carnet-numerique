"""Single-use, expiring activation links bound to an approved staff account."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from accounts.models import Staff
from accounts.policy import credentials_current, role_enabled
from accounts.reviews import record_review

class InvitationToken(PasswordResetTokenGenerator):
    key_salt = "carnet.staff.invitation.v1"
    def _make_hash_value(self, user, timestamp):
        staff = user.staff_profile
        return super()._make_hash_value(user, timestamp) + f":{staff.activation_required}:{staff.approval_pending}:{staff.facility_id}:{staff.role}:{staff.credential_verified_at}"

invitation_token = InvitationToken()

def ready(staff):
    return (role_enabled(staff.role) and staff.activation_required and not staff.approval_pending and not staff.suspended_at and staff.facility.is_active
            and staff.facility.approved_at and staff.user.email and not staff.user.is_active
            and not staff.user.is_superuser and not staff.user.is_staff and credentials_current(staff))

def invitation_url(request, staff):
    if not ready(staff):
        return None
    return request.build_absolute_uri(reverse("staff_invitation", args=[staff.user_id])) + "#" + invitation_token.make_token(staff.user)

def send_invitation(request, staff):
    url = invitation_url(request, staff)
    if not url:
        return None
    if settings.CARNET_ENV == "staging" and staff.is_test_data:
        # No real email leaves staging. Admin sees link for synthetic testing.
        return url
    send_mail("Carnet Numérique — activate your staff account / Activez votre compte",
              "Open this one-time link to choose your own password within 24 hours. / Ouvrez ce lien à usage unique sous 24 heures.\n" + url,
              settings.DEFAULT_FROM_EMAIL, [staff.user.email], fail_silently=False)
    return None

@never_cache
@require_http_methods(["GET", "POST"])
def accept(request, user_id):
    # Fragments never reach HTTP access logs. POST carries the one-use token.
    if request.method == "GET":
        response = render(request, "staff/invitation.html", {"form": SetPasswordForm(get_user_model()())})
        response["Referrer-Policy"] = "no-referrer"
        return response
    token = request.POST.get("token", "")
    with transaction.atomic():
        user = get_user_model().objects.select_for_update().filter(pk=user_id).first()
        staff = Staff.objects.select_for_update().filter(user=user).select_related("facility", "user").first() if user else None
        if not staff or not ready(staff) or not invitation_token.check_token(user, token):
            return render(request, "staff/invitation.html", {"invalid": True}, status=400)
        form = SetPasswordForm(user, request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            form.save()
            user.is_active = True
            user.save(update_fields=["is_active"])
            staff.activation_required = False
            staff.email_verified_at = timezone.now()
            staff.save(update_fields=["activation_required", "email_verified_at"])
            record_review(staff, user, "activated", "Staff accepted invitation and set own password")
            return redirect("staff_personnel")
        response = render(request, "staff/invitation.html", {"form": form, "token": token})
        response["Referrer-Policy"] = "no-referrer"
        return response
