"""
Anonymization engine for Carnet Numérique.

Takes Patient and related records (Visit, Prescription, Vaccination, LabResult)
and returns anonymized dicts suitable for funder exports and research.

STRICT RULES — NO EXCEPTIONS:
- Names, phone numbers, national IDs, patient codes, QR tokens: REMOVED
- Quartier, city, address notes: REMOVED (region is kept)
- Exact DOB: reduced to birth year
- Exact dates: reduced to year-month
- Free-text notes: REMOVED
- Every field that could re-identify a patient is gone

The engine assumes the caller has already filtered for data_sharing_consent=True.
"""

from datetime import date


def _age_from_dob(dob):
    """Return age in years from date_of_birth, or None."""
    if not dob:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _year_from_date(d):
    """Return just the year as int, or None."""
    if not d:
        return None
    return d.year


def _year_month_from_datetime(dt):
    """Return 'YYYY-MM' string, or None. Handles both datetime and string input."""
    if not dt:
        return None
    if isinstance(dt, str):
        return dt[:7]  # 'YYYY-MM' from ISO strings
    return dt.strftime("%Y-%m")


def _region_code(region_value):
    """Return the region code (e.g., 'CE') or empty string."""
    return region_value or ""


def anonymize_patient(patient):
    """
    Anonymize a Patient. Returns a dict with no PII.

    Fields preserved (in some form):
    - age (computed from DOB)
    - sex
    - region (code, e.g., 'CE')
    - consent_status (clinical field, not PII)
    - data_sharing_consent (always True if this is called correctly)

    Fields removed:
    - first_name, last_name, phone, national_id, patient_code, qr_token
    - quartier, city, landmark, address_notes
    - exact date_of_birth (replaced by birth year)
    - created_at, updated_at
    """
    return {
        # Anonymized demographics
        "birth_year": _year_from_date(patient.date_of_birth),
        "age": _age_from_dob(patient.date_of_birth),
        "sex": patient.sex or "",
        "region": _region_code(patient.region),

        # Clinical state
        "consent_status": patient.consent_status,
        "data_sharing_consent": patient.data_sharing_consent,

        # Nothing else — no name, no phone, no ID
    }


def anonymize_visit(visit):
    """
    Anonymize a Visit. No free-text notes (could contain names).
    """
    return {
        "visit_year_month": _year_month_from_datetime(visit.visit_date),
        "facility_code": visit.facility.code if visit.facility else "",
        "facility_region": _region_code(visit.facility.region) if visit.facility else "",
        # diagnosis is kept — clinical, not PII
        "diagnosis": visit.diagnosis or "",
        # notes are removed (free text can contain PII)
    }


def anonymize_prescription(prescription):
    """
    Anonymize a Prescription. Drug name + dosage + duration are kept
    (they're clinical, not PII).
    """
    return {
        "drug_name": prescription.drug_name,
        "dosage": prescription.dosage or "",
        "duration_days": prescription.duration_days,
        # notes are removed
    }


def anonymize_vaccination(vaccination):
    """
    Anonymize a Vaccination.
    """
    return {
        "vaccine_name": vaccination.vaccine_name,
        "year_given": _year_from_date(vaccination.date_given),
        "dose_number": vaccination.dose_number,
        # notes are removed
    }


def anonymize_lab_result(lab):
    """
    Anonymize a LabResult.
    """
    return {
        "test_name": lab.test_name,
        "result_value": lab.result_value or "",
        "unit": lab.unit or "",
        "result_year_month": _year_month_from_datetime(lab.result_date),
        # notes are removed
    }


def anonymize_patient_record(patient, include_visits=True, include_vaccinations=True):
    """
    Full anonymized record for a patient: demographics + all visits + all vaccinations.

    Only includes patients with data_sharing_consent=True.
    If consent is False, returns None (caller should skip).
    """
    if not patient.data_sharing_consent:
        return None

    record = {
        "patient": anonymize_patient(patient),
        "visits": [],
        "vaccinations": [],
    }

    if include_visits:
        for visit in patient.visits.all():
            visit_data = anonymize_visit(visit)
            visit_data["prescriptions"] = [
                anonymize_prescription(p) for p in visit.prescriptions.all()
            ]
            visit_data["lab_results"] = [
                anonymize_lab_result(l) for l in visit.lab_results.all()
            ]
            record["visits"].append(visit_data)

    if include_vaccinations:
        record["vaccinations"] = [
            anonymize_vaccination(v) for v in patient.vaccinations.all()
        ]

    return record


# ============================================================
# Sanity checks (fail-fast if PII leaks)
# ============================================================
FORBIDDEN_KEYS = {
    "first_name", "last_name", "phone", "national_id",
    "patient_code", "qr_token",
    "quartier", "city", "landmark", "address_notes",
    "date_of_birth", "created_at", "updated_at",
    "notes",  # free-text notes
    "patient_id", "visit_id", "prescription_id", "vaccination_id", "lab_result_id",
}


def _check_no_forbidden_keys(record, context=""):
    """Recursively assert no PII keys are in the record. Raises ValueError if found."""
    if isinstance(record, dict):
        for key, value in record.items():
            if key in FORBIDDEN_KEYS:
                raise ValueError(f"PII leak in {context}: forbidden key '{key}' found")
            _check_no_forbidden_keys(value, context=f"{context}.{key}")
    elif isinstance(record, list):
        for i, item in enumerate(record):
            _check_no_forbidden_keys(item, context=f"{context}[{i}]")


def assert_anonymized(record, context="record"):
    """
    Public API: raise ValueError if the record contains any forbidden PII key.
    Call this in tests and before every export to catch accidental leaks.
    """
    _check_no_forbidden_keys(record, context=context)
    return True
