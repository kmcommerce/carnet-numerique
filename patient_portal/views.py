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
            error = "Please fill in all fields."
        elif password != password2:
            error = "Passwords do not match."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."
        else:
            try:
                patient = Patient.objects.get(patient_code=patient_code)
            except Patient.DoesNotExist:
                patient = None
                error = "No patient found with that code. Check the code on your card."

            if patient:
                if patient.phone != digits:
                    error = "Phone does not match our records for this patient. Visit the clinic to update your phone."
                elif patient.portal_password_hash:
                    error = "This account is already registered. Try logging in."
                else:
                    # Set password and generate OTP
                    patient.set_portal_password(password)
                    otp = patient.generate_otp()

                    from common.sms import send_sms
                    message = f"Carnet Numerique: your verification code is {otp}. Valid 10 minutes."
                    send_sms(patient.phone, message)

                    # Store patient_id in session for the OTP verify step
                    request.session["signup_patient_id"] = patient.id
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
    except Patient.DoesNotExist:
        request.session.pop("signup_patient_id", None)
        return redirect("patient_portal:signup")

    error = None

    if request.method == "POST":
        otp = (request.POST.get("otp") or "").strip()

        if not otp:
            error = "Please enter the 6-digit code."
        elif not patient.verify_otp(otp):
            error = "Invalid or expired code. Try again or resend."
        else:
            # Success: clear OTP, mark session as logged in, remove signup flag
            patient.portal_otp_hash = ""
            patient.portal_otp_expires_at = None
            patient.save(update_fields=["portal_otp_hash", "portal_otp_expires_at"])

            request.session["patient_id"] = patient.id
            request.session.pop("signup_patient_id", None)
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
    except Patient.DoesNotExist:
        return redirect("patient_portal:signup")

    otp = patient.generate_otp()
    from common.sms import send_sms
    message = f"Carnet Numerique: your verification code is {otp}. Valid 10 minutes."
    send_sms(patient.phone, message)

    from django.contrib import messages
    messages.info(request, "A new code has been sent to your phone.")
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
            error = "Please enter your phone number."
        else:
            try:
                patient = Patient.objects.get(phone=digits)
            except Patient.DoesNotExist:
                patient = None

            if patient:
                # Generate OTP and send via SMS
                otp = patient.generate_otp()
                from common.sms import send_sms
                message = f"Carnet Numerique: your password reset code is {otp}. Valid 10 minutes."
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
    except Patient.DoesNotExist:
        request.session.pop("reset_patient_id", None)
        return redirect("patient_portal:forgot_password")

    error = None

    if request.method == "POST":
        otp = (request.POST.get("otp") or "").strip()
        password = request.POST.get("password") or ""
        password2 = request.POST.get("password2") or ""

        if not otp or not password:
            error = "Please fill in all fields."
        elif password != password2:
            error = "Passwords do not match."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."
        elif not patient.verify_otp(otp):
            error = "Invalid or expired code."
        else:
            # Success: update password, clear OTP, set session
            patient.set_portal_password(password)
            patient.portal_otp_hash = ""
            patient.portal_otp_expires_at = None
            patient.save(update_fields=["portal_otp_hash", "portal_otp_expires_at"])

            request.session.pop("reset_patient_id", None)
            request.session["patient_id"] = patient.id

            from django.contrib import messages
            messages.success(request, "Password reset. You are now logged in.")
            return redirect("patient_portal:dashboard")

    return render(request, "patient_portal/reset_password.html", {
        "patient": patient,
        "error": error,
    })


def about_view(request):
    """About Us page for patient portal."""
    return render(request, "patient_portal/about.html")
