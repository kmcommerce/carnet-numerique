"""
Reports API — CSV download endpoints for managers, advisors, and superusers.

Every download is audit-logged.
"""
from django.http import HttpResponse
from datetime import datetime

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from audit.models import AuditLog
from audit.utils import audit

from .reports import REPORT_REGISTRY
from .csv_export import to_csv_response


def _require_superuser(request):
    """Return 403 Response unless superuser, manager, or advisor."""
    staff_profile = getattr(request.user, "staff_profile", None)
    if not (
        request.user.is_superuser
        or (staff_profile and staff_profile.role in ("manager", "advisor"))
    ):
        return Response(
            {"detail": "Reports are restricted to managers, advisors, and superusers."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def _parse_date(value):
    """Parse 'YYYY-MM-DD' string, or return None."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_reports(request):
    """List all available reports with metadata."""
    err = _require_superuser(request)
    if err:
        return err

    reports = []
    for slug, meta in REPORT_REGISTRY.items():
        reports.append({
            "slug": slug,
            "name": meta["name"],
            "description": meta["description"],
            "supports_date_filter": meta["supports_date_filter"],
            "download_url": f"/api/v1/reports/{slug}/",
        })
    return Response({"reports": reports})


def _download_report(request, slug):
    """Shared handler for all report downloads."""
    err = _require_superuser(request)
    if err:
        return err

    meta = REPORT_REGISTRY.get(slug)
    if not meta:
        return Response(
            {"detail": f"Unknown report: {slug}"},
            status=status.HTTP_404_NOT_FOUND,
        )

    from_date = _parse_date(request.query_params.get("from"))
    to_date = _parse_date(request.query_params.get("to"))

    # Call the report function
    if meta["supports_date_filter"]:
        rows = meta["function"](start_date=from_date, end_date=to_date)
    else:
        rows = meta["function"]()

    # Audit log
    audit(
        request,
        AuditLog.Action.UPDATE,
        description=(
            f"downloaded report '{slug}' "
            f"(rows={len(rows)}, from={from_date}, to={to_date})"
        ),
    )

    # Return CSV
    return to_csv_response(rows, filename_prefix=slug)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_regional_summary(request):
    return _download_report(request, "regional_summary")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_diagnosis_trends(request):
    return _download_report(request, "diagnosis_trends")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_vaccination_coverage(request):
    return _download_report(request, "vaccination_coverage")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_prescription_patterns(request):
    return _download_report(request, "prescription_patterns")
