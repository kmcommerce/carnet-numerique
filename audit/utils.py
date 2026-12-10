"""
Audit logging helpers.

Every patient-record access should call `audit()` so that legal and security
requirements are met. Failures in audit logging MUST NOT break the user action
being audited — we swallow exceptions and log to stderr instead.
"""

import logging

from .models import AuditLog

logger = logging.getLogger(__name__)


def _client_ip(request):
    """Best-effort client IP. Respects X-Forwarded-For for reverse proxies."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def audit(request, action, patient=None, description=""):
    """
    Write an AuditLog entry for the given request.

    Args:
        request: the current Django HttpRequest (used for actor + IP)
        action: one of AuditLog.Action values (VIEW, CREATE, UPDATE, DELETE, SEARCH, LOGIN)
        patient: Patient instance, or None (allowed)
        description: short free-text note (<=500 chars)

    Never raises. If logging fails, the exception is logged to stderr and the
    caller continues normally.
    """
    try:
        AuditLog.objects.create(
            actor=request.user if getattr(request, "user", None) and request.user.is_authenticated else None,
            action=action,
            patient=patient,
            description=(description or "")[:500],
            ip_address=_client_ip(request),
        )
    except Exception:
        logger.exception("Audit logging failed")
