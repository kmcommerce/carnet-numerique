import re
from common.i18n import t
from django.contrib.auth import get_user_model, authenticate, login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError, PermissionDenied
from django.conf import settings
from django.contrib import messages
from common.permissions import test_mode
from common.phone import normalize_phone
from audit.utils import audit
from audit.models import AuditLog
from django.db import transaction
from django.utils import timezone
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from uuid import uuid4
from facilities.models import Facility, Region
from accounts.models import Staff, UserProfile, OwnerProfile
from accounts.policy import PERSONNEL_ROLES, PROFESSIONAL_ROLES, credentials_current, enabled_roles, role_enabled
from accounts.reviews import record_review

User = get_user_model()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _gen_code(name, attempt=0):
    base = re.sub(r"[^A-Z0-9]", "-", name.upper())[:12].strip("-") or "FAC"
    return base if attempt == 0 else f"{base}-{attempt + 1}"


def _facility_fields(data):
    fields = {}
    errors = []
    for name, limit in (("name", 200), ("phone", 40), ("quartier", 120),
                        ("city", 120), ("region", 2), ("landmark", 200), ("authorization_reference", 120), ("authorization_authority", 200)):
        form_name = "facility_" + name if name in ("name", "phone") else name
        fields[name] = data.get(form_name, "").strip()
        if len(fields[name]) > limit:
            errors.append(t("owner.facility_invalid"))
    if not fields["name"]:
        errors.append(t("err.facility_name"))
    if fields["region"] and fields["region"] not in Region.values:
        errors.append(t("owner.facility_invalid"))
    if not fields["authorization_reference"] or not fields["authorization_authority"]:
        errors.append(t("owner.authorization_required"))
    return fields, errors


def _new_facility(fields, *, is_test, additional_owner=None):
    # Random suffix avoids collision on simultaneous independent submissions.
    code = f"{_gen_code(fields['name'])}-{uuid4().hex[:7].upper()}"
    return Facility.objects.create(
        **fields, code=code, is_active=False, approved_at=None, approved_by=None,
        is_test_data=is_test, additional_owner=additional_owner,
    )


def _dashboard_url(facility=None):
    url = reverse("owner_dashboard")
    return f"{url}?facility={facility.pk}" if facility else url


def owner_register(request):
    if _get_owner(request):
        return redirect("owner_dashboard")
    if request.user.is_authenticated:
        return redirect("landing")
    if request.method == "POST":
        d = request.POST
        errors = []
        full_name = d.get("full_name", "").strip()
        email = d.get("email", "").strip().lower()
        phone = d.get("phone", "").strip()
        password = d.get("password", "")
        city = d.get("city", "").strip()
        if not phone or len(phone) > 40 or not city or len(city) > 120:
            errors.append(t("owner.contact_required"))

        if not full_name or len(full_name) > 200:
            errors.append(t("err.full_name"))
        if not email:
            errors.append(t("err.email_required"))
        elif not EMAIL_RE.match(email) or len(email) > 150:
            errors.append(t("err.email_invalid"))
        if len(password) < 8:
            errors.append(t("err.pw_short"))
        if password and len(password) >= 8:
            try:
                validate_password(password, User(username=email, first_name=full_name[:150], email=email))
            except ValidationError as exc:
                errors.extend(exc.messages)
        if email and EMAIL_RE.match(email):
            if (User.objects.filter(email__iexact=email).exists()
                    or User.objects.filter(username__iexact=email).exists()):
                errors.append(t("err.email_exists"))

        if errors:
            return render(request, "staff/owner/register.html", {"errors": errors, "data": d, "regions": Region.choices})

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name[:150],
            )
            is_test = settings.CARNET_ENV == "staging"
            if is_test:
                UserProfile.objects.create(user=user, test_mode=True)
            OwnerProfile.objects.create(user=user, full_name=full_name, phone=normalize_phone(phone),
                                        city=city, is_test_data=is_test)

        login(request, user)
        audit(request, AuditLog.Action.CREATE, description="Submitted owner identity for approval")
        return redirect("owner_dashboard")

    return render(request, "staff/owner/register.html", {"data": {}, "regions": Region.choices})


def owner_pending(request):
    return redirect("owner_dashboard" if _get_owner(request) else "owner_login")


def owner_login(request):
    if _get_owner(request):
        return redirect("owner_dashboard")
    if request.method == "POST":
        username = request.POST.get("email", "").strip().lower()
        user = authenticate(request, username=username, password=request.POST.get("password", ""))
        if user and _management_membership(user):
            login(request, user)
            return redirect("owner_dashboard")
        return render(request, "staff/owner/login.html", {"error": t("owner.login_error"), "email": username})
    return render(request, "staff/owner/login.html")


ROLE_FIELD = Staff._meta.get_field("role")
def allowed_roles(owner):
    return enabled_roles(PERSONNEL_ROLES) + (("manager",) if owner.role == "owner" else ())

def role_choices(owner):
    return [(key, label) for key, label in Staff.Role.choices if key in allowed_roles(owner)]


def _managed_facilities(profile):
    """Only active/approved or not-yet-approved facilities for this manager/owner."""
    if not profile or (isinstance(profile, OwnerProfile) and not profile.approved_at):
        return Facility.objects.none()
    owned = Q(pk=profile.facility_id)
    if profile.role == "owner":
        owned |= Q(additional_owner_id=profile.user_id)
    allowed = Q(is_active=True, approved_at__isnull=False)
    if profile.role == "owner":
        allowed |= Q(is_active=False, approved_at__isnull=True)
    return Facility.objects.filter(owned, allowed, is_test_data=profile.is_test_data)


def _management_membership(user):
    if not user.is_authenticated or not user.is_active:
        return None
    profile = OwnerProfile.objects.filter(user=user, is_test_data=test_mode(user)).first()
    if profile:
        return profile
    profile = Staff.objects.filter(
        user=user, approval_pending=False, activation_required=False, suspended_at__isnull=True, is_test_data=test_mode(user),
        facility__is_test_data=test_mode(user), role="manager",
    ).select_related("facility").first()
    return profile if _managed_facilities(profile).exists() else None



def _get_owner(request):
    return _management_membership(request.user)


def _select_facility(request, owner):
    facilities = _managed_facilities(owner)
    selected = request.GET.get("facility")
    if selected:
        if not selected.isascii() or not selected.isdecimal() or len(selected) > 10:
            raise PermissionDenied
        return get_object_or_404(facilities, pk=int(selected))
    # Preserve legacy links for the primary facility.
    return facilities.filter(pk=owner.facility_id).first() or facilities.first()


def owner_facility_new(request):
    owner = _get_owner(request)
    if not isinstance(owner, OwnerProfile) or not owner.approved_at:
        raise PermissionDenied
    if request.method == "POST":
        fields, errors = _facility_fields(request.POST)
        if not errors:
            # Do not accept a requested owner, approval state or test mode from POST.
            with transaction.atomic():
                # Serialize additions by one owner to avoid a double-submit creating
                # duplicate applications, including when the first is still pending.
                User.objects.select_for_update().get(pk=request.user.pk)
                duplicates = Facility.objects.filter(
                    Q(pk=owner.facility_id) | Q(additional_owner=request.user),
                    is_test_data=owner.is_test_data,
                    name__iexact=fields["name"], city__iexact=fields["city"],
                    quartier__iexact=fields["quartier"], region=fields["region"],
                    landmark__iexact=fields["landmark"],
                )
                if duplicates.exists():
                    errors.append(t("owner.facility_duplicate"))
                else:
                    facility = _new_facility(fields, is_test=owner.is_test_data, additional_owner=request.user)
                    audit(request, AuditLog.Action.CREATE, description=f"Submitted facility {facility.pk} for approval")
            if not errors:
                messages.success(request, t("owner.facility_submitted"))
                return redirect(_dashboard_url(facility))
        return render(request, "staff/owner/register.html", {
            "additional": True, "data": request.POST, "errors": errors, "regions": Region.choices,
        })
    return render(request, "staff/owner/register.html", {"additional": True, "data": {}, "regions": Region.choices})


def owner_dashboard(request):
    owner = _get_owner(request)
    if not owner:
        return redirect("owner_login")
    if isinstance(owner, OwnerProfile) and not owner.approved_at:
        return render(request, "staff/owner/dashboard.html", {"owner": owner, "identity_pending": True})
    facility = _select_facility(request, owner)
    if not facility:
        return render(request, "staff/owner/dashboard.html", {"owner": owner, "manageable_roles": allowed_roles(owner), "facilities": []})
    members = (
        Staff.objects.filter(facility=facility, role__in=PERSONNEL_ROLES + ("manager", "advisor"))
        .select_related("user")
        .order_by("role", "full_name")
    )
    members = list(members)
    for member in members:
        member.credentials_current = credentials_current(member)
        member.role_enabled = role_enabled(member.role)
    return render(
        request,
        "staff/owner/dashboard.html",
        {"facility": facility, "members": members, "is_approved": facility.is_active and facility.approved_at,
         "owner": owner, "manageable_roles": allowed_roles(owner), "facilities": _managed_facilities(owner), "pending_count": sum(m.approval_pending for m in members),
         "active_count": sum(bool(facility.is_active and facility.approved_at and m.user.is_active and not m.approval_pending and not m.activation_required and not m.suspended_at and m.credentials_current and m.role_enabled) for m in members)},
    )


def owner_personnel_new(request):
    owner = _get_owner(request)
    if not owner:
        return redirect("owner_login")
    facility = _select_facility(request, owner)
    if not facility:
        raise PermissionDenied

    if request.method == "POST":
        d = request.POST
        errors = []
        full_name = d.get("full_name", "").strip()
        email = d.get("email", "").strip().lower()
        role = d.get("role", "").strip()
        password = d.get("password", "")

        if not full_name or len(full_name) > 200:
            errors.append(t("err.full_name"))
        if not email:
            errors.append(t("err.email_required"))
        elif not EMAIL_RE.match(email) or len(email) > 150:
            errors.append(t("err.email_invalid"))
        credential_number = d.get("credential_number", "").strip()
        credential_authority = d.get("credential_authority", "").strip()
        if len(credential_number) > 120 or len(credential_authority) > 200 or (role in PROFESSIONAL_ROLES and (not credential_number or not credential_authority)):
            errors.append(t("owner.credential_required"))
        if role not in allowed_roles(owner):
            errors.append(t("err.role_invalid"))
        if email and EMAIL_RE.match(email):
            if (User.objects.filter(email__iexact=email).exists()
                    or User.objects.filter(username__iexact=email).exists()):
                errors.append(t("err.email_exists"))

        if errors:
            return render(
                request,
                "staff/owner/personnel_new.html",
                {"facility": facility, "roles": role_choices(owner), "errors": errors, "data": d},
            )

        if ROLE_FIELD.max_length:
            role = role[:ROLE_FIELD.max_length]

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=None,
                first_name=full_name[:150],
                is_active=False,
            )
            if facility.is_test_data:
                UserProfile.objects.create(user=user, test_mode=True)
            staff = Staff.objects.create(
                user=user,
                full_name=full_name,
                facility=facility,
                role=role,
                is_test_data=facility.is_test_data,
                approval_pending=True, credential_review_required=role in PROFESSIONAL_ROLES, activation_required=True,
                credential_number=credential_number, credential_authority=credential_authority,
            )
            record_review(staff, request.user, "submitted", "Personnel registration submitted")
            audit(request, AuditLog.Action.CREATE, description=f"Submitted personnel {user.pk} for approval")

        messages.success(request, t("owner.staff_submitted"))
        return redirect(_dashboard_url(facility if facility.pk != owner.facility_id else None))

    return render(
        request,
        "staff/owner/personnel_new.html",
        {"facility": facility, "roles": role_choices(owner), "data": {}},
    )


def _owner_target(request, staff_id):
    owner = _get_owner(request)
    if not owner:
        return None, None
    target = (
        Staff.objects.filter(pk=staff_id, facility__in=_managed_facilities(owner), role__in=allowed_roles(owner), user__is_superuser=False, user__is_staff=False)
        .select_related("user", "facility")
        .first()
    )
    return owner, target


def owner_personnel_toggle(request, staff_id):
    owner, target = _owner_target(request, staff_id)
    if not owner or not target:
        return redirect("owner_dashboard")
    if request.method == "POST":
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=target.user_id)
            target = Staff.objects.select_for_update().filter(pk=target.pk, facility__in=_managed_facilities(owner), role__in=allowed_roles(owner), user__is_staff=False, user__is_superuser=False).first()
            if not target:
                raise PermissionDenied
            if target.suspended_at and target.approval_pending:
                record_review(target, request.user, "reapproval_requested", "Facility requested reactivation")
                messages.success(request, t("owner.staff_submitted"))
            elif not target.approval_pending and target.facility.is_active and target.facility.approved_at:
                if user.is_active or target.activation_required:
                    reason = request.POST.get("reason", "").strip() or "Suspended by facility management"
                    record_review(target, request.user, "suspended", reason)
                    user.is_active = False
                    target.approval_pending = True
                    target.suspended_at = timezone.now()
                    if target.activation_required:
                        user.set_unusable_password()
                        user.save(update_fields=["password"])
                    target.save(update_fields=["approval_pending", "suspended_at"])
                    audit(request, AuditLog.Action.UPDATE, description=f"Deactivated personnel {user.pk}")
                else:
                    target.approval_pending = True
                    target.credential_verified_at = None
                    target.credential_verified_by = None
                    target.credential_verification_reference = ""
                    target.save(update_fields=["approval_pending", "credential_verified_at", "credential_verified_by", "credential_verification_reference"])
                    record_review(target, request.user, "reapproval_requested", "Facility requested reactivation")
                    audit(request, AuditLog.Action.UPDATE, description=f"Submitted personnel reactivation {user.pk} for approval")
                    messages.success(request, t("owner.staff_submitted"))
                user.save(update_fields=["is_active"])
    return redirect(_dashboard_url(target.facility))


def owner_personnel_delete(request, staff_id):
    # Historical route must enforce the same suspension policy, never delete records.
    return owner_personnel_toggle(request, staff_id)


def owner_personnel_edit(request, staff_id):
    owner, target = _owner_target(request, staff_id)
    if not owner or not target:
        return redirect("owner_dashboard")

    is_owner_row = target.role == "owner"

    if request.method == "POST":
        d = request.POST
        errors = []
        full_name = d.get("full_name", "").strip()
        email = d.get("email", "").strip().lower()
        role = target.role if is_owner_row else d.get("role", "").strip()
        password = d.get("password", "")
        credential_number = d.get("credential_number", "").strip()
        credential_authority = d.get("credential_authority", "").strip()
        if len(credential_number) > 120 or len(credential_authority) > 200 or (role in PROFESSIONAL_ROLES and (not credential_number or not credential_authority)):
            errors.append(t("owner.credential_required"))

        if not full_name or len(full_name) > 200:
            errors.append(t("err.full_name"))
        if not email:
            errors.append(t("err.email_required"))
        elif not EMAIL_RE.match(email) or len(email) > 150:
            errors.append(t("err.email_invalid"))
        if not is_owner_row and role not in allowed_roles(owner):
            errors.append(t("err.role_invalid"))
        if password:
            errors.append(t("owner.password_admin_only"))
        if email and EMAIL_RE.match(email):
            clash = User.objects.filter(
                Q(email__iexact=email) | Q(username__iexact=email)
            ).exclude(pk=target.user.pk)
            if clash.exists():
                errors.append(t("err.email_exists"))

        if errors:
            return render(request, "staff/owner/personnel_edit.html", {
                "facility": target.facility,
                "target": target,
                "roles": role_choices(owner),
                "is_owner_row": is_owner_row,
                "errors": errors,
                "data": d,
            })

        if not is_owner_row and ROLE_FIELD.max_length:
            role = role[:ROLE_FIELD.max_length]

        with transaction.atomic():
            u = User.objects.select_for_update().get(pk=target.user_id)
            target = Staff.objects.select_for_update().filter(pk=target.pk, facility__in=_managed_facilities(owner), role__in=allowed_roles(owner), user__is_staff=False, user__is_superuser=False).first()
            if not target:
                raise PermissionDenied
            if (target.full_name != full_name or target.role != role or u.email != email or
                target.credential_number != credential_number or target.credential_authority != credential_authority or password):
                record_review(target, request.user, "changed", "Identity, role or credential details changed")
                target.credential_review_required = role in PROFESSIONAL_ROLES
                target.credential_verified_at = None
                target.credential_verified_by = None
                target.credential_verification_reference = ""

                target.approval_pending = True
                u.is_active = False
                if u.email != email:
                    u.set_unusable_password()
                    target.activation_required = True
                    target.email_verified_at = None
            u.email = email
            u.username = email
            u.first_name = full_name[:150]
            u.save()

            target.full_name = full_name
            target.credential_number = credential_number
            target.credential_authority = credential_authority
            if not is_owner_row:
                target.role = role
            target.save()
            audit(request, AuditLog.Action.UPDATE, description=f"Updated personnel submission {u.pk}")

        return redirect(_dashboard_url(target.facility))

    return render(request, "staff/owner/personnel_edit.html", {
        "facility": target.facility,
        "target": target,
        "roles": role_choices(owner),
        "is_owner_row": is_owner_row,
        "data": {},
    })
