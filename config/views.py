from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import render

from patients.models import Patient


@login_required
def home(request):
    """Home + patient search. The 'find in 60 seconds' page."""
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

        patients = Patient.objects.filter(query).order_by("last_name", "first_name")[:50]
        is_search = True
    else:
        patients = Patient.objects.order_by("-created_at")[:20]
        is_search = False

    return render(request, "home.html", {
        "q": q,
        "patients": patients,
        "is_search": is_search,
    })


@login_required
def patient_detail_stub(request, patient_id):
    """Placeholder — Step 3.3 will implement the full detail page."""
    raise Http404("Patient detail page is coming in Step 3.3.")


@login_required
def patient_new_stub(request):
    """Placeholder — Step 3.4 will implement the registration form."""
    return render(request, "stubs/coming_soon.html", {"feature": "Patient registration"})


@login_required
def visit_new_stub(request):
    """Placeholder — Step 3.5 will implement the add-visit form."""
    return render(request, "stubs/coming_soon.html", {"feature": "Add visit"})
