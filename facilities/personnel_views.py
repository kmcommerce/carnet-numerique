from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect
from facilities.models import Facility
from accounts.models import Staff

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

        facility = Facility.objects.filter(pk=facility_id).first() if facility_id else None
        if facility is None:
            errors.append("Please select a facility.")
        else:
            status = facility_ui_status(facility)
            selected_status = status
            selected_label = f"{facility.name} ({facility.code})"

            if status == "pending":
                errors.append(
                    f"Pending approval (sign-in locked): {selected_label}. "
                    "You will be able to sign in once an administrator approves it."
                )
                facility = None
            elif status == "blocked":
                errors.append(
                    f"Facility blocked (sign-in locked): {selected_label}. "
                    "This facility has been deactivated by an administrator."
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
                errors.append("Invalid email or password.")
            else:
                auth_user = authenticate(request, username=user.username, password=password)
                if auth_user is None:
                    errors.append("Invalid email or password.")
                else:
                    staff = Staff.objects.filter(user=auth_user, facility=facility).first()
                    if staff is None:
                        errors.append("This account is not registered at the selected facility.")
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
