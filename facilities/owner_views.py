import re
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import render, redirect
from django.utils import timezone
from facilities.models import Facility
from accounts.models import Staff

User = get_user_model()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _gen_code(name, attempt=0):
    base = re.sub(r"[^A-Z0-9]", "-", name.upper())[:12].strip("-") or "FAC"
    return base if attempt == 0 else f"{base}-{attempt + 1}"


def owner_register(request):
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

        if not full_name:
            errors.append("Full name is required.")
        if not email:
            errors.append("Email is required.")
        elif not EMAIL_RE.match(email):
            errors.append("Enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if not facility_name:
            errors.append("Facility name is required.")
        if email and EMAIL_RE.match(email):
            if (User.objects.filter(email__iexact=email).exists()
                    or User.objects.filter(username__iexact=email).exists()):
                errors.append("This email is already registered.")

        if errors:
            return render(request, "staff/owner/register.html", {"errors": errors, "data": d})

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name,
            )
            code = None
            for i in range(5):
                candidate = _gen_code(facility_name, i)
                if not Facility.objects.filter(code=candidate).exists():
                    code = candidate
                    break
            if code is None:
                code = f"FAC-{int(timezone.now().timestamp())}"

            facility = Facility.objects.create(
                name=facility_name,
                code=code,
                phone=facility_phone,
                quartier=quartier,
                city=city,
                region=region,
                landmark=landmark,
                is_active=False,
                is_test_data=False,
            )
            Staff.objects.create(
                user=user,
                full_name=full_name,
                facility=facility,
                role="owner",
                is_test_data=False,
            )

        request.session["owner_email"] = email
        return redirect("owner_pending")

    return render(request, "staff/owner/register.html", {"data": {}})


def owner_pending(request):
    email = request.session.get("owner_email", "")
    facility = None
    if email:
        facility = (
            Facility.objects.filter(
                staff_members__user__email__iexact=email,
                staff_members__role="owner",
            )
            .order_by("-created_at")
            .first()
        )
    return render(request, "staff/owner/pending.html", {"facility": facility, "email": email})
