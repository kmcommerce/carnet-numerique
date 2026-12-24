from datetime import date
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme

from django.http import HttpResponse
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from common.i18n import t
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



@login_required
def home(request):
    from accounts.models import Staff
    staff_member = None
    if request.user.is_authenticated:
        staff_member = Staff.objects.filter(user=request.user).select_related("facility").first()
    is_owner = bool(staff_member and staff_member.role == "owner")
    facility = staff_member.facility if staff_member else None
    q = (request.GET.get("q") or "").strip()

    if q:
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
        patients_qs = Patient.objects.filter(query)
        if facility:
            patients_qs = patients_qs.filter(visits__facility=facility).distinct()
        patients = patients_qs.order_by("last_name", "first_name")[:50]

        if patients:
            audit(request, AuditLog.Action.SEARCH, description=f"q={q!r} matched {patients.__len__()}")

        return render(request, "home.html", {
            "q": q,
            "patients": patients,
            "is_search": True,
            "staff_member": staff_member,
            "is_owner": is_owner,
        })

    today = date.today()
    visits_qs = Visit.objects.filter(visit_date__date=today)
    patients_base = Patient.objects.all()
    if facility:
        visits_qs = visits_qs.filter(facility=facility)
        patients_base = patients_base.filter(visits__facility=facility).distinct()

    today_visits = (
        visits_qs
        .select_related("patient", "facility", "staff")
        .order_by("-visit_date")[:20]
    )
    recent_patients = patients_base.order_by("-created_at")[:20]
    missing_consent = (
        patients_base.exclude(consent_status=Patient.ConsentStatus.GIVEN)
        .order_by("-created_at")[:10]
    )

    return render(request, "home.html", {
        "q": "",
        "is_search": False,
        "staff_member": staff_member,
        "is_owner": is_owner,
        "today": today,
        "today_visits": today_visits,
        "recent_patients": recent_patients,
        "missing_consent": missing_consent,
    })


@login_required
def patient_detail(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)

    visits = patient.visits.select_related("facility", "staff").prefetch_related(
        "prescriptions", "lab_results"
    ).order_by("-visit_date")[:30]
    prescriptions = (
        Prescription.objects
        .filter(visit__patient=patient)
        .select_related("visit")
        .order_by("-visit__visit_date", "-created_at")[:20]
    )
    vaccinations = patient.vaccinations.order_by("-date_given")[:20]
    qr_data_uri = _patient_qr_data_uri(patient)

    audit(request, AuditLog.Action.VIEW, patient=patient, description=f"view patient {patient.patient_code}")

    return render(request, "patients/detail.html", {
        "patient": patient, "visits": visits, "prescriptions": prescriptions,
        "vaccinations": vaccinations, "qr_data_uri": qr_data_uri,
    })


@login_required
def patient_new(request):
    if request.method == "POST":
        form = PatientForm(request.POST, request_user=request.user)
        if form.is_valid():
            patient = form.save()
            if _is_in_test_mode(request):
                patient.is_test_data = True
                patient.save(update_fields=["is_test_data"])
            audit(request, AuditLog.Action.CREATE, patient=patient, description=f"register {patient.patient_code}")
            messages.success(
                request,
                t("msg.patient_registered", last=patient.last_name, first=patient.first_name, code=patient.patient_code),
            )
            return redirect("patient_detail", patient_id=patient.id)
    else:
        form = PatientForm(request_user=request.user)
    return render(request, "patients/new.html", {"form": form})


@login_required
def visit_new(request):
    patient_id = request.GET.get("patient_id") or request.POST.get("patient_id")
    if not patient_id:
        messages.error(request, t("msg.no_patient_specified"))
        return redirect("home")
    patient = get_object_or_404(Patient, pk=patient_id)

    if request.method == "POST":
        form = VisitForm(request.POST, request_user=request.user)
        formset = PrescriptionFormSet(request.POST)
        lab_formset = LabResultFormSet(request.POST)
        vacc_formset = VaccinationFormSet(request.POST)

        if (form.is_valid() and formset.is_valid()
                and lab_formset.is_valid() and vacc_formset.is_valid()):
            with transaction.atomic():
                visit = form.save(commit=False)
                visit.patient = patient
                visit.staff = request.user
                visit.is_test_data = patient.is_test_data or _is_in_test_mode(request)
                visit.save()

                formset.instance = visit
                formset.save()

                lab_formset.instance = visit
                lab_formset.save()

                vacc_formset.instance = visit
                for vf in vacc_formset.forms:
                    cleaned = getattr(vf, "cleaned_data", None)
                    if cleaned and not cleaned.get("DELETE") and not vf.instance.patient_id:
                        vf.instance.patient = patient
                vacc_formset.save()

            audit(request, AuditLog.Action.CREATE, patient=patient,
                  description=f"create visit #{visit.id}")
            messages.success(
                request,
                t("msg.visit_recorded", last=patient.last_name, first=patient.first_name),
            )
            return redirect("patient_detail", patient_id=patient.id)
    else:
        form = VisitForm(request_user=request.user)
        formset = PrescriptionFormSet()
        lab_formset = LabResultFormSet()
        vacc_formset = VaccinationFormSet()

    return render(request, "visits/new.html", {
        "patient": patient,
        "form": form,
        "formset": formset,
        "lab_formset": lab_formset,
        "vacc_formset": vacc_formset,
    })


@login_required
def patient_record_consent(request, patient_id):
    """Mark a patient's consent as GIVEN (POST only)."""
    from datetime import date as _date
    from common.permissions import can_use_clinical_api
    from django.core.exceptions import PermissionDenied
    if not can_use_clinical_api(request.user):
        raise PermissionDenied
    if request.method != "POST":
        messages.error(request, t("msg.consent_via_form"))
        return redirect("patient_detail", patient_id=patient_id)

    patient = get_object_or_404(Patient, pk=patient_id)
    if patient.consent_status != Patient.ConsentStatus.GIVEN:
        patient.consent_status = Patient.ConsentStatus.GIVEN
        patient.consent_cannot_reason = ""
        patient.consent_date = _date.today()
        patient.save(update_fields=["consent_status", "consent_cannot_reason", "consent_date", "updated_at"])
        audit(request, AuditLog.Action.UPDATE, patient=patient, description="consent recorded")
        messages.success(
            request,
            t("msg.consent_recorded", last=patient.last_name, first=patient.first_name, date=patient.consent_date),
        )
    else:
        messages.info(request, t("msg.consent_already"))
    return redirect("patient_detail", patient_id=patient.id)


@login_required
def patient_card(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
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

from urllib.parse import urlparse

def landing_view(request):
    if request.user.is_authenticated:
        return redirect("home")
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
    parsed = urlparse(next_url)
    if parsed.netloc and parsed.netloc != request.get_host():
        next_url = "/"
    elif not parsed.netloc and not next_url.startswith("/"):
        next_url = "/"
    response = redirect(next_url)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        code,
        max_age=365 * 24 * 60 * 60,
        samesite="Lax",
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
    return render(request, "offline.html")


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
    return render(request, "offline_patient.html", {"offline_i18n": payload})
