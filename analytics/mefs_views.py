import csv
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django import forms
from audit.models import AuditLog
from common.permissions import test_mode
from facilities.models import Facility
from .models import EvaluationEntry as Entry
from .mefs_forms import FORMS
from .mefs import summaries, usage


def evaluator(user):
    return user.is_authenticated and user.is_active and (user.is_superuser or
        (user.is_staff and user.has_perm("analytics.access_mefs") and not hasattr(user, "staff_profile")))


def _authorize(request):
    if not request.user.is_authenticated:
        return redirect("admin_portal:login")
    if not evaluator(request.user):
        raise PermissionDenied


def _synthetic(user):
    return settings.CARNET_ENV in ("staging", "test") or test_mode(user)


class FilterForm(forms.Form):
    facility = forms.ModelChoiceField(queryset=Facility.objects.none(), required=False)
    start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, synthetic, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["facility"].queryset = Facility.objects.filter(is_test_data=synthetic)

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and (data["end"] < data["start"] or (data["end"] - data["start"]).days > 366 or data["end"] > timezone.localdate()):
            self.add_error("end", "Select an ordered period of up to 367 days, ending today or earlier.")
        return data


@never_cache
@require_http_methods(["GET", "POST"])
def dashboard(request):
    denied = _authorize(request)
    if denied:
        return denied
    synthetic = _synthetic(request.user)
    kind = request.GET.get("kind", Entry.Kind.OBSERVATION)
    if kind not in FORMS:
        return HttpResponse("Unknown evaluation form.", status=400)
    form = FORMS[kind](request.POST if request.method == "POST" else None, is_test_data=synthetic)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        values = dict(kind=kind, phase=data["phase"], facility=data["facility"],
            observed_on=data["observed_on"], payload=form.payload(),
            is_test_data=synthetic, entered_by=request.user)
        with transaction.atomic():
            item, created = Entry.objects.get_or_create(pk=data["submission_id"], defaults=values)
            if not created and any(getattr(item, k) != v for k, v in values.items()):
                return HttpResponse("Submission conflict.", status=409)
            if created:
                AuditLog.objects.create(actor=request.user, action=AuditLog.Action.CREATE,
                                        description=f"MEFS entry {item.pk} added")
        messages.success(request, "Evaluation entry recorded.")
        return redirect(reverse("admin_portal:mefs") + "?kind=" + kind)
    today = timezone.localdate()
    filters = FilterForm(request.GET if any(k in request.GET for k in ("start", "end", "facility")) else
                         {"start": today - timedelta(days=41), "end": today}, synthetic=synthetic)
    reports, automatic, entries = [], [], Entry.objects.none()
    if filters.is_valid():
        facility, start, end = (filters.cleaned_data[k] for k in ("facility", "start", "end"))
        entries = Entry.objects.filter(is_test_data=synthetic, voided_at__isnull=True,
                                       observed_on__range=(start, end))
        if facility:
            entries = entries.filter(facility=facility)
        reports = summaries(entries.select_related("facility"), start, end)
        automatic = usage(facility, start, end, synthetic)
        if request.GET.get("export") == "1" and request.method == "GET":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="mefs-internal.csv"'
            writer = csv.writer(response)
            def safe(value):
                if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))):
                    return "'" + value
                return value
            writer.writerow(["Internal evaluation", "Synthetic" if synthetic else "Real", start, end])
            writer.writerow(["Facility", safe(facility.code) if facility else "All"])
            writer.writerows([["Metric", "Count"], *automatic])
            for title, headers, rows in reports:
                writer.writerow([])
                writer.writerow([title])
                writer.writerow(headers)
                for row in rows:
                    writer.writerow([safe(v) for v in row])
            AuditLog.objects.create(actor=request.user, action=AuditLog.Action.VIEW,
                                    description="MEFS internal summary exported")
            return response
    return render(request, "admin_portal/mefs.html", {"entry_form": form, "kind": kind,
        "kinds": Entry.Kind.choices, "filters": filters, "reports": reports, "automatic": automatic,
        "entries": entries.select_related("facility")[:100], "synthetic": synthetic,
        "export_query": filters.cleaned_data if filters.is_valid() else None})


@never_cache
@require_http_methods(["POST"])
def void(request, entry_id):
    denied = _authorize(request)
    if denied:
        return denied
    # An evaluator can correct their own entries; a superuser can correct any in the same environment.
    qs = Entry.objects.filter(is_test_data=_synthetic(request.user), voided_at__isnull=True)
    if not request.user.is_superuser:
        qs = qs.filter(entered_by=request.user)
    with transaction.atomic():
        item = get_object_or_404(qs.select_for_update(), pk=entry_id)
        item.voided_by = request.user
        item.voided_at = timezone.now()
        item.save(update_fields=["voided_by", "voided_at"])
        AuditLog.objects.create(actor=request.user, action=AuditLog.Action.UPDATE,
                                description=f"MEFS entry {item.pk} voided")
    messages.success(request, "Entry excluded from calculations; audit history retained.")
    return redirect("admin_portal:mefs")
