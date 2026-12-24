"""
Admin Portal — management UI for clinic administrators.
Access restricted to is_staff=True users.
"""
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from facilities.models import Facility, Region
from visits.models import Visit
from patients.models import Patient as PatientModel
from accounts.models import Staff, OwnerProfile, UserProfile
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.db import transaction


def _require_admin(request):
    if not request.user.is_authenticated:
        return redirect("admin_portal:login")
    if not request.user.is_active or not request.user.is_superuser:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    return None


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return redirect("admin_portal:dashboard")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "")
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user and user.is_superuser:
            auth_login(request, user)
            return redirect("admin_portal:dashboard")
        elif user and not user.is_superuser:
            error = "Your account does not have admin access."
        else:
            error = "Invalid username or password."

    return render(request, "admin_portal/login.html", {"error": error})


def logout_view(request):
    auth_logout(request)
    return redirect("admin_portal:login")


def dashboard(request):
    resp = _require_admin(request)
    if resp:
        return resp

    from datetime import timedelta
    from django.db.models import Count, Q
    from django.contrib.auth import get_user_model
    User = get_user_model()

    today = timezone.now().date()
    week_ago = today - timedelta(days=7)
    two_weeks_ago = today - timedelta(days=14)
    thirty_days_ago = timezone.now() - timedelta(days=30)

    # Totals
    total_patients = PatientModel.objects.count()
    total_facilities = FacilityModel.objects.count()
    total_staff = User.objects.filter(staff_profile__isnull=False).count()

    # Visits today
    visits_today = Visit.objects.filter(visit_date__date=today).count()

    # Weekly trend (this week vs last week)
    visits_this_week = Visit.objects.filter(visit_date__date__gte=week_ago).count()
    visits_last_week = Visit.objects.filter(
        visit_date__date__gte=two_weeks_ago,
        visit_date__date__lt=week_ago,
    ).count()
    if visits_last_week > 0:
        week_change_pct = round(((visits_this_week - visits_last_week) / visits_last_week) * 100)
    else:
        week_change_pct = None

    # Top 5 diagnoses (last 30 days)
    top_diagnoses = list(
        Visit.objects.filter(
            visit_date__gte=thirty_days_ago,
            diagnosis__isnull=False,
        )
        .exclude(diagnosis="")
        .values("diagnosis")
        .annotate(count=Count("id"))
        .order_by("-count")[:5]
    )

    # Recent 10 visits
    recent_visits = list(
        Visit.objects.select_related("patient", "facility")
        .order_by("-visit_date")[:10]
    )

    # Facilities needing attention
    pending_facilities = list(
        FacilityModel.objects.filter(is_active=False).order_by("name")
    )

    # Data sharing stats
    data_sharing_consented = PatientModel.objects.filter(data_sharing_consent=True).count()
    if total_patients > 0:
        data_sharing_pct = round((data_sharing_consented / total_patients) * 100)
    else:
        data_sharing_pct = 0

    # Consent pending
    consent_pending = PatientModel.objects.exclude(consent_status="given").count()

    context = {
        "total_patients": total_patients,
        "total_facilities": total_facilities,
        "total_staff": total_staff,
        "visits_today": visits_today,
        "visits_this_week": visits_this_week,
        "visits_last_week": visits_last_week,
        "week_change_pct": week_change_pct,
        "top_diagnoses": top_diagnoses,
        "recent_visits": recent_visits,
        "pending_facilities": pending_facilities,
        "pending_facilities_count": len(pending_facilities),
        "data_sharing_consented": data_sharing_consented,
        "data_sharing_pct": data_sharing_pct,
        "consent_pending": consent_pending,
    }
    return render(request, "admin_portal/dashboard.html", context)


def reports_page(request):
    """Reports UI — displays available reports and download buttons."""
    resp = _require_admin(request)
    if resp:
        return resp

    from patients.models import Patient
    from visits.models import Visit
    from vaccinations.models import Vaccination
    from audit.models import AuditLog
    from analytics.reports import REPORT_REGISTRY

    # Stats on consented patients
    consented_patients = Patient.objects.filter(
        data_sharing_consent=True,
        is_test_data=False,
    )
    consented_count = consented_patients.count()

    # Count non-test visits/vaccinations for consented non-test patients
    consented_visits = Visit.objects.filter(
        patient__in=consented_patients,
        patient__data_sharing_consent=True,
        is_test_data=False,
    ).count()
    consented_vaccinations = Vaccination.objects.filter(
        patient__in=consented_patients,
        patient__data_sharing_consent=True,
        is_test_data=False,
    ).count()

    # Build reports list with metadata
    reports = []
    for slug, meta in REPORT_REGISTRY.items():
        reports.append({
            "slug": slug,
            "name": meta["name"],
            "description": meta["description"],
            "supports_date_filter": meta["supports_date_filter"],
        })

    # Recent downloads (last 10)
    recent_downloads = AuditLog.objects.filter(
        description__startswith="downloaded report"
    ).order_by("-timestamp")[:10]

    context = {
        "consented_patients": consented_count,
        "consented_visits": consented_visits,
        "consented_vaccinations": consented_vaccinations,
        "reports": reports,
        "recent_downloads": recent_downloads,
    }
    return render(request, "admin_portal/reports.html", context)


def download_report_csv(request, slug):
    """Handle CSV download from admin portal (POST with CSRF)."""
    resp = _require_admin(request)
    if resp:
        return resp

    staff_profile = getattr(request.user, "staff_profile", None)
    if not (
        request.user.is_superuser
        or (staff_profile and staff_profile.role in ("manager", "advisor"))
    ):
        from django.contrib import messages
        messages.error(request, "Reports are restricted to managers, advisors, and superusers.")
        return redirect("admin_portal:reports")

    from analytics.reports import REPORT_REGISTRY
    from analytics.csv_export import to_csv_response
    from datetime import datetime
    from audit.models import AuditLog
    from audit.utils import audit

    meta = REPORT_REGISTRY.get(slug)
    if not meta:
        messages.error(request, f"Unknown report: {slug}")
        return redirect("admin_portal:reports")

    def parse_date(v):
        if not v:
            return None
        try:
            return datetime.strptime(v, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return None

    from_date = parse_date(request.POST.get("from"))
    to_date = parse_date(request.POST.get("to"))

    if meta["supports_date_filter"]:
        rows = meta["function"](start_date=from_date, end_date=to_date)
    else:
        rows = meta["function"]()

    audit(
        request,
        AuditLog.Action.UPDATE,
        description=f"downloaded report '{slug}' from admin portal (rows={len(rows)})",
    )

    return to_csv_response(rows, filename_prefix=slug)


# ============================================================
# Facility Management
# ============================================================
def owner_list(request):
    resp = _require_admin(request)
    if resp:
        return resp
    return render(request, "admin_portal/owner_list.html", {
        "owners": OwnerProfile.objects.select_related("user", "approved_by").order_by("approved_at", "full_name"),
    })


@require_http_methods(["POST"])
def owner_approve(request, owner_id):
    resp = _require_admin(request)
    if resp:
        return resp
    from audit.models import AuditLog
    from audit.utils import audit
    reference = request.POST.get("verification_reference", "").strip()
    with transaction.atomic():
        owner = get_object_or_404(OwnerProfile.objects.select_for_update(), pk=owner_id)
        if not owner.approved_at and owner.user.is_active:
            if request.POST.get("verified") != "yes" or not reference or len(reference) > 200:
                messages.error(request, "Verify owner identity and enter a review reference.")
            else:
                owner.approved_at = timezone.now()
                owner.approved_by = request.user
                owner.verification_reference = reference
                owner.save(update_fields=["approved_at", "approved_by", "verification_reference"])
                audit(request, AuditLog.Action.UPDATE, description=f"Verified owner profile {owner.pk}")
    return redirect("admin_portal:owner_list")


def facility_list(request):
    resp = _require_admin(request)
    if resp:
        return resp

    # Filters
    region = (request.GET.get("region") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()  # active / inactive / pending

    qs = Facility.objects.select_related("additional_owner", "approved_by").order_by("name")
    if region:
        qs = qs.filter(region=region)
    if status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "pending":
        qs = qs.filter(is_active=False, approved_at__isnull=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False, approved_at__isnull=False)

    # Annotate with counts
    from django.db.models import Count
    qs = qs.annotate(
        patient_count=Count("visits__patient", distinct=True),
        visit_count=Count("visits"),
    )

    context = {
        "facilities": qs,
        "regions": Region.choices,
        "selected_region": region,
        "selected_status": status_filter,
    }
    return render(request, "admin_portal/facility_list.html", context)


def facility_create(request):
    resp = _require_admin(request)
    if resp:
        return resp

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip().upper()
        phone = (request.POST.get("phone") or "").strip()
        quartier = (request.POST.get("quartier") or "").strip()
        city = (request.POST.get("city") or "").strip()
        region = (request.POST.get("region") or "").strip()
        landmark = (request.POST.get("landmark") or "").strip()

        number = request.POST.get("authorization_reference", "").strip()
        authority = request.POST.get("authorization_authority", "").strip()
        errors = []
        if not number or not authority or len(number) > 120 or len(authority) > 200:
            errors.append("Facility authorization reference and issuing authority are required.")
        if not name:
            errors.append("Name is required.")
        if not code:
            errors.append("Code is required.")
        if Facility.objects.filter(code=code).exists():
            errors.append(f"Code '{code}' is already taken.")

        if errors:
            return render(request, "admin_portal/facility_create.html", {
                "errors": errors,
                "regions": Region.choices,
            })

        is_test = _is_in_test_mode(request)
        create_kwargs = dict(
            name=name,
            code=code,
            phone=phone,
            quartier=quartier,
            city=city,
            region=region,
            landmark=landmark,
            is_active=False, authorization_reference=number, authorization_authority=authority,
        )
        if hasattr(Facility, "is_test_data"):
            create_kwargs["is_test_data"] = is_test

        f = Facility.objects.create(**create_kwargs)

        from audit.models import AuditLog
        from audit.utils import audit
        audit(
            request,
            AuditLog.Action.CREATE,
            description=(
                f"created facility {code} "
                f"(pending approval)"
            ),
        )

        return redirect("admin_portal:facility_list")

    return render(request, "admin_portal/facility_create.html", {
        "regions": Region.choices,
    })


def facility_edit(request, facility_id):
    resp = _require_admin(request)
    if resp:
        return resp

    facility = Facility.objects.get(id=facility_id)

    if request.method == "POST":
        number = request.POST.get("authorization_reference", facility.authorization_reference).strip()
        authority = request.POST.get("authorization_authority", facility.authorization_authority).strip()
        if len(number) > 120 or len(authority) > 200:
            messages.error(request, "Invalid authorization details.")
            return redirect("admin_portal:facility_list")
        identity_changed = any((request.POST.get(key) or getattr(facility, key)).strip() != getattr(facility, key)
                               for key in ("name", "city", "quartier", "region", "landmark"))
        if identity_changed or number != facility.authorization_reference or authority != facility.authorization_authority:
            facility.is_active = False
            facility.approved_at = None
            facility.approved_by = None
            facility.authorization_verified_reference = ""
        facility.authorization_reference = number
        facility.authorization_authority = authority
        facility.name = (request.POST.get("name") or facility.name).strip()
        facility.phone = (request.POST.get("phone") or "").strip()
        facility.quartier = (request.POST.get("quartier") or "").strip()
        facility.city = (request.POST.get("city") or "").strip()
        facility.region = (request.POST.get("region") or facility.region).strip()
        facility.landmark = (request.POST.get("landmark") or "").strip()
        facility.save()

        from audit.models import AuditLog
        from audit.utils import audit
        audit(request, AuditLog.Action.UPDATE, description=f"edited facility {facility.code}")

        return redirect("admin_portal:facility_list")

    return render(request, "admin_portal/facility_edit.html", {
        "facility": facility,
        "regions": Region.choices,
    })


@require_http_methods(["POST"])
def facility_approve(request, facility_id):
    resp = _require_admin(request)
    if resp:
        return resp

    facility = get_object_or_404(Facility, pk=facility_id)
    owner = OwnerProfile.objects.filter(user_id=facility.additional_owner_id).first()
    if not owner:
        owner = OwnerProfile.objects.filter(user__staff_profile__facility=facility, user__staff_profile__role="owner").first()
    # Every new or renewed facility approval needs independent authorization verification.
    ref = request.POST.get("verification_reference", "").strip()
    if ((facility.additional_owner_id or owner) and (not owner or not owner.approved_at or not owner.user.is_active)) or not facility.authorization_reference or not facility.authorization_authority or request.POST.get("verified") != "yes" or not ref or len(ref) > 200:
        messages.error(request, "Approve the owner and verify the facility authorization before activation.")
        return redirect("admin_portal:facility_list")
    facility.authorization_verified_reference = ref
    facility.is_active = True
    facility.approved_at = timezone.now()
    facility.approved_by = request.user
    facility.save()

    from audit.models import AuditLog
    from audit.utils import audit
    audit(request, AuditLog.Action.UPDATE, description=f"approved facility {facility.code}")

    return redirect("admin_portal:facility_list")


@require_http_methods(["POST"])
def facility_deactivate(request, facility_id):
    resp = _require_admin(request)
    if resp:
        return resp

    facility = Facility.objects.get(id=facility_id)
    facility.is_active = False
    facility.save()

    from audit.models import AuditLog
    from audit.utils import audit
    audit(request, AuditLog.Action.UPDATE, description=f"deactivated facility {facility.code}")

    return redirect("admin_portal:facility_list")


# ============================================================
# Staff Management (appended — was missing)
# ============================================================
from django.contrib.auth import get_user_model
from django.db.models import Count
from facilities.models import Facility as FacilityModel, Region
from accounts.models import Staff


def staff_list(request):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()

    region = (request.GET.get("region") or "").strip()
    facility_id = (request.GET.get("facility") or "").strip()
    role = (request.GET.get("role") or "").strip()

    qs = User.objects.filter(Q(is_staff=True) | Q(staff_profile__isnull=False)).select_related("staff_profile__facility")
    if region:
        qs = qs.filter(staff_profile__facility__region=region)
    if facility_id:
        try:
            qs = qs.filter(staff_profile__facility_id=int(facility_id))
        except ValueError:
            pass
    if role:
        qs = qs.filter(staff_profile__role=role)
    qs = qs.order_by("username")

    facility_qs = FacilityModel.objects.order_by("name")
    if region:
        facility_qs = facility_qs.filter(region=region)

    return render(request, "admin_portal/staff_list.html", {
        "staff_users": qs,
        "regions": Region.choices,
        "facilities": facility_qs,
        "roles": Staff.Role.choices,
        "selected_region": region,
        "selected_facility": facility_id,
        "selected_role": role,
    })


def staff_create(request):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        first_name = (request.POST.get("first_name") or "").strip()
        last_name = (request.POST.get("last_name") or "").strip()
        email = (request.POST.get("email") or "").strip()
        facility_id = request.POST.get("facility") or ""
        role = request.POST.get("role") or ""

        errors = []
        if not username:
            errors.append("Username is required.")
        if User.objects.filter(username=username).exists():
            errors.append("Username already taken.")
        if not first_name or not last_name:
            errors.append("First and last name required.")
        facility = FacilityModel.objects.filter(pk=facility_id).first() if facility_id.isdecimal() and len(facility_id) <= 10 else None
        if not facility:
            errors.append("Select a valid facility.")
        if role not in ["nurse", "doctor", "manager", "advisor"]:
            errors.append("Select a valid personnel role; owners sign up separately.")

        if errors:
            return render(request, "admin_portal/staff_create.html", {
                "errors": errors,
                "facilities": FacilityModel.objects.order_by("name"),
                "roles": [(key, label) for key, label in Staff.Role.choices if key != "owner"],
            })

        import secrets
        temp_password = secrets.token_urlsafe(12)

        with transaction.atomic():
            user = User.objects.create_user(
                username=username, email=email, password=temp_password,
                first_name=first_name, last_name=last_name,
                is_staff=False, is_active=False,
            )

            is_test = facility.is_test_data
            if is_test:
                UserProfile.objects.create(user=user, test_mode=True)
            Staff.objects.create(
                user=user,
                full_name=f"{first_name} {last_name}",
                facility=facility,
                role=role,
                is_test_data=is_test, approval_pending=True, credential_review_required=role in ("doctor", "nurse"),
            )
        from audit.models import AuditLog
        from audit.utils import audit
        audit(request, AuditLog.Action.CREATE, description=f"created staff {username}")

        return render(request, "admin_portal/staff_created.html", {
            "user": user, "temp_password": temp_password, "facility": facility,
        })

    return render(request, "admin_portal/staff_create.html", {
        "facilities": FacilityModel.objects.order_by("name"),
        "roles": [(key, label) for key, label in Staff.Role.choices if key != "owner"],
    })


def staff_edit(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()
    user = User.objects.get(id=user_id)

    if request.method == "POST":
        with transaction.atomic():
            user = get_object_or_404(User.objects.select_for_update(), pk=user_id)
            staff = Staff.objects.select_for_update().filter(user=user).first()
            first = request.POST.get("first_name", user.first_name).strip()
            last = request.POST.get("last_name", user.last_name).strip()
            email = request.POST.get("email", user.email).strip()
            if staff:
                role = request.POST.get("role", staff.role)
                facility = get_object_or_404(FacilityModel, pk=request.POST.get("facility") or staff.facility_id)
                number = request.POST.get("credential_number", staff.credential_number).strip()
                authority = request.POST.get("credential_authority", staff.credential_authority).strip()
                if role not in ["nurse", "doctor", "manager", "advisor"] or facility.is_test_data != staff.is_test_data or len(number) > 120 or len(authority) > 200 or staff.role == "owner":
                    messages.error(request, "Invalid role, facility or credential details.")
                    return redirect("admin_portal:staff_list")
                changed = (first != user.first_name or last != user.last_name or email != user.email or role != staff.role or facility.pk != staff.facility_id or number != staff.credential_number or authority != staff.credential_authority)
                if changed:
                    staff.approval_pending = True
                    staff.credential_review_required = role in ("doctor", "nurse")
                    staff.credential_verified_at = None
                    staff.credential_verified_by = None
                    staff.credential_verification_reference = ""
                    user.is_active = False
                staff.full_name = f"{first} {last}".strip()
                staff.facility = facility
                staff.role = role
                staff.credential_number = number
                staff.credential_authority = authority
                staff.save()
            user.first_name, user.last_name, user.email = first, last, email
            user.save()

        from audit.models import AuditLog
        from audit.utils import audit
        audit(request, AuditLog.Action.UPDATE, description=f"edited staff {user.username}")

        return redirect("admin_portal:staff_list")

    return render(request, "admin_portal/staff_edit.html", {
        "edit_user": user,
        "staff": getattr(user, "staff_profile", None),
        "facilities": FacilityModel.objects.order_by("name"),
        "roles": Staff.Role.choices,
    })


@require_http_methods(["POST"])
def staff_activate(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    from django.shortcuts import get_object_or_404
    from audit.models import AuditLog
    from audit.utils import audit
    from common.i18n import t

    with transaction.atomic():
        user = get_object_or_404(get_user_model().objects.select_for_update(), id=user_id)
        staff = Staff.objects.select_for_update().filter(user=user).first()
        if staff and (staff.approval_pending or staff.credential_review_required or staff.role in ("doctor", "nurse")):
            if staff.role in ("nurse", "doctor"):
                reference = request.POST.get("verification_reference", "").strip()
                if not staff.credential_number or not staff.credential_authority or request.POST.get("verified") != "yes" or not reference or len(reference) > 200:
                    messages.error(request, "Verify the professional credentials and enter the review reference.")
                    return redirect("admin_portal:staff_list")

            if staff.role in ("nurse", "doctor") and Staff.objects.filter(
                is_test_data=staff.is_test_data, credential_verified_at__isnull=False,
                credential_number__iexact=staff.credential_number,
                credential_authority__iexact=staff.credential_authority,
            ).exclude(pk=staff.pk).exists():
                messages.error(request, "This professional credential is already associated with a verified account. Investigate before approval.")
                return redirect("admin_portal:staff_list")
            facility = FacilityModel.objects.select_for_update().get(pk=staff.facility_id)
            if not facility.is_active or not facility.approved_at:
                messages.error(request, t("owner.approve_facility_first"))
                return redirect("admin_portal:staff_list")
            staff.approval_pending = False
            if staff.role in ("nurse", "doctor"):
                staff.credential_review_required = True
                staff.credential_verified_at = timezone.now()
                staff.credential_verified_by = request.user
                staff.credential_verification_reference = reference
            staff.save(update_fields=["approval_pending", "credential_review_required", "credential_verified_at", "credential_verified_by", "credential_verification_reference"])
            audit(request, AuditLog.Action.UPDATE, description=f"Approved personnel {user.pk} at facility {facility.pk}")
        else:
            audit(request, AuditLog.Action.UPDATE, description=f"Activated staff {user.pk}")
        user.is_active = True
        user.save(update_fields=["is_active"])
    return redirect("admin_portal:staff_list")


@require_http_methods(["POST"])
def staff_deactivate(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()
    user = User.objects.get(id=user_id)
    user.is_active = False
    user.save()

    from audit.models import AuditLog
    from audit.utils import audit
    audit(request, AuditLog.Action.UPDATE, description=f"deactivated staff {user.username}")
    return redirect("admin_portal:staff_list")


@require_http_methods(["POST"])
def staff_transfer(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()
    user = User.objects.get(id=user_id)
    new_facility_id = request.POST.get("facility")
    if new_facility_id:
        facility = FacilityModel.objects.get(id=new_facility_id)
        try:
            old_code = user.staff_profile.facility.code
            staff = user.staff_profile
            if staff.role == "owner" or facility.is_test_data != staff.is_test_data:
                return redirect("admin_portal:staff_list")
            staff.facility = facility
            staff.approval_pending = True
            staff.credential_review_required = staff.role in ("nurse", "doctor")
            staff.credential_verified_at = None
            staff.credential_verified_by = None
            staff.credential_verification_reference = ""
            staff.save()
            user.is_active = False
            user.save(update_fields=["is_active"])
            from audit.models import AuditLog
            from audit.utils import audit
            audit(request, AuditLog.Action.UPDATE,
                  description=f"transferred {user.username} from {old_code} to {facility.code}")
        except Staff.DoesNotExist:
            pass
    return redirect("admin_portal:staff_list")


@require_http_methods(["POST"])
def staff_reset_password(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()
    user = User.objects.get(id=user_id)

    import secrets
    temp_password = secrets.token_urlsafe(12)
    user.set_password(temp_password)
    user.save()

    from audit.models import AuditLog
    from audit.utils import audit
    audit(request, AuditLog.Action.UPDATE, description=f"reset password for {user.username}")

    return render(request, "admin_portal/staff_reset_password.html", {
        "reset_user": user, "temp_password": temp_password,
    })


# ============================================================
# Admin Patients Management
# ============================================================
from patients.models import Patient as PatientModel


def admin_patients_list(request):
    """Admin patient list with search + filters."""
    resp = _require_admin(request)
    if resp:
        return resp

    q = (request.GET.get("q") or "").strip()
    region = (request.GET.get("region") or "").strip()
    consent = (request.GET.get("consent") or "").strip()  # given / pending / declined
    data_sharing = (request.GET.get("data_sharing") or "").strip()  # yes / no
    facility_id = (request.GET.get("facility") or "").strip()

    qs = PatientModel.objects.all().order_by("-created_at")

    # Search
    if q:
        from django.db.models import Q
        phone_digits = "".join(ch for ch in q if ch.isdigit())
        if phone_digits.startswith("237") and len(phone_digits) > 3:
            phone_digits = phone_digits[3:]
        if phone_digits.startswith("0") and len(phone_digits) > 1:
            phone_digits = phone_digits[1:]

        query = (
            Q(patient_code__istartswith=q)
            | Q(national_id__iexact=q)
            | Q(first_name__istartswith=q)
            | Q(last_name__istartswith=q)
        )
        if phone_digits:
            query |= Q(phone__icontains=phone_digits)
        qs = qs.filter(query)

    # Filters
    if region:
        qs = qs.filter(region=region)
    if consent:
        qs = qs.filter(consent_status=consent)
    if data_sharing == "yes":
        qs = qs.filter(data_sharing_consent=True)
    elif data_sharing == "no":
        qs = qs.filter(data_sharing_consent=False)
    if facility_id:
        qs = qs.filter(visits__facility_id=facility_id).distinct()

    context = {
        "patients": qs[:200],  # cap at 200 for pilot
        "total_count": qs.count(),
        "q": q,
        "regions": Region.choices,
        "consent_choices": [
            ("given", "Given"),
            ("pending", "Pending"),
            ("declined", "Declined"),
        ],
        "facilities": FacilityModel.objects.order_by("name"),
        "selected_region": region,
        "selected_consent": consent,
        "selected_data_sharing": data_sharing,
        "selected_facility": facility_id,
    }
    return render(request, "admin_portal/patients_list.html", context)


def admin_patient_detail(request, patient_id):
    """Admin view of a patient record — full PII, consent history, all visits."""
    resp = _require_admin(request)
    if resp:
        return resp

    from django.shortcuts import get_object_or_404
    from prescriptions.models import Prescription

    patient = get_object_or_404(PatientModel, pk=patient_id)

    visits = patient.visits.select_related("facility", "staff").prefetch_related(
        "prescriptions", "lab_results"
    ).order_by("-visit_date")[:30]

    prescriptions = (
        Prescription.objects
        .filter(visit__patient=patient)
        .select_related("visit")
        .order_by("-visit__visit_date", "-created_at")[:30]
    )

    vaccinations = patient.vaccinations.order_by("-date_given")[:20]

    context = {
        "patient": patient,
        "visits": visits,
        "prescriptions": prescriptions,
        "vaccinations": vaccinations,
        "has_portal_password": bool(patient.portal_password_hash),
    }
    return render(request, "admin_portal/patient_detail.html", context)


# ============================================================
# Bulk Staff CSV Import
# ============================================================
import json as _json


def _is_in_test_mode(request):
    """Return True if the current user is in test mode."""
    if not request.user.is_authenticated:
        return False
    try:
        return request.user.user_profile.test_mode
    except Exception:
        return False



def staff_import(request):
    """Upload CSV file and show preview."""
    resp = _require_admin(request)
    if resp:
        return resp

    from .csv_import import parse_csv, validate_row
    from django.contrib.auth import get_user_model
    User = get_user_model()

    errors = []

    if request.method == "POST":
        csv_file = request.FILES.get("csv_file")
        if not csv_file:
            errors.append("Please select a CSV file to upload.")
        else:
            raw_rows, parse_errors = parse_csv(csv_file)
            errors.extend(parse_errors)

            if not errors:
                existing_usernames = set(User.objects.values_list("username", flat=True))
                facility_map = {f.code: f for f in FacilityModel.objects.all()}

                preview_rows = []
                for raw_row in raw_rows:
                    row_errors = validate_row(raw_row, existing_usernames, facility_map)
                    preview_rows.append({
                        "row_number": raw_row.get("_row_number"),
                        "username": raw_row.get("username", ""),
                        "first_name": raw_row.get("first_name", ""),
                        "last_name": raw_row.get("last_name", ""),
                        "email": raw_row.get("email", ""),
                        "facility_code": raw_row.get("facility_code", ""),
                        "role": raw_row.get("role", ""),
                        "errors": row_errors,
                    })

                valid_count = sum(1 for r in preview_rows if not r["errors"])
                error_count = len(preview_rows) - valid_count

                # Encode valid rows as JSON for the confirm step
                rows_json = _json.dumps(preview_rows)

                return render(request, "admin_portal/staff_import_preview.html", {
                    "rows": preview_rows,
                    "valid_count": valid_count,
                    "error_count": error_count,
                    "rows_json": rows_json,
                })

    return render(request, "admin_portal/staff_import.html", {
        "errors": errors,
    })


def staff_import_confirm(request):
    """Handle confirmed import — creates staff from JSON rows."""
    resp = _require_admin(request)
    if resp:
        return resp

    if request.method != "POST":
        from django.shortcuts import redirect
        return redirect("admin_portal:staff_import")

    rows_json = request.POST.get("rows_json", "")
    if not rows_json:
        from django.shortcuts import redirect
        return redirect("admin_portal:staff_import")

    try:
        rows = _json.loads(rows_json)
    except Exception:
        from django.shortcuts import redirect
        return redirect("admin_portal:staff_import")

    created, skipped = _do_import_from_rows(rows)

    from .csv_import import to_results_csv
    import base64 as _b64
    results_csv = to_results_csv(created)
    results_csv_b64 = _b64.b64encode(results_csv.encode()).decode()

    from audit.models import AuditLog
    from audit.utils import audit
    audit(request, AuditLog.Action.CREATE,
          description=f"bulk staff import: {len(created)} created, {len(skipped)} skipped")

    return render(request, "admin_portal/staff_import_results.html", {
        "created": created,
        "skipped": skipped,
        "results_csv_b64": results_csv_b64,
    })


def staff_import_download(request):
    """Download results CSV."""
    resp = _require_admin(request)
    if resp:
        return resp

    import base64 as _b64
    from django.http import HttpResponse

    data_b64 = request.GET.get("data", "")
    try:
        csv_content = _b64.b64decode(data_b64).decode()
    except Exception:
        csv_content = "Error decoding CSV"

    response = HttpResponse(csv_content, content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="staff_import_results.csv"'
    return response


def _do_import_from_rows(rows):
    """Revalidate imported rows server-side and create pending personnel atomically."""
    from .csv_import import create_staff_from_rows
    if not isinstance(rows, list):
        return [], []
    valid_rows = [dict(row, _row_number=row.get("row_number")) for row in rows if isinstance(row, dict)]
    return create_staff_from_rows(valid_rows)


def about_view(request):
    """About page for admin portal."""
    return render(request, "admin_portal/about.html")
