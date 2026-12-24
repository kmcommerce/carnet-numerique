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
