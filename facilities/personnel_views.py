from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect
from facilities.models import Facility
from accounts.models import Staff
from common.permissions import test_mode
from common.i18n import t

User = get_user_model()


def facility_ui_status(f):
    """Return approved | pending | blocked based on real fields."""
    if f.is_active and f.approved_at is not None:
        return "approved"
    if f.approved_at is None:
        return "pending"
    return "blocked"


def _all_facilities_with_status():
    items = list(Facility.objects.all().order_by("name"))
    for f in items:
        f.ui_status = facility_ui_status(f)
    return items


def _facility_context():
    items = _all_facilities_with_status()
    return {
        "facilities": items,
        "approved_facilities": [f for f in items if f.ui_status == "approved"],
        "pending_facilities": [f for f in items if f.ui_status == "pending"],
        "blocked_facilities": [f for f in items if f.ui_status == "blocked"],
    }


def personnel_login(request):
    ctx = _facility_context()
    facilities = ctx["facilities"]
    selected_status = ""
    selected_label = ""

    if request.method == "POST":
        d = request.POST
        facility_id = d.get("facility", "").strip()
        email = d.get("email", "").strip().lower()
        password = d.get("password", "")
        errors = []

        facility = Facility.objects.filter(pk=facility_id).first() if facility_id.isdecimal() and len(facility_id) <= 10 else None
        if facility is None:
            errors.append(t("staff.login_select_facility"))
        else:
            status = facility_ui_status(facility)
            selected_status = status
            selected_label = f"{facility.name} ({facility.code})"

            if status == "pending":
                errors.append(
                    t("staff.login_pending_prefix") + " " + selected_label + ". " + t("staff.login_pending_suffix")
                )
                facility = None
            elif status == "blocked":
                errors.append(
                    t("staff.login_blocked_prefix") + " " + selected_label + ". " + t("staff.login_blocked_suffix")
                )
                facility = None

        user = None
        if email:
            user = (
                User.objects.filter(email__iexact=email).first()
                or User.objects.filter(username__iexact=email).first()
            )

        if facility is not None:
            if user is None:
                errors.append(t("owner.login_error"))
            else:
                auth_user = authenticate(request, username=user.username, password=password)
                if auth_user is None:
                    errors.append(t("owner.login_error"))
                else:
                    staff = Staff.objects.filter(user=auth_user, facility=facility).first()
                    if staff is None or staff.approval_pending or (staff.credential_review_required and (not staff.credential_verified_at or not staff.credential_verified_by_id)) or staff.is_test_data != test_mode(auth_user) or facility.is_test_data != test_mode(auth_user):
                        errors.append(t("staff.login_wrong_facility"))
                    else:
                        auth_login(request, auth_user)
                        return redirect("owner_dashboard") if staff.role in ("owner", "manager") else redirect("home")

        return render(
            request,
            "staff/personnel/login.html",
            {
                "facilities": facilities,
                "approved_facilities": ctx["approved_facilities"],
                "pending_facilities": ctx["pending_facilities"],
                "blocked_facilities": ctx["blocked_facilities"],
                "selected_status": selected_status,
                "selected_label": selected_label,
                "errors": errors,
                "data": d,
            },
        )

    return render(
        request,
        "staff/personnel/login.html",
        {
            "facilities": facilities,
            "approved_facilities": ctx["approved_facilities"],
            "pending_facilities": ctx["pending_facilities"],
            "blocked_facilities": ctx["blocked_facilities"],
            "selected_status": "",
            "selected_label": "",
            "data": {},
        },
    )
