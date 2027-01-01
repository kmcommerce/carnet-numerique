"""
Patient web portal views.
Session-based auth: on successful login, set request.session["patient_id"].
"""
from common.i18n import t
from django.shortcuts import redirect, render, get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from patients.models import Patient


def _current_patient(request):
    patient_id = request.session.get("patient_id")
    if not patient_id:
        return None
    try:
        return Patient.objects.get(id=patient_id, portal_verified_at__isnull=False, portal_auth_version=request.session.get("patient_auth_version"))
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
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
            error = t("err.login_both")
        else:
            try:
                patient = Patient.objects.get(phone=digits)
            except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
                patient = None
                error = t("err.login_invalid")

            if patient:
                if not patient.portal_verified_at or not patient.portal_password_hash:
                    error = t("err.login_not_registered")
                elif not patient.check_portal_password(password):
                    error = t("err.login_invalid")
                else:
                    request.session.cycle_key()
                    request.session["patient_id"] = patient.id
                    request.session["patient_auth_version"] = patient.portal_auth_version
                    return redirect("patient_portal:dashboard")

    return render(request, "patient_portal/login.html", {
        "error": error,
        "phone_value": phone_value,
    })


@require_http_methods(["GET", "POST"])
def logout_view(request):
    request.session.flush()
    return redirect("patient_portal:login")


@never_cache
def dashboard(request):
    patient, resp = _require_patient(request)
    if resp:
        return resp
    from visits.models import Visit
    from prescriptions.models import Prescription
    from django.db.models import Exists, OuterRef
    from labs.models import LabResult
    from vaccinations.models import Vaccination
    from config.views import _patient_qr_data_uri
    visits = Visit.objects.filter(patient=patient, is_test_data=patient.is_test_data)
    return render(request, "patient_portal/dashboard.html", {
        "patient": patient, "qr_data_uri": _patient_qr_data_uri(patient),
        "visits": visits.annotate(has_medications=Exists(Prescription.objects.filter(visit_id=OuterRef("pk"), is_test_data=patient.is_test_data))).select_related("facility").order_by("-visit_date")[:30],
        "prescriptions": Prescription.objects.filter(visit__in=visits, is_test_data=patient.is_test_data).select_related("visit").order_by("-created_at")[:30],
        "lab_results": LabResult.objects.filter(visit__in=visits, is_test_data=patient.is_test_data).select_related("visit").order_by("-created_at")[:30],
        "vaccinations": Vaccination.objects.filter(patient=patient, visit__in=visits, is_test_data=patient.is_test_data).order_by("-date_given")[:30],
    })


@never_cache
@require_http_methods(["GET"])
def medication_record(request, visit_id):
    """Read-only patient-owned record, not a legally verified electronic prescription."""
    patient, response = _require_patient(request)
    if response:
        return response
    from visits.models import Visit
    from prescriptions.models import Prescription
    visit = get_object_or_404(Visit.objects.select_related("facility", "staff"),
                              pk=visit_id, patient=patient, is_test_data=patient.is_test_data)
    medications = Prescription.objects.filter(visit=visit, is_test_data=patient.is_test_data).order_by("pk")
    if not medications.exists():
        from django.http import Http404
        raise Http404
    return render(request, "patient_portal/medication_record.html", {
        "visit": visit, "patient": patient, "medications": medications,
    })


# ============================================================
# Signup + OTP verification (Option A: nurse-first)
# ============================================================

@require_http_methods(["GET", "POST"])
def signup_view(request):
    """Patient signup: phone + password + patient_code."""
    if _current_patient(request):
        return redirect("patient_portal:dashboard")

    error = None
    phone_value = ""
    code_value = ""

    if request.method == "POST":
        phone = (request.POST.get("phone") or "").strip()
        password = request.POST.get("password") or ""
        password2 = request.POST.get("password2") or ""
        patient_code = (request.POST.get("patient_code") or "").strip().upper()
        phone_value = phone
        code_value = patient_code

        # Normalize phone
        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits.startswith("237") and len(digits) > 3:
            digits = digits[3:]
        if digits.startswith("0") and len(digits) > 1:
            digits = digits[1:]

        if not digits or not password or not patient_code:
            error = t("err.fill_all")
        elif password != password2:
            error = t("err.pw_mismatch")
        elif len(password) < 8:
            error = t("err.pw_short")
        else:
            try:
                patient = Patient.objects.get(patient_code=patient_code)
            except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
                patient = None
                error = t("err.signup_no_patient")

            if patient:
                if patient.phone != digits:
                    error = t("err.signup_phone_mismatch")
                elif patient.portal_verified_at:
                    error = t("err.signup_already")
                else:
                    # Set password and generate OTP
                    otp = patient.generate_otp("signup", password)
                    if not otp:
                        return render(request, "patient_portal/signup.html", {"error": t("err.sms_wait"), "phone_value": phone_value, "code_value": code_value})

                    from common.sms import send_sms
                    message = t("sms_otp_signup", code=otp)
                    if not send_sms(patient.phone, message):
                        return render(request, "patient_portal/signup.html", {"error": t("err.sms_delivery"), "phone_value": phone_value, "code_value": code_value})

                    # Store patient_id in session for the OTP verify step
                    request.session["signup_patient_id"] = patient.id
                    request.session["signup_challenge"] = str(patient.portal_otp_challenge)
                    return redirect("patient_portal:verify_otp")

    return render(request, "patient_portal/signup.html", {
        "error": error,
        "phone_value": phone_value,
        "code_value": code_value,
    })


@require_http_methods(["GET", "POST"])
def verify_otp_view(request):
    """Patient enters OTP to complete signup."""
    patient_id = request.session.get("signup_patient_id")
    if not patient_id:
        return redirect("patient_portal:signup")

    try:
        patient = Patient.objects.get(id=patient_id)
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
        request.session.pop("signup_patient_id", None)
        return redirect("patient_portal:signup")

    error = None

    if request.method == "POST":
        otp = (request.POST.get("otp") or "").strip()

        if not otp:
            error = t("err.otp_required")
        elif not request.session.get("signup_challenge") or not patient.verify_otp(otp, challenge=request.session["signup_challenge"]):
            error = t("err.otp_invalid_resend")
        else:
            # Success: clear OTP, mark session as logged in, remove signup flag

            request.session.cycle_key()
            request.session["patient_id"] = patient.id
            request.session["patient_auth_version"] = patient.portal_auth_version
            request.session.pop("signup_patient_id", None)
            request.session.pop("signup_challenge", None)
            return redirect("patient_portal:dashboard")

    return render(request, "patient_portal/verify_otp.html", {
        "patient": patient,
        "error": error,
    })


@require_http_methods(["POST"])
def resend_otp_view(request):
    """Resend OTP for signup."""
    patient_id = request.session.get("signup_patient_id")
    if not patient_id:
        return redirect("patient_portal:signup")

    try:
        patient = Patient.objects.get(id=patient_id)
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
        return redirect("patient_portal:signup")

    otp = patient.generate_otp(challenge=request.session.get("signup_challenge"))
    if not otp:
        return redirect("patient_portal:verify_otp")
    from common.sms import send_sms
    message = t("sms_otp_resend", code=otp)
    request.session["signup_challenge"] = str(patient.portal_otp_challenge)
    if not send_sms(patient.phone, message):
        from django.contrib import messages
        messages.error(request, t("err.sms_delivery"))
        return redirect("patient_portal:verify_otp")

    from django.contrib import messages
    messages.info(request, t("msg.otp_sent"))
    return redirect("patient_portal:verify_otp")


def qr_page(request):
    """Full-screen QR code for clinic check-in."""
    patient, resp = _require_patient(request)
    if resp:
        return resp

    import base64
    from io import BytesIO
    import qrcode
    qr = qrcode.QRCode(version=None, box_size=12, border=2)
    qr.add_data(str(patient.qr_token))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    qr_data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    return render(request, "patient_portal/qr.html", {
        "patient": patient,
        "qr_data_uri": qr_data_uri,
    })


# ============================================================
# Password reset (SMS OTP)
# ============================================================

@require_http_methods(["GET", "POST"])
def forgot_password_view(request):
    """Patient requests password reset via SMS OTP."""
    error = None
    phone_value = ""

    if request.method == "POST":
        phone = (request.POST.get("phone") or "").strip()
        phone_value = phone

        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits.startswith("237") and len(digits) > 3:
            digits = digits[3:]
        if digits.startswith("0") and len(digits) > 1:
            digits = digits[1:]

        if not digits:
            error = t("err.phone_required")
        else:
            try:
                patient = Patient.objects.get(phone=digits)
            except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
                patient = None

            if patient:
                # Generate OTP and send via SMS
                otp = patient.generate_otp("reset")
                from common.sms import send_sms
                message = t("sms_otp_reset", code=otp)
                if otp:
                    send_sms(patient.phone, message)

                # Store in session for confirm step
                request.session["reset_patient_id"] = patient.id
                return redirect("patient_portal:reset_password")

            # Always redirect to reset page (don't leak whether phone exists)
            request.session["reset_phone"] = digits
            return redirect("patient_portal:reset_password")

    return render(request, "patient_portal/forgot_password.html", {
        "error": error,
        "phone_value": phone_value,
    })


@require_http_methods(["GET", "POST"])
def reset_password_view(request):
    """Patient enters OTP + new password."""
    patient_id = request.session.get("reset_patient_id")
    if not patient_id:
        return redirect("patient_portal:forgot_password")

    try:
        patient = Patient.objects.get(id=patient_id)
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
        request.session.pop("reset_patient_id", None)
        return redirect("patient_portal:forgot_password")

    error = None

    if request.method == "POST":
        otp = (request.POST.get("otp") or "").strip()
        password = request.POST.get("password") or ""
        password2 = request.POST.get("password2") or ""

        if not otp or not password:
            error = t("err.fill_all")
        elif password != password2:
            error = t("err.pw_mismatch")
        elif len(password) < 8:
            error = t("err.pw_short")
        elif not patient.verify_otp(otp, "reset", password):
            error = t("err.otp_invalid")
        else:
            # Success: update password, clear OTP, set session

            request.session.pop("reset_patient_id", None)
            request.session.cycle_key()
            request.session["patient_id"] = patient.id
            request.session["patient_auth_version"] = patient.portal_auth_version

            from django.contrib import messages
            messages.success(request, t("msg.reset_success"))
            return redirect("patient_portal:dashboard")

    return render(request, "patient_portal/reset_password.html", {
        "patient": patient,
        "error": error,
    })


def about_view(request):
    """About Us page for patient portal."""
    return render(request, "patient_portal/about.html")
