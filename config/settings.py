"""
Django settings for the Carnet Numérique project.
All secrets and environment-specific values come from a .env file (see .env.example).
"""

from pathlib import Path
import os

from dotenv import load_dotenv

# Load .env from the project root (one level above this file's parent = BASE_DIR)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "insecure-dev-only-do-not-use")
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "config.apps.PlatformAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "facilities",
    "patients",
    "visits",
    "prescriptions",
    "labs",
    "vaccinations",
    "audit",
    "patient_portal",
    "admin_portal",
    "analytics",
    "contact",
    "common",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.PilotSecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    
    "config.middleware.PortalLocaleMiddleware",
    "config.middleware.LanguageGateMiddleware","django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.mfa.AdministratorMFAMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "common.staging.context",
                "common.ui.capabilities",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# ---------------------------------------------------------------------------
# Database — PostgreSQL, credentials from .env
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "carnet"),
        "USER": os.getenv("POSTGRES_USER", "carnet"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("POSTGRES_HOST", "db"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }
}


# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# i18n / tz
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en"
LANGUAGES = [("fr", "Français"), ("en", "English")]
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Email (console backend for now — real SMTP comes later)
# ---------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


# ---------------------------------------------------------------------------
# Django REST Framework + JWT authentication
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "accounts.jwt_auth.StaffJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ),
}

from datetime import timedelta  # noqa: E402  (import at bottom is intentional here)

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# ---------------------------------------------------------------------------
# API version prefix
# ---------------------------------------------------------------------------
API_V1_PREFIX = "api/v1"


# ---------------------------------------------------------------------------
# Templates, static files, auth redirects (Phase 3)
# ---------------------------------------------------------------------------
TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]

STATICFILES_DIRS = [BASE_DIR / "static"]

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"


# ---------------------------------------------------------------------------
# Security headers (Phase 5.4)
# ---------------------------------------------------------------------------
# Note: HTTPS-only settings are gated on DEBUG=False. Local dev with DEBUG=True
# continues to work over http://localhost without redirect loops.

if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "True").lower() in ("1", "true", "yes")
    _cookies_secure = os.getenv("SECURE_COOKIES", "True").lower() in ("1", "true", "yes")
    SESSION_COOKIE_SECURE = _cookies_secure
    CSRF_COOKIE_SECURE = _cookies_secure
    LANGUAGE_COOKIE_SECURE = _cookies_secure
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Trust the reverse proxy's X-Forwarded-Proto header (set by Caddy in prod).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# CSRF trusted origins (used when POST comes from these domains).
# Set in .env as a comma-separated list, e.g.:
#   CSRF_TRUSTED_ORIGINS=https://carnet.cm,https://staging.carnet.cm
_csrf_origins = os.getenv("CSRF_TRUSTED_ORIGINS", "")
if _csrf_origins:
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_origins.split(",") if o.strip()]


# WhiteNoise — serves static files in production
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

# Production must be explicitly configured; only development/test may use local defaults.
from django.core.exceptions import ImproperlyConfigured
from common.sms import enabled as sms_enabled, provider_configured, staging_sms_configured
CARNET_ENV = os.getenv("CARNET_ENV", "development" if DEBUG else "production")
if CARNET_ENV not in ("development", "test", "staging", "production"):
    raise ImproperlyConfigured("Invalid CARNET_ENV")
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
if CARNET_ENV == "production":
    if DEBUG or len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("REPLACE", "insecure", "replace")):
        raise ImproperlyConfigured("Production requires DEBUG=False and a strong unique secret")
    if not DATABASES["default"]["PASSWORD"] or DATABASES["default"]["PASSWORD"].lower().startswith("replace"):
        raise ImproperlyConfigured("Production database password required")
    if not SECURE_SSL_REDIRECT or not SESSION_COOKIE_SECURE or not CSRF_COOKIE_SECURE:
        raise ImproperlyConfigured("Production requires HTTPS and secure cookies")
    if (not sms_enabled(os.getenv("SMS_ENABLED", ""))
            or not provider_configured(os.getenv("SMS_PROVIDER", "twilio").lower())):
        raise ImproperlyConfigured("Production requires a configured SMS provider")
    if EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend" or not EMAIL_HOST:
        raise ImproperlyConfigured("Production requires SMTP configuration")

if CARNET_ENV == "staging":
    if DEBUG or DATABASES["default"]["NAME"] != "carnet_demo" or DATABASES["default"]["USER"] != "carnet_staging" or DATABASES["default"]["HOST"] != "db":
        raise ImproperlyConfigured("Staging is restricted to its isolated PostgreSQL service")
    if len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("REPLACE", "insecure", "replace")) or not DATABASES["default"]["PASSWORD"]:
        raise ImproperlyConfigured("Staging requires independent strong credentials")
    if any(h in ("*", "carnetnumerique.com", "www.carnetnumerique.com") for h in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Staging must not serve the production hostname")
    if os.getenv("SMS_ENABLED", "").lower() not in ("false", "0", "no"):
        if not sms_enabled(os.getenv("SMS_ENABLED", "")) or not staging_sms_configured():
            raise ImproperlyConfigured("Staging SMS requires explicit opt-in, AvlyText credentials and a valid test-recipient allowlist")
    if EMAIL_BACKEND != "django.core.mail.backends.locmem.EmailBackend":
        raise ImproperlyConfigured("Staging email must remain in memory")
    if not SECURE_SSL_REDIRECT or not SESSION_COOKIE_SECURE or not CSRF_COOKIE_SECURE:
        if set(ALLOWED_HOSTS) - {"localhost", "127.0.0.1", "testserver"}:
            raise ImproperlyConfigured("Only an isolated loopback staging test may use HTTP")

OFFLINE_MANAGED_DEVICES = os.getenv("OFFLINE_MANAGED_DEVICES", "false").lower() in ("1", "true", "yes")
MIDDLEWARE.append("common.vault.OfflineScopeMiddleware")

# Never permit password-only administrator access in production or staging.
ENABLE_SPECIALIST_WORKSPACES = False  # Reserved for a future reviewed release; never enabled in pilot.
ADMIN_MFA_REQUIRED = CARNET_ENV in ("production", "staging")
REQUIRE_VERIFIED_CREDENTIALS = CARNET_ENV == "production"
PASSWORD_RESET_TIMEOUT = 86400
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "no-reply@carnetnumerique.com")
