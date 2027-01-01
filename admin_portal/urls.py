from django.urls import path
from . import views
from analytics import mefs_views

app_name = "admin_portal"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("about/", views.about_view, name="about"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    path("owners/", views.owner_list, name="owner_list"),
    path("owners/<int:owner_id>/approve/", views.owner_approve, name="owner_approve"),

    # Staff management
    path("staff/", views.staff_list, name="staff_list"),
    path("staff/create/", views.staff_create, name="staff_create"),
    path("staff/import/", views.staff_import, name="staff_import"),
    path("staff/import/confirm/", views.staff_import_confirm, name="staff_import_confirm"),
    path("staff/import/download/", views.staff_import_download, name="staff_import_download"),
    path("staff/<int:user_id>/edit/", views.staff_edit, name="staff_edit"),
    path("staff/<int:user_id>/history/", views.credential_history, name="credential_history"),
    path("staff/<int:user_id>/resend/", views.staff_resend_invitation, name="staff_resend_invitation"),
    path("staff/<int:user_id>/activate/", views.staff_activate, name="staff_activate"),
    path("staff/<int:user_id>/deactivate/", views.staff_deactivate, name="staff_deactivate"),
    path("staff/<int:user_id>/transfer/", views.staff_transfer, name="staff_transfer"),
    path("staff/<int:user_id>/reset-password/", views.staff_reset_password, name="staff_reset_password"),

    # Facility management
    path("facilities/", views.facility_list, name="facility_list"),
    path("facilities/create/", views.facility_create, name="facility_create"),
    path("facilities/<int:facility_id>/edit/", views.facility_edit, name="facility_edit"),
    path("facilities/<int:facility_id>/approve/", views.facility_approve, name="facility_approve"),
    path("facilities/<int:facility_id>/deactivate/", views.facility_deactivate, name="facility_deactivate"),

    # Patients
    path("patients/", views.admin_patients_list, name="admin_patients_list"),
    path("patients/<int:patient_id>/", views.admin_patient_detail, name="admin_patient_detail"),

    path("mefs/", mefs_views.dashboard, name="mefs"),
    path("mefs/<uuid:entry_id>/void/", mefs_views.void, name="mefs_void"),

    # Reports
    path("reports/", views.reports_page, name="reports"),
    path("reports/<str:slug>/download/", views.download_report_csv, name="report_download"),
]
