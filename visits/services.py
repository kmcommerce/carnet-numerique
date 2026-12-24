from common.idempotency import receipt
from django.db import IntegrityError, transaction

from accounts.models import Staff
from common.permissions import can_access_visit, can_use_clinical_api, patient_queryset, test_mode, role_allows, clinical_staff
from facilities.models import Facility
from patients.models import Patient
from labs.models import LabResult
from prescriptions.models import Prescription
from vaccinations.models import Vaccination

from .models import Visit
from .serializers import VisitWriteSerializer


@receipt("visit", Visit)
def create_visit_idempotent(user, payload, client_uuid=None):
    if not can_use_clinical_api(user):
        return {"status": "error", "visit": None, "errors": {"_": ["Active clinical staff required."]}, "http_status": 403}

    def replay(existing):
        if not can_access_visit(user, existing):
            return {"status": "error", "visit": None, "errors": {"client_uuid": ["Visit unavailable."]}, "http_status": 403}
        return {"status": "replayed", "visit": existing, "errors": None}

    if client_uuid is not None:
        existing = (
            Visit.objects.filter(client_uuid=client_uuid)
            .select_related("patient", "facility", "staff")
            .first()
        )
        if existing:
            return replay(existing)

    write = VisitWriteSerializer(data=payload)
    if not write.is_valid():
        return {"status": "error", "visit": None, "errors": write.errors}
    data = write.validated_data
    staff = clinical_staff(user)
    if not user.is_superuser and staff and staff.role == "nurse":
        if data.get("diagnosis") or data.get("prescriptions"):
            return {"status": "error", "visit": None, "http_status": 403,
                    "errors": {"_": ["Nursing encounters may contain nursing notes and vaccinations, not diagnoses or prescriptions."]}}

        if any(not lab.get("reported_source") or not lab.get("result_value") for lab in data.get("lab_results", [])):
            return {"status": "error", "visit": None, "errors": {"lab_results": ["Nursing intake requires an existing result and its source."]}}

    try:
        patient = patient_queryset(user).get(pk=data["patient_id"])
    except Patient.DoesNotExist:
        return {"status": "error", "visit": None, "errors": {"patient_id": ["Patient not found."]}}

    try:
        facility = Facility.objects.get(pk=data["facility_id"])
    except Facility.DoesNotExist:
        return {"status": "error", "visit": None, "errors": {"facility_id": ["Facility not found."]}}

    if not facility.is_active or not facility.approved_at or facility.is_test_data != test_mode(user):
        return {"status": "error", "visit": None,
                "errors": {"facility_id": ["This facility is not yet approved for visit recording."]},
                "http_status": 403}

    staff_row = (
        Staff.objects.filter(user=user).select_related("facility").first()
        if user and user.is_authenticated else None
    )
    if staff_row and staff_row.facility_id and facility.id != staff_row.facility_id:
        return {"status": "error", "visit": None,
                "errors": {"facility_id": ["You can only record visits for your own facility."]},
                "http_status": 403}

    try:
        with transaction.atomic():
            visit = Visit.objects.create(
                client_uuid=client_uuid,
                patient=patient,
                facility=facility,
                staff=user,
                visit_date=data["visit_date"],
                notes=data.get("notes", ""),
                diagnosis=data.get("diagnosis", ""),
                is_test_data=patient.is_test_data or facility.is_test_data,
            )
            for p in data.get("prescriptions", []) or []:
                Prescription.objects.create(
                    visit=visit,
                    drug_name=p["drug_name"],
                    dosage=p.get("dosage", ""),
                    duration_days=p.get("duration_days"),
                    notes=p.get("notes", ""),
                    is_test_data=visit.is_test_data,
                )
            for lab in data.get("lab_results", []) or []:
                LabResult.objects.create(
                    visit=visit,
                    test_name=lab["test_name"],
                    result_value=lab.get("result_value", ""),
                    unit=lab.get("unit", ""),
                    result_date=lab.get("result_date"),
                    reported_source=lab.get("reported_source", ""),
                    notes=lab.get("notes", ""),
                    is_test_data=visit.is_test_data,
                )
            for vacc in data.get("vaccinations", []) or []:
                Vaccination.objects.create(
                    visit=visit,
                    patient=patient,
                    vaccine_name=vacc["vaccine_name"],
                    date_given=vacc["date_given"],
                    dose_number=vacc.get("dose_number"),
                    notes=vacc.get("notes", ""),
                    is_test_data=visit.is_test_data,
                )
    except IntegrityError:
        existing = Visit.objects.filter(client_uuid=client_uuid).first() if client_uuid else None
        if existing:
            return replay(existing)
        raise

    return {"status": "created", "visit": visit, "errors": None}
