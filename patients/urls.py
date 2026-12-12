from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import PatientViewSet
from . import auth_views

router = DefaultRouter()
router.register(r"patients", PatientViewSet, basename="patient")

urlpatterns = [
    # Patient self-service auth (separate from staff API)
    path("patients/auth/signup/", auth_views.signup, name="patient_signup"),
    path("patients/auth/verify-otp/", auth_views.verify_otp, name="patient_verify_otp"),
    path("patients/auth/login/", auth_views.login, name="patient_login"),
    path("patients/auth/request-password-reset/", auth_views.request_password_reset, name="patient_request_password_reset"),
    path("patients/auth/confirm-password-reset/", auth_views.confirm_password_reset, name="patient_confirm_password_reset"),
    path("patients/me/", auth_views.me, name="patient_me"),
    path("patients/me/qr/", auth_views.me_qr, name="patient_me_qr"),
] + router.urls
