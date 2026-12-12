"""
Patient web portal views.
Session-based auth: on successful login, set request.session["patient_id"].
"""
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from patients.models import Patient


def _current_patient(request):
    patient_id = request.session.get("patient_id")
    if not patient_id:
        return None
    try:
        return Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        request.session.flush()
        return None


def _require_patient(request):
    patient = _current_patient(request)
    if not patient:
        return None, redirect("patient_portal:login")
    return patient, None


@require_http_methods(["GET", "POST"])
def login_view(request):
    if _current_patient(request):
        return redirect("patient_portal:dashboard")

    error = None
    phone_value = ""

    if request.method == "POST":
        phone = (request.POST.get("phone") or "").strip()
        password = request.POST.get("password") or ""
        phone_value = phone

        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits.startswith("237") and len(digits) > 3:
            digits = digits[3:]
        if digits.startswith("0") and len(digits) > 1:
            digits = digits[1:]

        if not digits or not password:
            error = "Please enter both phone and password."
        else:
            try:
                patient = Patient.objects.get(phone=digits)
            except Patient.DoesNotExist:
                patient = None
                error = "Invalid phone or password."

            if patient:
                if not patient.portal_password_hash:
                    error = "This account is not yet registered. Please sign up first."
                elif not patient.check_portal_password(password):
                    error = "Invalid phone or password."
                else:
                    request.session["patient_id"] = patient.id
                    return redirect("patient_portal:dashboard")

    return render(request, "patient_portal/login.html", {
        "error": error,
        "phone_value": phone_value,
    })


@require_http_methods(["GET", "POST"])
def logout_view(request):
    request.session.flush()
    return redirect("patient_portal:login")


def dashboard(request):
    patient, resp = _require_patient(request)
    if resp:
        return resp
    return render(request, "patient_portal/dashboard.html", {"patient": patient})
