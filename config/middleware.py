from urllib.parse import quote
from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class LanguageGateMiddleware:
    EXEMPT_PREFIXES = (
        "/language/", "/static/", "/media/", "/admin/", "/admin-portal/",
        "/api/", "/favicon.ico", "/robots.txt",
        "/healthz/", "/account/", "/sw.js", "/manifest.webmanifest", "/offline/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) not in dict(settings.LANGUAGES):
            path = request.path_info
            if not path.startswith(self.EXEMPT_PREFIXES):
                return redirect(f"{reverse('language_select')}?next={quote(request.get_full_path(), safe='')}")
        return self.get_response(request)


from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class PortalLocaleMiddleware(LocaleMiddleware):
    """Platform administration is English; do not change the user's language cookie."""
    def process_request(self, request):
        super().process_request(request)
        if request.path_info.startswith(("/admin/", "/admin-portal/")) or request.path_info == "/account/mfa/":
            translation.activate("en")
            request.LANGUAGE_CODE = "en"


class PilotSecurityHeadersMiddleware:
    """Report-only CSP while inline scripts, offline workers and browser features are reviewed."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            response.setdefault("Content-Security-Policy-Report-Only",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data: blob:; connect-src 'self'; worker-src 'self' blob:; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
            response.setdefault("Permissions-Policy", "microphone=(), geolocation=(), payment=()")
        return response
