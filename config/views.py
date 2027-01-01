from datetime import date
from django.utils import timezone
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme

from django.http import HttpResponse
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from common.i18n import t
from common.permissions import registration_required, active_staff, clinical_required, patient_queryset, visit_queryset, vaccination_queryset, clinical_staff, test_mode
from django.shortcuts import get_object_or_404, redirect, render

from audit.models import AuditLog
from audit.utils import audit
from patients.forms import PatientForm
from patients.models import Patient
from prescriptions.models import Prescription
from visits.forms import (
    PrescriptionFormSet, VisitForm, LabResultFormSet, VaccinationFormSet,
)
from visits.models import Visit


def _is_in_test_mode(request):
    """Return True if the current user is in test mode."""
    if not request.user.is_authenticated:
        return False
    try:
        return request.user.user_profile.test_mode
    except Exception:
        return False



@clinical_required
def home(request):
    from accounts.models import Staff
    staff_member = None
    if request.user.is_authenticated:
        staff_member = Staff.objects.filter(user=request.user).select_related("facility").first()
    from common.i18n import tr_choice
    display_name = (staff_member.full_name if staff_member else "") or request.user.get_full_name() or request.user.get_username()
    welcome = t("staff.home.welcome", name=display_name)
    role_label = tr_choice("staff_role", staff_member.role, staff_member.get_role_display()) if staff_member else t("landing.admin")
    is_owner = bool(staff_member and staff_member.role == "owner")
    facility = staff_member.facility if staff_member else None
    q = (request.GET.get("q") or "").strip()
    consent_filter = request.GET.get("consent") == "pending"

    if q or consent_filter:
        phone_digits = "".join(ch for ch in q if ch.isdigit())
        if phone_digits.startswith("237") and len(phone_digits) > 3:
            phone_digits = phone_digits[3:]
        if phone_digits.startswith("0") and len(phone_digits) > 1:
            phone_digits = phone_digits[1:]
        query = (
            Q(patient_code__istartswith=q)
            | Q(national_id__iexact=q)
            | Q(first_name__istartswith=q)
            | Q(last_name__istartswith=q)
        )
        if phone_digits:
            query |= Q(phone__icontains=phone_digits)
        patients_qs = patient_queryset(request.user)
        if q:
            patients_qs = patients_qs.filter(query)
        if consent_filter:
            patients_qs = patients_qs.filter(consent_status=Patient.ConsentStatus.PENDING)
        patients = patients_qs.order_by("last_name", "first_name")[:50]

        if patients:
            audit(request, AuditLog.Action.SEARCH, description=f"patient search matched {patients.__len__()}")

        return render(request, "home.html", {
            "q": q,
            "consent_filter": consent_filter,
            "result_count": patients_qs.count(),
            "patients": patients,
            "is_search": True,
            "staff_member": staff_member, "welcome": welcome, "role_label": role_label,
            "is_owner": is_owner,
        "offline_device_enabled": settings.OFFLINE_MANAGED_DEVICES and bool(clinical_staff(request.user)),
        })

    today = timezone.localdate()
    visits_qs = visit_queryset(request.user).filter(visit_date__date=today)
    patients_base = patient_queryset(request.user)
    if facility:
        visits_qs = visits_qs.filter(facility=facility)

    today_visits = (
        visits_qs
        .select_related("patient", "facility", "staff")
        .order_by("-visit_date")[:20]
    )
    recent_patients = patients_base.order_by("-created_at")[:10]
    pending = patients_base.filter(consent_status=Patient.ConsentStatus.PENDING)

    return render(request, "home.html", {
        "q": "",
        "is_search": False,
        "staff_member": staff_member, "welcome": welcome, "role_label": role_label,
        "is_owner": is_owner,
        "offline_device_enabled": settings.OFFLINE_MANAGED_DEVICES and bool(clinical_staff(request.user)),
        "today": today,
        "today_visits": today_visits,
        "today_visit_count": visits_qs.count(),
        "patient_count": patients_base.count(),
        "pending_count": pending.count(),
        "recent_patients": recent_patients,
    })


@clinical_required
def patient_detail(request, patient_id):
    patient = get_object_or_404(patient_queryset(request.user), pk=patient_id)

    visits = visit_queryset(request.user).filter(patient=patient).select_related("facility", "staff").order_by("-visit_date", "-pk")[:30]
    prescriptions = (
        Prescription.objects
        .filter(visit__in=visit_queryset(request.user).filter(patient=patient), is_test_data=patient.is_test_data)
        .select_related("visit")
        .order_by("-visit__visit_date", "-created_at")[:20]
    )
    vaccinations = vaccination_queryset(request.user).filter(patient=patient).order_by("-date_given")[:20]
    from labs.models import LabResult
    lab_results = LabResult.objects.filter(visit__in=visit_queryset(request.user).filter(patient=patient), is_test_data=patient.is_test_data).select_related("visit").order_by("-created_at")[:30]
    qr_data_uri = _patient_qr_data_uri(patient)

    audit(request, AuditLog.Action.VIEW, patient=patient, description=f"view patient {patient.patient_code}")

    return render(request, "patients/detail.html", {
        "patient": patient, "visits": visits, "prescriptions": prescriptions,
        "vaccinations": vaccinations, "lab_results": lab_results, "qr_data_uri": qr_data_uri,
    })


def _offline_scope(request):
    from common.vault import vault_scope
    return vault_scope(request.user, request.COOKIES.get("carnet_device")) or ""


def _form_uuid(request):
    import uuid
    from django.core.exceptions import SuspiciousOperation
    if request.method == "POST":
        try:
            return uuid.UUID(request.POST.get("client_uuid", ""))
        except ValueError:
            raise SuspiciousOperation("Missing or invalid submission UUID")
    return uuid.uuid4()


@registration_required
def patient_new(request):
    from patients.services import create_patient_idempotent
    uid = _form_uuid(request)
    form = PatientForm(request.POST if request.method == "POST" else None, request_user=request.user)
    if request.method == "POST":
        payload = {name: request.POST.get(name, "") for name in form.fields}
        result = create_patient_idempotent(request.user, payload, uid)
        if result["status"] != "error":
            patient = result["patient"]
            messages.success(request, t("msg.patient_registered", last=patient.last_name, first=patient.first_name, code=patient.patient_code))
            staff = active_staff(request.user)
            if staff and staff.role == "receptionist":
                return redirect("staff_workbench")
            return redirect("patient_detail", patient_id=patient.id)
        form.is_valid()
        for field, errors in result["errors"].items():
            if field not in form.errors:
                for error in errors:
                    form.add_error(field if field in form.fields else None, error)
    return render(request, "patients/new.html", {"form": form, "client_uuid": uid, "offline_scope": _offline_scope(request)})


@clinical_required
def visit_new(request):
    from common.permissions import role_allows
    from django.core.exceptions import PermissionDenied
    if not role_allows(request.user, "visit"):
        raise PermissionDenied
    from visits.services import create_visit_idempotent
    uid = _form_uuid(request)
    patient_id = request.GET.get("patient_id") or request.POST.get("patient_id")
    if not patient_id:
        messages.error(request, t("msg.no_patient_specified"))
        return redirect("home")
    patient = get_object_or_404(patient_queryset(request.user), pk=patient_id)
    data = request.POST if request.method == "POST" else None
    form = VisitForm(data, request_user=request.user)
    formset = PrescriptionFormSet(data)
    lab_formset = LabResultFormSet(data)
    vacc_formset = VaccinationFormSet(data)
    if request.method == "POST" and all(f.is_valid() for f in (form, formset, lab_formset, vacc_formset)):
        def rows(fs, first):
            return [{k: v for k, v in f.cleaned_data.items() if k in f.fields and k not in ("id", "visit", "DELETE", "patient")}
                    for f in fs.forms if f.cleaned_data.get(first) and not f.cleaned_data.get("DELETE")]
        payload = {"patient_id": patient.pk, "facility_id": form.cleaned_data["facility"].pk,
                   "visit_date": form.cleaned_data["visit_date"].isoformat(),
                   "notes": form.cleaned_data["notes"], "diagnosis": form.cleaned_data["diagnosis"],
                   "prescriptions": rows(formset, "drug_name"),
                   "lab_results": rows(lab_formset, "test_name"),
                   "vaccinations": rows(vacc_formset, "vaccine_name")}
        result = create_visit_idempotent(request.user, payload, uid)
        if result["status"] != "error":
            messages.success(request, t("msg.visit_recorded", last=patient.last_name, first=patient.first_name))
            return redirect("patient_detail", patient_id=patient.id)
        form.add_error(None, t("intake.lab_validation") if "lab_results" in result.get("errors", {}) else "Visit could not be saved; review the submission.")
    return render(request, "visits/new.html", {"patient": patient, "form": form, "formset": formset,
                  "lab_formset": lab_formset, "vacc_formset": vacc_formset, "client_uuid": uid, "offline_scope": _offline_scope(request), "nursing_only": bool(active_staff(request.user) and active_staff(request.user).role == "nurse" and not request.user.is_superuser)})


@clinical_required
def patient_record_consent(request, patient_id):
    """Mark a patient's consent as GIVEN (POST only)."""
    from common.permissions import role_allows
    from django.core.exceptions import PermissionDenied
    if not role_allows(request.user, "patient"):
        raise PermissionDenied
    if request.method != "POST":
        messages.error(request, t("msg.consent_via_form"))
        return redirect("patient_detail", patient_id=patient_id)

    patient = get_object_or_404(patient_queryset(request.user), pk=patient_id)
    if patient.consent_status != Patient.ConsentStatus.GIVEN:
        patient.consent_status = Patient.ConsentStatus.GIVEN
        patient.consent_cannot_reason = ""
        patient.consent_date = timezone.localdate()
        patient.save(update_fields=["consent_status", "consent_cannot_reason", "consent_date", "updated_at"])
        audit(request, AuditLog.Action.UPDATE, patient=patient, description="consent recorded")
        messages.success(
            request,
            t("msg.consent_recorded", last=patient.last_name, first=patient.first_name, date=patient.consent_date),
        )
    else:
        messages.info(request, t("msg.consent_already"))
    return redirect("patient_detail", patient_id=patient.id)


@clinical_required
def patient_card(request, patient_id):
    patient = get_object_or_404(patient_queryset(request.user), pk=patient_id)
    qr_data_uri = _patient_qr_data_uri(patient)
    return render(request, "patients/card.html", {
        "patient": patient,
        "qr_data_uri": qr_data_uri,
    })


def _patient_qr_data_uri(patient):
    import base64
    from io import BytesIO
    import qrcode
    qr = qrcode.QRCode(version=None, box_size=6, border=2)
    qr.add_data(str(patient.qr_token))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def logout_view(request):
    """Simple logout — logs out and redirects to login."""
    from django.contrib.auth import logout as auth_logout
    from django.shortcuts import redirect
    auth_logout(request)
    return redirect("login")


def about_view(request):
    """Public About Us page."""
    return render(request, "about.html")


def contact_view(request):
    """Public Contact Us page + form submission."""
    from django.core.mail import send_mail
    from django.contrib import messages as msg
    from django.conf import settings
    from contact.models import ContactMessage

    if request.method == "POST":
        if request.POST.get("website"):
            return redirect("contact")

        name = (request.POST.get("name") or "").strip()
        email = (request.POST.get("email") or "").strip()
        subject = (request.POST.get("subject") or "").strip()
        message = (request.POST.get("message") or "").strip()

        if name and email and subject and message:
            ContactMessage.objects.create(
                name=name,
                email=email,
                subject=subject,
                message=message,
                ip_address=request.META.get("REMOTE_ADDR"),
            )

            recipients = ["cameroondata@gmail.com", "ariane_chafeh_cm@carnetnumerique.com"]
            send_mail(
                subject=f"[Contact] {subject}",
                message=f"From: {name} <{email}>\n\n{message}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=recipients,
                fail_silently=True,
            )

            msg.success(request, "Thank you — your message has been sent. We'll reply within 48 hours.")
            return redirect("contact")

    return render(request, "contact.html")


def landing_view(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect("admin_portal:dashboard")
        from facilities.owner_views import _get_owner
        if _get_owner(request):
            return redirect("owner_dashboard")
        from common.permissions import can_use_clinical_api
        if can_use_clinical_api(request.user):
            return redirect("home")
        from accounts.policy import WORKBENCH_ROLES
        staff = active_staff(request.user)
        if staff and staff.role in WORKBENCH_ROLES:
            return redirect("staff_workbench")
    return render(request, "landing.html")

def staff_chooser(request):
    return render(request, "staff/chooser.html")



def language_select(request):
    next_url = request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/"
    return render(request, "language_select.html", {"next": next_url})


def set_language_simple(request, code):
    langs = dict(settings.LANGUAGES)
    if code not in langs:
        code = settings.LANGUAGE_CODE
    next_url = request.GET.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = "/"
    response = redirect(next_url)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        code,
        max_age=365 * 24 * 60 * 60,
        samesite="Lax",
        secure=settings.LANGUAGE_COOKIE_SECURE,
    )
    return response


@require_http_methods(["GET", "HEAD"])
def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


@require_http_methods(["GET", "HEAD"])
def service_worker(request):
    response = render(request, "sw.js", content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


@require_http_methods(["GET", "HEAD"])
def web_manifest(request):
    return render(request, "manifest.webmanifest", content_type="application/manifest+json")


@require_http_methods(["GET", "HEAD"])
def offline_page(request):
    response = render(request, "offline.html")
    response["X-Carnet-Offline-Shell"] = "generic"
    return response


@require_http_methods(["GET", "HEAD"])
def offline_patient_page(request):
    from django.utils import translation
    from common.translations import UI_TRANSLATIONS

    lang = (translation.get_language() or "en").split("-")[0]
    if lang not in UI_TRANSLATIONS:
        lang = "en"

    def subset(d):
        return {k: v for k, v in d.items() if k.startswith("offline.")}

    payload = {
        "lang": lang,
        "translations": {
            "en": subset(UI_TRANSLATIONS["en"]),
            "fr": subset(UI_TRANSLATIONS["fr"]),
        },
    }
    response = render(request, "offline_patient.html", {"offline_i18n": payload})
    response["X-Carnet-Offline-Shell"] = "generic"
    return response

from django.contrib.auth.forms import AuthenticationForm

class PilotAuthenticationForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        from accounts.policy import role_enabled
        from django.core.exceptions import ValidationError
        staff = getattr(user, "staff_profile", None)
        if staff and not role_enabled(staff.role):
            raise ValidationError(t("staff.pilot_reserved"), code="role_reserved")
