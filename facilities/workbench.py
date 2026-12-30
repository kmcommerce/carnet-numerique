"""Narrow online views for non-full-record personnel."""
import uuid
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from urllib.parse import urlencode
from django.db.models import Q
from django.views.decorators.http import require_http_methods
from accounts.policy import WORKBENCH_ROLES
from audit.models import AuditLog
from common.permissions import active_staff, registration_queryset, work_visit_queryset
from common.clinical_sync import create_lab_result
from prescriptions.models import Prescription, DispensingRecord

@login_required
@require_http_methods(["GET", "POST"])
def workbench(request):
    staff = active_staff(request.user)
    if not staff or staff.role not in WORKBENCH_ROLES:
        raise PermissionDenied
    query = request.GET.get("q", "").strip()[:100]
    context = {"staff": staff, "q": query, "uid": uuid.uuid4()}
    if staff.role == "receptionist":
        if request.method == "POST":
            raise PermissionDenied
        if query:
            context["patients"] = registration_queryset(request.user).filter(
                Q(patient_code__istartswith=query) | Q(first_name__istartswith=query) | Q(last_name__istartswith=query)
            ).values("patient_code", "first_name", "last_name", "date_of_birth")[:50]
            AuditLog.objects.create(actor=request.user, action=AuditLog.Action.SEARCH, description="Reception patient lookup")
    else:
        visits = work_visit_queryset(request.user)
        if staff.role == "lab_technician":
            if request.method == "POST":
                raw_id = request.POST.get("visit_id", "")
                if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 10:
                    raise PermissionDenied
                visit = get_object_or_404(visits, pk=int(raw_id))
                try:
                    uid = uuid.UUID(request.POST.get("client_uuid", ""))
                except (ValueError, TypeError):
                    raise PermissionDenied
                payload = {k: request.POST[k] for k in ("test_name", "result_value", "unit", "notes") if k in request.POST}
                payload["visit_id"] = visit.pk
                result = create_lab_result(request.user, payload, uid)
                if result["status"] == "error":
                    context["errors"] = result["errors"]
                else:
                    messages.success(request, "Laboratory result recorded / Résultat enregistré.")
                    return redirect("/staff/workbench/?" + urlencode({"q":query}))
            if query:
                context["visits"] = list(visits.filter(patient__patient_code__iexact=query).select_related("patient").prefetch_related("lab_results").order_by("-visit_date")[:25])
                for visit in context["visits"]:
                    visit.form_uuid = uuid.uuid4()
                AuditLog.objects.create(actor=request.user, action=AuditLog.Action.SEARCH, description="Laboratory visit lookup")
        else:
            prescriptions = Prescription.objects.filter(visit__in=visits).select_related("visit__patient", "dispensing")
            if request.method == "POST":
                with transaction.atomic():
                    # Single record prevents duplicate dispensing from repeated clicks.
                    raw_id = request.POST.get("prescription_id", "")
                    if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 10:
                        raise PermissionDenied
                    prescription = get_object_or_404(prescriptions, pk=int(raw_id))
                    note = request.POST.get("note", "").strip()[:300]
                    row, created = DispensingRecord.objects.get_or_create(prescription=prescription,
                        defaults={"actor":request.user, "note":note})
                    if created:
                        AuditLog.objects.create(actor=request.user, patient=prescription.visit.patient,
                            action=AuditLog.Action.CREATE, description=f"Recorded dispensing #{row.pk}")
                    messages.success(request, "Dispensing recorded / Délivrance enregistrée.")
                return redirect("/staff/workbench/?" + urlencode({"q":query}))
            if query:
                context["prescriptions"] = prescriptions.filter(visit__patient__patient_code__iexact=query).order_by("-created_at")[:50]
                AuditLog.objects.create(actor=request.user, action=AuditLog.Action.SEARCH, description="Pharmacy prescription lookup")
    return render(request, "staff/workbench.html", context)
