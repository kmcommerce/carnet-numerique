from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from config.views import (
    home, patient_card, patient_detail, patient_new,
    patient_record_consent, visit_new,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    # Patient portal (self-service, web)
    path("patient/", include("patient_portal.urls")),

    # Admin portal (management UI for clinic admins)
    path("admin-portal/", include("admin_portal.urls")),

    # Staff app
    path("", home, name="home"),
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("patients/new/", patient_new, name="patient_new"),
    path("patients/<int:patient_id>/consent/", patient_record_consent, name="patient_record_consent"),
    path("patients/<int:patient_id>/card/", patient_card, name="patient_card"),
    path("patients/<int:patient_id>/", patient_detail, name="patient_detail"),
    path("visits/new/", visit_new, name="visit_new"),
    path("api/v1/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/v1/", include("patients.urls")),
    path("api/v1/", include("visits.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
