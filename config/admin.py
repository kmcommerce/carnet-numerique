from django.contrib.admin import AdminSite


class PlatformAdminSite(AdminSite):
    """Do not rely on is_staff alone for the built-in administration interface."""
    def has_permission(self, request):
        return super().has_permission(request) and request.user.is_superuser
