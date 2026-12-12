"""
Generic SMS interface.

Supported providers:
- twilio (default for pilot)
- camtel (placeholder for future integration)

Set SMS_PROVIDER in .env. If SMS_ENABLED=False, messages are printed to stdout.
"""
import logging
import os
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

logger = logging.getLogger(__name__)


def send_sms(to_phone: str, message: str) -> bool:
    """
    Send an SMS to a phone number.
    Returns True if sent (or simulated in dev), False if it failed.
    """
    if not to_phone:
        logger.warning("SMS skipped: empty phone number")
        return False

    # Normalize phone (assume Cameroon 9 digits if no country code)
    to_phone = "".join(ch for ch in to_phone if ch.isdigit() or ch == "+")
    if not to_phone.startswith("+"):
        if len(to_phone) == 9:
            to_phone = "+237" + to_phone
        else:
            logger.warning(f"SMS skipped: invalid phone format {to_phone}")
            return False

    enabled = os.getenv("SMS_ENABLED", "False").lower() in ("1", "true", "yes")
    if not enabled:
        # Print to stdout so it's always visible in terminal / docker logs
        print("")
        print(f"[SMS SIMULATION] To: {to_phone}")
        print(f"[SMS SIMULATION] Message: {message}")
        print("")
        return True

    provider = os.getenv("SMS_PROVIDER", "twilio").lower()

    if provider == "twilio":
        return _send_twilio(to_phone, message)
    elif provider == "camtel":
        return _send_camtel(to_phone, message)
    else:
        logger.error(f"Unknown SMS provider: {provider}")
        return False


def _send_twilio(to_phone: str, message: str) -> bool:
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_phone = os.getenv("TWILIO_FROM_PHONE")

    if not all([account_sid, auth_token, from_phone]):
        logger.error("Twilio credentials missing in .env")
        return False

    try:
        client = Client(account_sid, auth_token)
        message_obj = client.messages.create(
            body=message,
            from_=from_phone,
            to=to_phone,
        )
        logger.info(f"SMS sent via Twilio. SID: {message_obj.sid}")
        return True
    except TwilioRestException as e:
        logger.error(f"Twilio error: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected SMS error: {e}")
        return False


def _send_camtel(to_phone: str, message: str) -> bool:
    """Placeholder for Camtel API integration."""
    logger.warning("Camtel SMS provider not yet implemented. Returning True (simulated).")
    return True
