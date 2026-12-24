import re
from common.i18n import t
from django.contrib.auth import get_user_model, authenticate, login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.conf import settings
from django.contrib import messages
from common.permissions import test_mode
from audit.utils import audit
from audit.models import AuditLog
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, redirect
from django.utils import timezone
from facilities.models import Facility
from accounts.models import Staff, UserProfile

User = get_user_model()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _gen_code(name, attempt=0):
    base = re.sub(r"[^A-Z0-9]", "-", name.upper())[:12].strip("-") or "FAC"
    return base if attempt == 0 else f"{base}-{attempt + 1}"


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
        facility_name = d.get("facility_name", "").strip()
        facility_phone = d.get("facility_phone", "").strip() or phone
        quartier = d.get("quartier", "").strip()
        quartier = quartier[:64]
        city = d.get("city", "").strip()
        city = city[:64]
        region = d.get("region", "").strip()
        region = region[:2]
        landmark = d.get("landmark", "").strip()
        landmark = landmark[:128]

        if not full_name or len(full_name) > 200:
            errors.append(t("err.full_name"))
        if not email:
            errors.append(t("err.email_required"))
        elif not EMAIL_RE.match(email) or len(email) > 150:
            errors.append(t("err.email_invalid"))
        if len(password) < 8:
            errors.append(t("err.pw_short"))
        if not facility_name or len(facility_name) > 200:
            errors.append(t("err.facility_name"))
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
            return render(request, "staff/owner/register.html", {"errors": errors, "data": d})

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name[:150],
            )
            code = None
            for i in range(5):
                candidate = _gen_code(facility_name, i)
                if not Facility.objects.filter(code=candidate).exists():
                    code = candidate
                    break
            if code is None:
                code = f"FAC-{int(timezone.now().timestamp())}"

            is_test = settings.CARNET_ENV == "staging"
            if is_test:
                UserProfile.objects.create(user=user, test_mode=True)
            facility = Facility.objects.create(
                name=facility_name,
                code=code,
                phone=facility_phone,
                quartier=quartier,
                city=city,
                region=region,
                landmark=landmark,
                is_active=False,
                is_test_data=is_test,
            )
            Staff.objects.create(
                user=user,
                full_name=full_name,
                facility=facility,
                role="owner",
                is_test_data=is_test,
            )

        login(request, user)
        return redirect("owner_dashboard")

    return render(request, "staff/owner/register.html", {"data": {}})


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
ROLE_CHOICES = [(key, label) for key, label in Staff.Role.choices if key in ("doctor", "nurse")]


def _management_membership(user):
    if not user.is_authenticated or not user.is_active:
        return None
    # Pending facilities may be onboarded by their owner only. A suspended
    # facility (previously approved) and any pending personnel are locked out.
    return Staff.objects.filter(
        user=user, approval_pending=False, is_test_data=test_mode(user),
        facility__is_test_data=test_mode(user),
    ).filter(
        Q(role__in=["owner", "manager"], facility__is_active=True, facility__approved_at__isnull=False)
        | Q(role="owner", facility__is_active=False, facility__approved_at__isnull=True)
    ).select_related("facility").first()


def _get_owner(request):
    return _management_membership(request.user)


def owner_dashboard(request):
    owner = _get_owner(request)
    if not owner:
        return redirect("owner_login")
    facility = owner.facility
    members = (
        Staff.objects.filter(facility=facility, role__in=["nurse", "doctor", "manager", "advisor"])
        .select_related("user")
        .order_by("role", "full_name")
    )
    members = list(members)
    return render(
        request,
        "staff/owner/dashboard.html",
        {"facility": facility, "members": members, "is_approved": facility.is_active and facility.approved_at,
         "owner": owner, "pending_count": sum(m.approval_pending for m in members),
         "active_count": sum(m.user.is_active and not m.approval_pending for m in members)},
    )


def owner_personnel_new(request):
    owner = _get_owner(request)
    if not owner:
        return redirect("owner_login")
    facility = owner.facility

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
        if role not in ("nurse", "doctor"):
            errors.append(t("err.role_invalid"))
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
            return render(
                request,
                "staff/owner/personnel_new.html",
                {"facility": facility, "roles": ROLE_CHOICES, "errors": errors, "data": d},
            )

        if ROLE_FIELD.max_length:
            role = role[:ROLE_FIELD.max_length]

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name[:150],
                is_active=False,
            )
            if facility.is_test_data:
                UserProfile.objects.create(user=user, test_mode=True)
            Staff.objects.create(
                user=user,
                full_name=full_name,
                facility=facility,
                role=role,
                is_test_data=facility.is_test_data,
                approval_pending=True,
            )
            audit(request, AuditLog.Action.CREATE, description=f"Submitted personnel {user.pk} for approval")

        messages.success(request, t("owner.staff_submitted"))
        return redirect("owner_dashboard")

    return render(
        request,
        "staff/owner/personnel_new.html",
        {"facility": facility, "roles": ROLE_CHOICES, "data": {}},
    )


def _owner_target(request, staff_id):
    owner = _get_owner(request)
    if not owner:
        return None, None
    target = (
        Staff.objects.filter(pk=staff_id, facility=owner.facility, role__in=["nurse","doctor"], user__is_superuser=False, user__is_staff=False)
        .select_related("user", "facility")
        .first()
    )
    return owner, target


def owner_personnel_toggle(request, staff_id):
    owner, target = _owner_target(request, staff_id)
    if not owner or not target:
        return redirect("owner_dashboard")
    if request.method == "POST" and not target.approval_pending and owner.facility.is_active and owner.facility.approved_at:
        target.user.is_active = not target.user.is_active
        target.user.save(update_fields=["is_active"])
    return redirect("owner_dashboard")


def owner_personnel_delete(request, staff_id):
    owner, target = _owner_target(request, staff_id)
    if not owner or not target:
        return redirect("owner_dashboard")
    if request.method == "POST" and target.role != "owner":
        user = target.user
        user.is_active = False
        user.save(update_fields=["is_active"])
    return redirect("owner_dashboard")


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

        if not full_name or len(full_name) > 200:
            errors.append(t("err.full_name"))
        if not email:
            errors.append(t("err.email_required"))
        elif not EMAIL_RE.match(email) or len(email) > 150:
            errors.append(t("err.email_invalid"))
        if not is_owner_row and role not in ("nurse", "doctor"):
            errors.append(t("err.role_invalid"))
        if password and len(password) < 8:
            errors.append(t("err.pw_short"))
        if password and len(password) >= 8:
            try:
                validate_password(password, User(username=email, first_name=full_name[:150], email=email))
            except ValidationError as exc:
                errors.extend(exc.messages)
        if email and EMAIL_RE.match(email):
            clash = User.objects.filter(
                Q(email__iexact=email) | Q(username__iexact=email)
            ).exclude(pk=target.user.pk)
            if clash.exists():
                errors.append(t("err.email_exists"))

        if errors:
            return render(request, "staff/owner/personnel_edit.html", {
                "facility": owner.facility,
                "target": target,
                "roles": ROLE_CHOICES,
                "is_owner_row": is_owner_row,
                "errors": errors,
                "data": d,
            })

        if not is_owner_row and ROLE_FIELD.max_length:
            role = role[:ROLE_FIELD.max_length]

        with transaction.atomic():
            u = target.user
            if (target.full_name != full_name or target.role != role or u.email != email):
                target.approval_pending = True
                u.is_active = False
            u.email = email
            u.username = email
            u.first_name = full_name[:150]
            if password:
                u.set_password(password)
            u.save()

            target.full_name = full_name
            if not is_owner_row:
                target.role = role
            target.save()

        return redirect("owner_dashboard")

    return render(request, "staff/owner/personnel_edit.html", {
        "facility": owner.facility,
        "target": target,
        "roles": ROLE_CHOICES,
        "is_owner_row": is_owner_row,
        "data": {},
    })
