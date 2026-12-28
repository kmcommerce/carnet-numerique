"""Provider-independent transactional SMS boundary (patient OTP only).

A successful return means the provider accepted the submission, not that the
handset received it. Never log the recipient, message, API key, URL or response.
"""
import json
import logging
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from common.translations import SMS_TRANSLATIONS

logger = logging.getLogger(__name__)
AVLYTEXT_ENDPOINT = "https://api.avlytext.com/v1/sms"
SMS_TIMEOUT_SECONDS = 8
# Printable ASCII subset of the GSM-7 basic alphabet; no extension characters.
GSM7_ASCII = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " !\"#%&'()*+,-./:;<=>?@_$"
)

# Only reviewed, fixed transactional templates may leave the application.
# Include existing API wording for backwards compatibility.
_OTP_TEMPLATES = [
    template for language in SMS_TRANSLATIONS.values() for template in language.values()
] + [
    "Carnet Numerique: your verification code is %(code)s. Valid 10 minutes.",
    "Carnet Numerique: your password reset code is %(code)s. Valid 10 minutes.",
]
_OTP_PATTERNS = tuple(
    re.compile(re.escape(template).replace(re.escape("%(code)s"), "[0-9]{6}"))
    for template in _OTP_TEMPLATES
)


def enabled(value):
    return value.lower() in ("1", "true", "yes")


def normalize_sms_phone(raw):
    """Accept Cameroon mobile forms only; return strict +2376XXXXXXXX."""
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9+ ()-]+", raw.strip()):
        return ""
    number = re.sub(r"[ ()-]", "", raw.strip())
    if number.startswith("00237"):
        number = "+" + number[2:]
    elif number.startswith("237"):
        number = "+" + number
    elif re.fullmatch(r"06[0-9]{8}", number):
        number = "+237" + number[1:]
    elif re.fullmatch(r"6[0-9]{8}", number):
        number = "+237" + number
    return number if re.fullmatch(r"\+2376[0-9]{8}", number) else ""


def staging_recipients():
    """Return a strict allowlist, or empty if any entry is invalid."""
    values = os.getenv("STAGING_SMS_ALLOWED_PHONES", "").split(",")
    numbers = [normalize_sms_phone(value) for value in values]
    return frozenset(numbers) if all(numbers) else frozenset()


def provider_configured(provider):
    if provider == "avlytext":
        key = os.getenv("AVLYTEXT_API_KEY", "").strip()
        return bool(key and not key.lower().startswith("replace") and not any(c.isspace() for c in key)) and bool(
            re.fullmatch(r"[A-Za-z0-9]{1,11}", os.getenv("SMS_SENDER_ID", ""))
        )
    if provider == "twilio":
        return all(os.getenv(key, "").strip() for key in (
            "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_PHONE"
        ))
    return False


def staging_sms_configured():
    return (
        enabled(os.getenv("STAGING_SMS_TEST_ENABLED", "False"))
        and os.getenv("SMS_PROVIDER", "twilio").lower() == "avlytext"
        and provider_configured("avlytext")
        and bool(staging_recipients())
    )


def send_sms(to_phone: str, message: str) -> bool:
    """Single adapter used by patient signup, resend and password reset."""
    if not enabled(os.getenv("SMS_ENABLED", "False")):
        return False
    if enabled(os.getenv("SEED_MODE", "False")):
        return False
    environment = os.getenv("CARNET_ENV", "development")
    if environment not in ("staging", "production"):
        return False

    phone = normalize_sms_phone(to_phone)
    if not phone:
        logger.warning("SMS skipped: invalid Cameroon mobile number")
        return False
    if environment == "staging" and (
        not staging_sms_configured() or phone not in staging_recipients()
    ):
        logger.warning("SMS skipped: staging recipient not authorized")
        return False
    # ASCII is not sufficient to guarantee one GSM-7 segment. Reject rather
    # than truncate or silently modify an OTP or a future unreviewed template.
    if (not isinstance(message, str) or not 0 < len(message) < 160
            or not set(message) <= GSM7_ASCII
            or not any(pattern.fullmatch(message) for pattern in _OTP_PATTERNS)):
        logger.warning("SMS skipped: unapproved message")
        return False

    provider = os.getenv("SMS_PROVIDER", "twilio").lower()
    if not provider_configured(provider):
        logger.error("SMS provider configuration missing or unsupported")
        return False
    return _PROVIDERS[provider](phone, message)


class _NoRedirect(HTTPRedirectHandler):
    """Do not let a redirect forward the request or the query-string secret."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _send_avlytext(phone, message):
    try:
        query = urlencode({"api_key": os.environ["AVLYTEXT_API_KEY"].strip()})
        request = Request(
            AVLYTEXT_ENDPOINT + "?" + query,
            data=json.dumps({
                "sender": os.environ["SMS_SENDER_ID"],
                "recipient": phone,
                "text": message,
            }).encode("ascii"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        # TLS certificate verification is enabled by the standard HTTPS
        # handler. No automatic retry: timeout can mean an accepted message.
        with build_opener(_NoRedirect()).open(request, timeout=SMS_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                logger.warning("SMS provider did not accept submission")
                return False
        logger.info("SMS submitted to provider")
        return True
    except HTTPError as exc:
        # Do not log the exception: it contains the credential-bearing URL.
        exc.close()
        logger.warning("SMS provider rejected submission")
        return False
    except Exception:
        logger.warning("SMS provider unavailable or submission uncertain")
        return False


def _send_twilio(phone, message):
    try:
        from twilio.rest import Client
        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        client.messages.create(body=message, from_=os.environ["TWILIO_FROM_PHONE"], to=phone)
        logger.info("SMS submitted to provider")
        return True
    except Exception:
        logger.warning("SMS provider rejected submission or unavailable")
        return False


_PROVIDERS = {"avlytext": _send_avlytext, "twilio": _send_twilio}
