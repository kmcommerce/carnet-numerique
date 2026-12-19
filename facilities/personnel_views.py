from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect
from facilities.models import Facility
from accounts.models import Staff

User = get_user_model()


def personnel_login(request):
    approved = Facility.objects.filter(
        is_active=True, approved_at__isnull=False
    ).order_by("name")
    pending = Facility.objects.filter(is_active=False).order_by("name")

    if request.method == "POST":
        d = request.POST
        facility_id = d.get("facility", "").strip()
        email = d.get("email", "").strip().lower()
        password = d.get("password", "")
        errors = []

        facility = Facility.objects.filter(pk=facility_id).first() if facility_id else None

        if facility is None:
            errors.append("Please select a facility.")
        elif not (facility.is_active and facility.approved_at is not None):
            errors.append(
                f"Facility “{facility.name}” is pending administrator approval. "
                "You will be able to sign in once it is approved."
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
                        pending_staff = (
                            Staff.objects.filter(user=auth_user, facility__is_active=False)
                            .select_related("facility")
                            .first()
                        )
                        if pending_staff:
                            errors.append(
                                f"Your facility “{pending_staff.facility.name}” is pending "
                                "administrator approval. You will be able to sign in once approved."
                            )
                        else:
                            errors.append("This account is not registered at the selected facility.")
                    else:
                        auth_login(request, auth_user)
                        return redirect("owner_dashboard") if staff.role == "owner" else redirect("home")

        return render(
            request,
            "staff/personnel/login.html",
            {"facilities": approved, "pending_facilities": pending, "errors": errors, "data": d},
        )

    return render(
        request,
        "staff/personnel/login.html",
        {"facilities": approved, "pending_facilities": pending, "data": {}},
    )
