"""
Admin Portal — management UI for clinic administrators.
Access restricted to is_staff=True users.
"""
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from facilities.models import Facility, Region
from visits.models import Visit
from patients.models import Patient as PatientModel
from accounts.models import Staff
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

        errors = []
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
            is_active=is_test,  # auto-approve in test mode; pending otherwise
        )
        if hasattr(Facility, "is_test_data"):
            create_kwargs["is_test_data"] = is_test
        if is_test:
            if hasattr(Facility, "approved_at"):
                create_kwargs["approved_at"] = timezone.now()
            if hasattr(Facility, "approved_by"):
                create_kwargs["approved_by"] = request.user

        f = Facility.objects.create(**create_kwargs)

        from audit.models import AuditLog
        from audit.utils import audit
        audit(
            request,
            AuditLog.Action.CREATE,
            description=(
                f"created facility {code} "
                f"({'auto-approved, test data' if is_test else 'pending approval'})"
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

    facility = Facility.objects.get(id=facility_id)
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
        if not facility_id:
            errors.append("Facility is required.")
        if not role:
            errors.append("Role is required.")

        if errors:
            return render(request, "admin_portal/staff_create.html", {
                "errors": errors,
                "facilities": FacilityModel.objects.order_by("name"),
                "roles": Staff.Role.choices,
            })

        import secrets
        temp_password = secrets.token_urlsafe(12)

        user = User.objects.create_user(
            username=username, email=email, password=temp_password,
            first_name=first_name, last_name=last_name,
            is_staff=True, is_active=True,
        )

        facility = FacilityModel.objects.get(id=facility_id)
        is_test = _is_in_test_mode(request)
        Staff.objects.create(
            user=user,
            full_name=f"{first_name} {last_name}",
            facility=facility,
            role=role,
            is_test_data=is_test,
        )

        from audit.models import AuditLog
        from audit.utils import audit
        audit(request, AuditLog.Action.CREATE, description=f"created staff {username}")

        return render(request, "admin_portal/staff_created.html", {
            "user": user, "temp_password": temp_password, "facility": facility,
        })

    return render(request, "admin_portal/staff_create.html", {
        "facilities": FacilityModel.objects.order_by("name"),
        "roles": Staff.Role.choices,
    })


def staff_edit(request, user_id):
    resp = _require_admin(request)
    if resp:
        return resp

    User = get_user_model()
    user = User.objects.get(id=user_id)

    if request.method == "POST":
        user.first_name = request.POST.get("first_name", user.first_name)
        user.last_name = request.POST.get("last_name", user.last_name)
        user.email = request.POST.get("email", user.email)
        user.save()

        try:
            staff = user.staff_profile
            staff.full_name = f"{user.first_name} {user.last_name}"
            staff.facility_id = request.POST.get("facility") or staff.facility_id
            staff.role = request.POST.get("role") or staff.role
            staff.save()
        except Staff.DoesNotExist:
            pass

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
        if staff and staff.approval_pending:
            facility = FacilityModel.objects.select_for_update().get(pk=staff.facility_id)
            if not facility.is_active or not facility.approved_at:
                messages.error(request, t("owner.approve_facility_first"))
                return redirect("admin_portal:staff_list")
            staff.approval_pending = False
            staff.save(update_fields=["approval_pending"])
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
            user.staff_profile.facility = facility
            user.staff_profile.save()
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
    """Create staff from validated rows. Returns (created, skipped)."""
    import secrets
    from django.contrib.auth import get_user_model
    User = get_user_model()

    created = []
    skipped = []

    for row in rows:
        if row.get("errors"):
            skipped.append({
                "row_number": row.get("row_number"),
                "username": row.get("username", ""),
                "errors": row["errors"],
            })
            continue

        temp_password = secrets.token_urlsafe(12)
        is_manager = (row["role"] == "manager")

        try:
            user = User.objects.create_user(
                username=row["username"],
                email=row.get("email", ""),
                password=temp_password,
                first_name=row["first_name"],
                last_name=row["last_name"],
                is_staff=is_manager,
                is_active=True,
            )

            facility = FacilityModel.objects.get(code=row["facility_code"])
            Staff.objects.create(
                user=user,
                full_name=f"{row['first_name']} {row['last_name']}",
                facility=facility,
                role=row["role"],
            )

            created.append({
                "row_number": row.get("row_number"),
                "username": row["username"],
                "full_name": f"{row['first_name']} {row['last_name']}",
                "facility_code": row["facility_code"],
                "role": row["role"],
                "temp_password": temp_password,
            })
        except Exception as e:
            skipped.append({
                "row_number": row.get("row_number"),
                "username": row.get("username", ""),
                "errors": [str(e)],
            })

    return created, skipped


def about_view(request):
    """About page for admin portal."""
    return render(request, "admin_portal/about.html")
