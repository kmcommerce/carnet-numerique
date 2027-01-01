from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from common.sync_views import sync_batch
from django.urls import include, path
from facilities import owner_views
from facilities import personnel_views
from facilities.workbench import workbench

from accounts.mfa import challenge
from accounts.jwt_views import StaffTokenView, StaffRefreshView
from accounts.invitations import accept

from config.views import (
    home, patient_card, patient_detail, patient_new, PilotAuthenticationForm,
    patient_record_consent, visit_new,
    logout_view,
    about_view, contact_view,
)
from analytics import api_views as analytics_api


from .views import offline_patient_page, healthz, service_worker, web_manifest, offline_page, landing_view, language_select, set_language_simple, staff_chooser
from common.vault import offline_lease, offline_device
urlpatterns = [
    path("account/mfa/", challenge, name="admin_mfa"),
    path("account/invitation/<int:user_id>/", accept, name="staff_invitation"),
    path("api/v1/offline-lease/", offline_lease),
    path("offline-device/", offline_device, name="offline_device"),
    path("api/v1/sync/", sync_batch, name="api_sync_batch"),
    path("healthz/", healthz, name="healthz"),
    path("sw.js", service_worker, name="service_worker"),
    path("manifest.webmanifest", web_manifest, name="web_manifest"),
    path("offline/", offline_page, name="offline_page"),
    path("offline/patient/", offline_patient_page, name="offline_patient"),
    path("language/", language_select, name="language_select"),
    path("language/<str:code>/", set_language_simple, name="set_language_simple"),
    path("admin/", admin.site.urls),
    # Patient portal (self-service, web)
    path("patient/", include("patient_portal.urls")),

    # Admin portal (management UI for clinic admins)
    path("admin-portal/", include("admin_portal.urls")),

    # Staff app
    path("", landing_view, name="landing"),
    path("home/", home, name="home"),
    path("staff/", staff_chooser, name="staff_chooser"),
    path("staff/owner/", owner_views.owner_register, name="staff_owner"),
    path("staff/owner/login/", owner_views.owner_login, name="owner_login"),
    path("staff/owner/facility/new/", owner_views.owner_facility_new, name="owner_facility_new"),
    path("staff/owner/pending/", owner_views.owner_pending, name="owner_pending"),
    path("staff/owner/personnel/new/", owner_views.owner_personnel_new, name="owner_personnel_new"),
    path("staff/owner/personnel/<int:staff_id>/toggle/", owner_views.owner_personnel_toggle, name="owner_personnel_toggle"),
    path("staff/owner/personnel/<int:staff_id>/delete/", owner_views.owner_personnel_delete, name="owner_personnel_delete"),
    path("staff/owner/personnel/<int:staff_id>/edit/", owner_views.owner_personnel_edit, name="owner_personnel_edit"),
    path("staff/owner/dashboard/", owner_views.owner_dashboard, name="owner_dashboard"),
    path("staff/workbench/", workbench, name="staff_workbench"),
    path("staff/personnel/", personnel_views.personnel_login, name="staff_personnel"),
    path("about/", about_view, name="about"),
    path("contact/", contact_view, name="contact"),
    path("login/", auth_views.LoginView.as_view(template_name="login.html", authentication_form=PilotAuthenticationForm), name="login"),
    path("logout/", logout_view, name="logout"),
    path("patients/new/", patient_new, name="patient_new"),
    path("patients/<int:patient_id>/consent/", patient_record_consent, name="patient_record_consent"),
    path("patients/<int:patient_id>/card/", patient_card, name="patient_card"),
    path("patients/<int:patient_id>/", patient_detail, name="patient_detail"),
    path("visits/new/", visit_new, name="visit_new"),
    path("api/v1/token/", StaffTokenView.as_view(), name="token_obtain_pair"),
    path("api/v1/token/refresh/", StaffRefreshView.as_view(), name="token_refresh"),
    path("api/v1/", include("patients.urls")),
    path("api/v1/", include("visits.urls")),

    # Reports API (superuser-only CSV exports)
    path("api/v1/reports/", analytics_api.list_reports, name="api_reports_list"),
    path("api/v1/reports/regional_summary/", analytics_api.download_regional_summary, name="api_report_regional"),
    path("api/v1/reports/diagnosis_trends/", analytics_api.download_diagnosis_trends, name="api_report_diagnosis"),
    path("api/v1/reports/vaccination_coverage/", analytics_api.download_vaccination_coverage, name="api_report_vaccination"),
    path("api/v1/reports/prescription_patterns/", analytics_api.download_prescription_patterns, name="api_report_prescription"),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Safe branded HTML errors; DRF continues to handle API exceptions.
handler403 = "config.error_views.forbidden"
handler404 = "config.error_views.not_found"
handler500 = "config.error_views.server_error"
