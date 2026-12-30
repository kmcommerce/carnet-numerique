"""
Patient authentication API endpoints (Option A: nurse-first signup).
"""
import base64
from io import BytesIO

import qrcode
from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from common.sms import send_sms
from .auth_serializers import (
    PatientSignupSerializer,
    PatientVerifyOTPSerializer,
    PatientLoginSerializer,
    PatientPasswordResetRequestSerializer,
    PatientPasswordResetConfirmSerializer,
)
from .models import Patient
from .serializers import PatientSerializer


def _issue_jwt(patient):
    """
    Issue JWT-like signed tokens for a patient.
    We use Django's signing module (no DRF simplejwt User dependency).
    """
    from django.core.signing import TimestampSigner
    signer = TimestampSigner()
    token = signer.sign(f"patient:{patient.id}:{patient.portal_auth_version}")
    return {
        "token": token,
        "patient_code": patient.patient_code,
        "first_name": patient.first_name,
        "last_name": patient.last_name,
    }


def _patient_from_token(token):
    """Verify a signed token and return the Patient, or None."""
    from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
    signer = TimestampSigner()
    try:
        value = signer.unsign(token, max_age=60 * 60 * 24 * 7)  # 7 days
    except (BadSignature, SignatureExpired):
        return None

    if not value.startswith("patient:"):
        return None

    try:
        _, raw_id, raw_version = value.split(":")
        patient_id, version = int(raw_id), int(raw_version)
    except (IndexError, ValueError):
        return None

    try:
        return Patient.objects.get(id=patient_id, portal_verified_at__isnull=False, portal_auth_version=version)
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
        return None


def _extract_bearer_token(request):
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if not header.startswith("Bearer "):
        return None
    return header[7:].strip()


@api_view(["POST"])
@permission_classes([AllowAny])
def signup(request):
    """Patient signup: phone + password + patient_code → sends OTP via SMS."""
    serializer = PatientSignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    patient = data["patient"]

    # Set hashed password


    # Generate OTP and send via SMS
    otp = patient.generate_otp("signup", data["password"])
    if not otp:
        return Response({"detail": "Wait before requesting another code."}, status=429)
    message = f"Carnet Numerique: your verification code is {otp}. Valid 10 minutes."
    sms_sent = send_sms(patient.phone, message)
    if not sms_sent:
        return Response({"detail": "Verification delivery unavailable. Retry later."}, status=503)

    return Response({
        "message": "Enter the verification code sent to your phone to activate your account.",
        "sms_sent": sms_sent,
        "challenge": str(patient.portal_otp_challenge),
        "phone_masked": f"{patient.phone[:2]}****{patient.phone[-2:]}",
    }, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
def verify_otp(request):
    """Verify OTP → returns a signed token (logged in)."""
    serializer = PatientVerifyOTPSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    patient = serializer.validated_data["patient"]

    # Clear OTP after successful verification

    token_data = _issue_jwt(patient)
    return Response({
        "message": "Account verified.",
        "token": token_data["token"],
        "patient": {
            "patient_code": patient.patient_code,
            "first_name": patient.first_name,
            "last_name": patient.last_name,
        },
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    """Patient login: phone + password → returns signed token."""
    serializer = PatientLoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    patient = serializer.validated_data["patient"]

    token_data = _issue_jwt(patient)
    return Response({
        "token": token_data["token"],
        "patient": {
            "patient_code": patient.patient_code,
            "first_name": patient.first_name,
            "last_name": patient.last_name,
        },
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([AllowAny])
def request_password_reset(request):
    """Request password reset via SMS OTP. Always returns generic success."""
    serializer = PatientPasswordResetRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    phone = serializer.validated_data["phone"]

    try:
        patient = Patient.objects.get(phone=phone)
        otp = patient.generate_otp("reset")
        if not otp:
            return Response({"message": "If registered, a reset code will be sent."})
        message = f"Carnet Numerique: your password reset code is {otp}. Valid 10 minutes."
        send_sms(patient.phone, message)
    except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
        # Don't leak whether the phone exists
        pass

    return Response({
        "message": "If this phone is registered, you will receive a reset code by SMS.",
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([AllowAny])
def confirm_password_reset(request):
    """Confirm password reset with OTP + new password."""
    serializer = PatientPasswordResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    patient = data["patient"]


    return Response({
        "message": "Password reset successful. You can now log in.",
    }, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def me(request):
    """Patient views their own record."""
    token = _extract_bearer_token(request)
    patient = _patient_from_token(token) if token else None
    if not patient:
        return Response({"error": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

    serializer = PatientSerializer(patient)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def me_qr(request):
    """Patient gets their QR code as a PNG image."""
    token = _extract_bearer_token(request)
    patient = _patient_from_token(token) if token else None
    if not patient:
        return Response({"error": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

    qr = qrcode.QRCode(version=None, box_size=10, border=4)
    qr.add_data(str(patient.qr_token))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")
