"""
Serializers for patient authentication (Option A: nurse-first signup).

Signup flow:
  Patient enters phone + password + patient_code (from printed card)
  -> system verifies phone matches the record
  -> sends OTP via SMS
  -> patient enters OTP -> account activated
"""
from rest_framework import serializers

from .models import Patient


def _normalize_phone(value):
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if digits.startswith("237") and len(digits) > 3:
        digits = digits[3:]
    if digits.startswith("0") and len(digits) > 1:
        digits = digits[1:]
    return digits


class PatientSignupSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=40)
    password = serializers.CharField(write_only=True, min_length=8)
    patient_code = serializers.CharField(max_length=20)

    def validate_phone(self, value):
        digits = _normalize_phone(value)
        if len(digits) != 9 or not digits.startswith("6"):
            raise serializers.ValidationError(
                "Enter a 9-digit Cameroon number (e.g., 677112233)."
            )
        return digits

    def validate(self, data):
        phone = data["phone"]
        patient_code = data["patient_code"].strip().upper()

        try:
            patient = Patient.objects.get(patient_code=patient_code)
        except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
            raise serializers.ValidationError({
                "patient_code": "No record found with that patient code. "
                                "Check the code on your printed card."
            })

        # Phone must match the record on file
        if patient.phone != phone:
            raise serializers.ValidationError({
                "phone": "This phone number does not match our records for this patient. "
                         "Please visit the clinic to update your phone on file."
            })

        # Already registered?
        if patient.portal_verified_at:
            raise serializers.ValidationError({
                "patient_code": "This account is already registered. "
                                "Try logging in, or use 'Forgot password'."
            })

        data["patient"] = patient
        return data


class PatientVerifyOTPSerializer(serializers.Serializer):
    challenge = serializers.UUIDField()
    phone = serializers.CharField(max_length=40)
    otp = serializers.CharField(max_length=6)

    def validate_phone(self, value):
        return _normalize_phone(value)

    def validate(self, data):
        phone = data["phone"]
        otp = data["otp"]

        try:
            patient = Patient.objects.get(phone=phone)
        except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
            raise serializers.ValidationError({"otp": "Invalid or expired code."})

        if not patient.verify_otp(otp, challenge=data["challenge"]):
            raise serializers.ValidationError({"otp": "Invalid or expired code."})

        data["patient"] = patient
        return data


class PatientLoginSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=40)
    password = serializers.CharField(write_only=True)

    def validate_phone(self, value):
        return _normalize_phone(value)

    def validate(self, data):
        phone = data["phone"]
        password = data["password"]

        try:
            patient = Patient.objects.get(phone=phone)
        except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
            raise serializers.ValidationError({"phone": "Invalid credentials."})

        if not patient.portal_verified_at or not patient.portal_password_hash:
            raise serializers.ValidationError({
                "phone": "This account is not yet registered. "
                         "Please sign up using your patient code."
            })

        if not patient.check_portal_password(password):
            raise serializers.ValidationError({"phone": "Invalid credentials."})

        data["patient"] = patient
        return data


class PatientPasswordResetRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=40)

    def validate_phone(self, value):
        return _normalize_phone(value)


class PatientPasswordResetConfirmSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=40)
    otp = serializers.CharField(max_length=6)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_phone(self, value):
        return _normalize_phone(value)

    def validate(self, data):
        phone = data["phone"]
        otp = data["otp"]

        try:
            patient = Patient.objects.get(phone=phone)
        except (Patient.DoesNotExist, Patient.MultipleObjectsReturned):
            raise serializers.ValidationError({"otp": "Invalid or expired code."})

        if not patient.verify_otp(otp, "reset", data["new_password"]):
            raise serializers.ValidationError({"otp": "Invalid or expired code."})

        data["patient"] = patient
        return data
