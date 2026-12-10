from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from config.views import (
    home, patient_detail_stub, patient_new_stub, visit_new_stub,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    # Browser UI
    path("", home, name="home"),
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("patients/new/", patient_new_stub, name="patient_new"),
    path("patients/<int:patient_id>/", patient_detail_stub, name="patient_detail"),
    path("visits/new/", visit_new_stub, name="visit_new"),

    # API
    path("api/v1/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/v1/", include("patients.urls")),
    path("api/v1/", include("visits.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
