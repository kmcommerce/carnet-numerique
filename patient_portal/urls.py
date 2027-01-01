from django.urls import path
from . import views

app_name = "patient_portal"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("medications/<int:visit_id>/", views.medication_record, name="medication_record"),
    path("qr/", views.qr_page, name="qr"),
    path("about/", views.about_view, name="about"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("signup/", views.signup_view, name="signup"),
    path("verify-otp/", views.verify_otp_view, name="verify_otp"),
    path("resend-otp/", views.resend_otp_view, name="resend_otp"),
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("reset-password/", views.reset_password_view, name="reset_password"),
]
