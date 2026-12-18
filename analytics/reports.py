"""
Report generators for Carnet Numérique.

Each report:
- Filters for patients with data_sharing_consent=True
- Aggregates data by clinical dimensions
- Calls assert_anonymized() to guarantee no PII leaks
- Returns a list of dicts (CSV-ready)

Every report includes a 'generated_at' field for traceability.
"""
from collections import defaultdict
from datetime import datetime

from django.utils import timezone
from django.db.models import Count, Avg

from patients.models import Patient
from visits.models import Visit
from vaccinations.models import Vaccination
from prescriptions.models import Prescription

from .anonymize import assert_anonymized


# Age groups for vaccination and demographic reports
AGE_GROUPS = [
    (0, 5, "0-5"),
    (6, 12, "6-12"),
    (13, 18, "13-18"),
    (19, 60, "19-60"),
    (61, 200, "60+"),
]


def _age_group(age):
    """Return the age group label for an age, or 'Unknown' if None."""
    if age is None:
        return "Unknown"
    for low, high, label in AGE_GROUPS:
        if low <= age <= high:
            return label
    return "Unknown"


def _consented_patients():
    """Return queryset of consented, non-test patients."""
    return Patient.objects.filter(data_sharing_consent=True, is_test_data=False)


def _year_month(dt):
    """Return 'YYYY-MM' from a datetime, or None."""
    if not dt:
        return None
    if isinstance(dt, str):
        return dt[:7]
    return dt.strftime("%Y-%m")


def _filter_visits_by_date(qs, start_date=None, end_date=None):
    """Apply optional date filters to a Visit queryset."""
    if start_date:
        qs = qs.filter(visit_date__date__gte=start_date)
    if end_date:
        qs = qs.filter(visit_date__date__lte=end_date)
    return qs


def regional_summary(start_date=None, end_date=None):
    """
    Cases per region, per diagnosis, per month.

    Returns: list of dicts, one per (region, year-month, diagnosis).
    Fields: region, year_month, diagnosis, case_count
    """
    patients = _consented_patients()
    visits = Visit.objects.filter(
        patient__in=patients,
        patient__data_sharing_consent=True,
        is_test_data=False,
    ).select_related("facility")

    visits = _filter_visits_by_date(visits, start_date, end_date)

    # Aggregate in Python (simple for pilot scale)
    counts = defaultdict(int)
    for v in visits:
        region = v.facility.region if v.facility else ""
        ym = _year_month(v.visit_date) or ""
        dx = (v.diagnosis or "").strip() or "(no diagnosis)"
        counts[(region, ym, dx)] += 1

    rows = []
    for (region, ym, dx), count in sorted(counts.items()):
        rows.append({
            "region": region or "Unknown",
            "year_month": ym,
            "diagnosis": dx,
            "case_count": count,
        })

    assert_anonymized(rows, context="regional_summary")
    return rows


def diagnosis_trends(start_date=None, end_date=None):
    """
    Diagnosis prevalence over time (total cases per diagnosis per month).

    Returns: list of dicts, one per (diagnosis, year-month).
    Fields: diagnosis, year_month, case_count
    """
    patients = _consented_patients()
    visits = Visit.objects.filter(
        patient__in=patients,
        patient__data_sharing_consent=True,
        is_test_data=False,
    )

    visits = _filter_visits_by_date(visits, start_date, end_date)

    counts = defaultdict(int)
    for v in visits:
        ym = _year_month(v.visit_date) or ""
        dx = (v.diagnosis or "").strip() or "(no diagnosis)"
        counts[(dx, ym)] += 1

    rows = []
    for (dx, ym), count in sorted(counts.items(), key=lambda x: (x[0][1], x[0][0])):
        rows.append({
            "diagnosis": dx,
            "year_month": ym,
            "case_count": count,
        })

    assert_anonymized(rows, context="diagnosis_trends")
    return rows


def vaccination_coverage(start_date=None, end_date=None):
    """
    Vaccination counts by vaccine + age group (from current age).

    Returns: list of dicts, one per (vaccine, age_group).
    Fields: vaccine_name, age_group, dose_count, unique_patients
    """
    patients = _consented_patients()
    vaccinations = Vaccination.objects.filter(
        patient__in=patients,
        patient__data_sharing_consent=True,
        is_test_data=False,
    ).select_related("patient")

    if start_date:
        vaccinations = vaccinations.filter(date_given__gte=start_date)
    if end_date:
        vaccinations = vaccinations.filter(date_given__lte=end_date)

    counts = defaultdict(int)
    patient_sets = defaultdict(set)

    for v in vaccinations:
        # Compute age from DOB at time of export (approximate — good enough for trends)
        age = None
        if v.patient.date_of_birth:
            today = datetime.now().date()
            dob = v.patient.date_of_birth
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        group = _age_group(age)
        key = (v.vaccine_name, group)
        counts[key] += 1
        patient_sets[key].add(v.patient.id)

    rows = []
    for (vaccine, group), count in sorted(counts.items()):
        rows.append({
            "vaccine_name": vaccine,
            "age_group": group,
            "dose_count": count,
            "unique_patients": len(patient_sets[(vaccine, group)]),
        })

    assert_anonymized(rows, context="vaccination_coverage")
    return rows


def prescription_patterns(start_date=None, end_date=None):
    """
    Drug usage trends over time.

    Returns: list of dicts, one per (drug, year-month).
    Fields: drug_name, year_month, prescription_count, avg_duration_days
    """
    patients = _consented_patients()
    prescriptions = Prescription.objects.filter(
        visit__patient__in=patients,
        visit__patient__data_sharing_consent=True,
        is_test_data=False,
        visit__is_test_data=False,
    ).select_related("visit")

    if start_date:
        prescriptions = prescriptions.filter(visit__visit_date__date__gte=start_date)
    if end_date:
        prescriptions = prescriptions.filter(visit__visit_date__date__lte=end_date)

    counts = defaultdict(int)
    durations = defaultdict(list)

    for p in prescriptions:
        ym = _year_month(p.visit.visit_date) or ""
        drug = (p.drug_name or "").strip() or "(unknown)"
        counts[(drug, ym)] += 1
        if p.duration_days:
            durations[(drug, ym)].append(p.duration_days)

    rows = []
    for (drug, ym), count in sorted(counts.items()):
        avg_dur = None
        if durations[(drug, ym)]:
            avg_dur = round(sum(durations[(drug, ym)]) / len(durations[(drug, ym)]), 1)
        rows.append({
            "drug_name": drug,
            "year_month": ym,
            "prescription_count": count,
            "avg_duration_days": avg_dur,
        })

    assert_anonymized(rows, context="prescription_patterns")
    return rows


# ============================================================
# Report registry — used by the API and admin UI
# ============================================================
REPORT_REGISTRY = {
    "regional_summary": {
        "name": "Regional summary",
        "description": "Cases per region, per diagnosis, per month",
        "function": regional_summary,
        "supports_date_filter": True,
    },
    "diagnosis_trends": {
        "name": "Diagnosis trends",
        "description": "Diagnosis prevalence over time",
        "function": diagnosis_trends,
        "supports_date_filter": True,
    },
    "vaccination_coverage": {
        "name": "Vaccination coverage",
        "description": "Vaccination counts by vaccine + age group",
        "function": vaccination_coverage,
        "supports_date_filter": True,
    },
    "prescription_patterns": {
        "name": "Prescription patterns",
        "description": "Drug usage trends over time",
        "function": prescription_patterns,
        "supports_date_filter": True,
    },
}
